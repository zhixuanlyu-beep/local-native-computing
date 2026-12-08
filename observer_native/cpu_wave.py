"""Verify and time the CPU wave reducer against the frozen predicate graphs."""

import argparse
import json
import os
import platform
import statistics
import struct
import subprocess
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_scale.audit import Audit
from ic_scale.storage import canonical, hash_file, read, write
from ic_schedule_audit import ScheduledNet

from .logic_span import run
from .predicate_splice import PredicateNet


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('cpu_wave_protocol.json')
REFERENCE = ROOT / 'results/observer_native/logic-span-matrix.json.gz'
HEADER = struct.Struct('<4sIIII')
PAIR = struct.Struct('<II')
END = struct.pack('<I', 0)
PHASES = ('prepare_ns', 'resolve_ns', 'commit_ns')


class _NumericWaves:
    def __init__(self, schedule):
        super().__init__(schedule)
        self.wave_sizes = []
        self.pending = deque()

    def next_active(self):
        if not self.pending:
            frontier = sorted(tuple(sorted((int(a[1:]), int(b[1:])))) for a, b in self.snapshot())
            if not frontier:
                return None
            self.wave_sizes.append(len(frontier))
            self.pending.extend((f'c{a}', f'c{b}') for a, b in frontier)
        return self.pending.popleft()


class _Reference(_NumericWaves, PredicateNet):
    def snapshot(self):
        return self._active_pairs


class _Literal(_NumericWaves, ScheduledNet):
    def snapshot(self):
        return Net.active(self)


@dataclass(frozen=True)
class _ReferenceSpec(GraphSpec):
    literal: bool = False

    def instantiate(self, net=None, bindings=None):
        new_net = (_Literal if self.literal else _Reference)(net.schedule)
        return super().instantiate(new_net, bindings)


def _encode(kinds, boundaries, cycles, edges, *, result=False):
    wire_bytes = bytearray()
    for a, b in sorted(tuple(sorted(edge)) for edge in edges):
        wire_bytes.extend(PAIR.pack(a, b))
    return (HEADER.pack(b'ICR1' if result else b'ICW1', len(kinds), len(boundaries), cycles,
                        len(wire_bytes) // PAIR.size) + kinds + wire_bytes)


def _initial(spec):
    boundary_ids = {name: i for i, name in enumerate(spec.boundaries)}

    def port(endpoint):
        cell, pin = endpoint
        return boundary_ids[pin] if cell == 'F' else len(boundary_ids) + 3 * cell + pin

    return _encode(''.join(spec.kinds).encode('ascii'), spec.boundaries, spec.cycles,
                   [(port(a), port(b)) for a, b in spec.wires])


def _terminal(net, boundaries):
    ids = {name: i for i, name in enumerate(boundaries)}
    kinds = bytearray(b'-' * net.next)
    for cell, kind in net.nodes.items():
        kinds[int(cell[1:])] = ord(kind)

    def port(endpoint):
        cell, pin = endpoint
        return ids[pin] if cell == 'F' else len(ids) + 3 * int(cell[1:]) + pin

    edges = ((port(a), port(b)) for a, b in net.adj.items() if port(a) < port(b))
    return _encode(kinds, boundaries, net.cycles, edges, result=True)


class _Capture(Audit):
    def __init__(self, case, literal):
        super().__init__(case, {'interactions': 2_000_000, 'live_cells': 500_000}, monotonic() + 180)
        self.literal = literal

    def reduce(self, graph, *, on_pair=None, **options):
        self.input = _initial(graph)
        self.trace = bytearray()
        wave, pairs = 0, bytearray()

        def finish(cycles):
            self.trace.extend(PAIR.pack(len(pairs) // PAIR.size, cycles))
            self.trace.extend(pairs)
            pairs.clear()

        def observe(step, pair, current):
            nonlocal wave
            if wave != len(current.wave_sizes):
                if wave:
                    finish(current.cycles)
                wave = len(current.wave_sizes)
            a, b = sorted(int(cell[1:]) for cell in pair)
            pairs.extend(PAIR.pack(a, b))
            if on_pair is not None:
                on_pair(step, pair, current)

        spec = _ReferenceSpec(graph.kinds, graph.boundaries, graph.wires, graph.cycles, self.literal)
        terminal = super().reduce(spec, on_pair=observe, **options)
        if wave:
            finish(terminal.cycles)
        self.trace.extend(END)
        self.result = _terminal(terminal, graph.boundaries)
        self.widths = terminal.wave_sizes
        return terminal


def _chain(net, name, length, *, closed=False, erase=False):
    pairs = [(net.cell('g'), net.cell('g')) for _ in range(length)]
    for left, right in pairs:
        net.link((left, 0), (right, 0))
        net.link((left, 2), (right, 1))
    for (_, right), (left, _) in zip(pairs, pairs[1:]):
        net.link((right, 2), (left, 1))
    start, end = (pairs[0][0], 1), (pairs[-1][1], 2)
    if closed:
        net.link(start, end)
    elif erase:
        gamma, epsilon = net.cell('g'), net.cell('e')
        net.link((gamma, 0), (epsilon, 0))
        net.link((gamma, 1), start)
        net.link((gamma, 2), net.boundary(name + '-left'))
        net.link(end, net.boundary(name + '-right'))
    else:
        net.link(start, net.boundary(name + '-left'))
        net.link(end, net.boundary(name + '-right'))


def _fixtures():
    for name, length, closed, erase in [('open', 129, False, False), ('cycle', 19, True, False),
                                         ('eraser', 39, False, True)]:
        net = Net()
        _chain(net, name, length, closed=closed, erase=erase)
        yield name, GraphSpec.from_net(net), True
    net = Net()
    left, right = net.cell('g'), net.cell('g')
    net.link((left, 0), (net.cell('e'), 0))
    net.link((right, 0), (net.cell('e'), 0))
    net.link((left, 1), (right, 1))
    net.link((left, 2), (right, 2))
    yield 'fresh-to-fresh', GraphSpec.from_net(net), True
    net = Net()
    for index in range(160):
        _chain(net, str(index), 1 + index % 7, erase=index % 11 == 0)
    net.link((net.cell('e'), 0), (net.cell('e'), 0))
    yield 'many-paths', GraphSpec.from_net(net), False


def inventory(protocol, reference, suite):
    for group in protocol['frontier_cases']:
        depth = group['depth']
        if suite == 'pilot' and depth != 3:
            continue
        hidden = '1' * depth if group['word'] == 'one' else group['word']
        matches = [row for row in reference if row['case']['depth'] == depth
                   and row['case']['hidden'] == hidden and row['case']['layout'] in group['layouts']
                   and len(row['case']['blocks']) == group['rounds']]
        if len(matches) != len(group['layouts']) * (2 if group.get('both_plans') else 1):
            raise ValueError('incorrect frozen frontier inventory')
        yield from matches


class _Binary:
    def __init__(self, command, directory):
        self.command = command
        self.input = directory / 'graph.bin'
        self.result = directory / 'result.bin'
        self.trace = directory / 'trace.bin'

    def stage(self, graph):
        self.input.write_bytes(graph.input)

    def invoke(self, workers, capture, *, trace):
        options = [str(self.command), str(self.input), str(self.result), str(workers)]
        if trace:
            options.append(str(self.trace))
        execution = subprocess.run(options, check=True, capture_output=True, text=True, timeout=180)
        stats = json.loads(execution.stdout)
        if self.result.read_bytes() != capture.result:
            raise ValueError('native terminal matching differs from the reference')
        if trace and self.trace.read_bytes() != capture.trace:
            raise ValueError('native frontier pairs or frontier cycle count differ from the reference')
        if (stats['work'], stats['waves']) != (sum(capture.widths), len(capture.widths)):
            raise ValueError('native work or wave count differs from the reference')
        return stats


def _benchmark(binary, capture, protocol, truth):
    for workers in protocol['workers']:
        binary.invoke(workers, capture, trace=False)
    passes = []
    for order in protocol['benchmark_passes']:
        row = []
        for workers in order:
            stats = binary.invoke(workers, capture, trace=False)
            if any(stats[key] != truth[str(workers)][key] for key in ('parallel_waves', 'max_path')):
                raise ValueError('timed execution differs from the verified native path metrics')
            row.append({'workers': workers, 'ns': stats['ns'], **{key: stats[key] for key in PHASES}})
        passes.append(row)
    return passes


def _scaling(passes, protocol):
    times = [{entry['workers']: entry['ns'] for entry in row} for row in passes]
    if [[entry['workers'] for entry in row] for row in passes] != protocol['benchmark_passes']:
        raise ValueError('timing pass order differs from the registration')
    if any(type(ns) is not int or ns <= 0 for row in times for ns in row.values()):
        raise ValueError('invalid wall times')
    if any(any(type(entry[key]) is not int or entry[key] < 0 for key in PHASES)
           or sum(entry[key] for key in PHASES) > entry['ns'] for row in passes for entry in row):
        raise ValueError('invalid phase timing record')
    return {'median_ns': {str(w): statistics.median(row[w] for row in times) for w in protocol['workers']},
            'paired_speedup': {str(w): round(statistics.median(row[1] / row[w] for row in times), 6)
                               for w in protocol['workers']}}


def _audit(binary, protocol, suite, reference, measure):
    correctness, timings = [], []

    def exact(name, capture, benchmark):
        binary.stage(capture)
        stats = {str(w): binary.invoke(w, capture, trace=True) for w in protocol['workers']}
        for row in stats.values():
            for key in ('ns', *PHASES):
                del row[key]
        correctness.append({'id': name, 'input_sha256': sha256(capture.input).hexdigest(),
                            'result_sha256': sha256(capture.result).hexdigest(),
                            'frontiers_sha256': sha256(capture.trace).hexdigest(), 'workers': stats})
        if measure and benchmark:
            passes = _benchmark(binary, capture, protocol, stats)
            summary = _scaling(passes, protocol)
            timings.append({'id': name, 'passes': passes, **summary})
            print(name, json.dumps(summary), flush=True)

    for name, spec, literal in _fixtures():
        capture = _Capture({'schedule': 'fifo', 'seed': None}, literal)
        capture.reduce(spec, label=name)
        exact(name, capture, False)
    if not all(correctness[-1]['workers'][str(w)]['parallel_waves'] > 0 for w in (2, 4)):
        raise ValueError('the synthetic work-sharing control did not use the workers')
    for row in inventory(protocol, reference, suite):
        case = row['case']
        capture = _Capture(case, case['depth'] == 3)
        observed = run(case, capture)
        if (observed['output'] != row['result']['output'] or observed['wave_sizes'] != row['result']['wave_sizes']
                or capture.totals() != row['cost']):
            raise ValueError('numeric reference schedule differs from the frozen predicate result')
        exact(case['id'], capture, case['depth'] in protocol['benchmark_depths'])
    if len(correctness) != (9 if suite == 'pilot' else 18):
        raise ValueError('incomplete CPU correctness inventory')
    return correctness, timings


def _report(command, suite, measure):
    protocol = read(PROTOCOL)
    if hash_file(REFERENCE) != protocol['reference_sha256']:
        raise ValueError('frozen predicate archive digest differs')
    reference = read(REFERENCE)
    names = set(reference['manifest']['normalized_sources_sha256']) | {
        'observer_native/cpu_wave.py', 'observer_native/cpu_wave_protocol.json', 'native/observer_wave/Cargo.toml',
        'native/observer_wave/Cargo.lock', 'native/observer_wave/src/lib.rs', 'native/observer_wave/src/main.rs'}
    sources = {name: sha256((ROOT / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest() for name in sorted(names)}
    with TemporaryDirectory(prefix='ic-cpu-wave-') as directory:
        correctness, timings = _audit(_Binary(command, Path(directory)), protocol, suite, reference['measurements'], measure)
    machine = {'platform': platform.platform(), 'processor': os.environ.get('PROCESSOR_IDENTIFIER', platform.processor()),
               'reported_logical_cpus': os.cpu_count(), 'python': platform.python_version(),
               'binary_sha256': hash_file(command),
               'rustc': subprocess.check_output(['rustc', '-vV'], text=True).splitlines()}
    if hasattr(os, 'sched_getaffinity'):
        machine['available_logical_cpus'] = len(os.sched_getaffinity(0))
    return {'format': 'IC-CPU-WAVE-EVIDENCE-1', 'suite': suite, 'reference_sha256': protocol['reference_sha256'],
            'source_sha256': sources, 'correctness': correctness, 'timings': timings, 'measurement_host': machine,
            'prediction_failures': [row['id'] for row in timings
                                    if row['paired_speedup']['4'] < protocol['prediction_speedup']]}


def _check_timings(report):
    protocol = read(PROTOCOL)
    reference = read(REFERENCE)['measurements']
    expected = [row['case']['id'] for row in inventory(protocol, reference, report['suite'])
                if row['case']['depth'] in protocol['benchmark_depths']]
    if [row['id'] for row in report['timings']] != expected:
        raise ValueError('archived timing inventory differs from the registration')
    for row in report['timings']:
        if {k: row[k] for k in ('median_ns', 'paired_speedup')} != _scaling(row['passes'], protocol):
            raise ValueError('archived timing summary does not reproduce')
    failures = [row['id'] for row in report['timings'] if row['paired_speedup']['4'] < protocol['prediction_speedup']]
    if failures != report['prediction_failures']:
        raise ValueError('archived prediction outcome does not reproduce')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--output', type=Path)
    mode.add_argument('--verify', type=Path)
    parser.add_argument('--suite', choices=('pilot', 'matrix'), default='matrix')
    parser.add_argument('--measure-output', type=Path)
    args = parser.parse_args()
    if args.measure_output and not args.verify:
        parser.error('--measure-output requires --verify')
    if args.verify:
        expected = read(args.verify)
        _check_timings(expected)
        fresh = _report(args.binary.resolve(), expected['suite'], args.measure_output is not None)
        stable = ('format', 'suite', 'reference_sha256', 'source_sha256', 'correctness')
        if canonical([fresh[key] for key in stable]) != canonical([expected[key] for key in stable]):
            parser.exit(1, 'CPU frontier evidence differs from the reconstruction\n')
        if args.measure_output:
            write(args.measure_output, fresh)
        print(f"Verified {len(fresh['correctness'])} complete CPU frontier traces")
    else:
        fresh = _report(args.binary.resolve(), args.suite, True)
        _check_timings(fresh)
        write(args.output, fresh)


if __name__ == '__main__':
    main()
