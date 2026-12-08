"""Reconstruct the empty-dispatch control from the frozen CPU reducer."""

import argparse
import json
import os
import platform
import statistics
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ic_scale.storage import canonical, hash_file, read, write

from .cpu_wave import PHASES, _Capture
from .logic_span import run


ROOT = Path(__file__).resolve().parents[1]
CRATE = ROOT / 'native/observer_wave'
PROTOCOL = Path(__file__).with_name('cpu_dispatch_protocol.json')
CPU = ROOT / 'results/observer_native/cpu-wave-matrix.json.gz'
PREDICATE = ROOT / 'results/observer_native/logic-span-matrix.json.gz'
ARMS = {'serial': 1, 'parallel': 4, 'empty': 4}
EMPTY_DISPATCH = 'IC_CPU_EMPTY_DISPATCH'
FORMAT = 'IC-CPU-DISPATCH-EVIDENCE-1'


def _replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f'expected one frozen Rust source site for {old!r}')
    return source.replace(old, new)


def _text_hash(path):
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def _frozen_sources():
    protocol = read(PROTOCOL)
    if hash_file(CPU) != protocol['reference_sha256']:
        raise ValueError('CPU evidence differs from its registered digest')
    archive = read(CPU)
    if hash_file(PREDICATE) != archive['reference_sha256']:
        raise ValueError('predicate archive differs from its frozen digest')
    for name, value in archive['source_sha256'].items():
        if _text_hash(ROOT / name) != value:
            raise ValueError(f'frozen CPU source differs: {name}')
    return protocol, archive


def prepare(destination):
    """Materialize a second crate without modifying the archived reducer."""
    _frozen_sources()
    texts = {path: (CRATE / path).read_text(encoding='utf-8')
             for path in ('Cargo.toml', 'Cargo.lock', 'src/lib.rs', 'src/main.rs')}
    lib = _replace(texts['src/lib.rs'], 'pub struct Pool(Vec<Worker>);', 'pub struct Pool(Vec<Worker>, bool);')
    lib = _replace(lib, '    pub fn new(count: usize) -> Self {',
                   '    pub fn new(count: usize, empty_dispatch: bool) -> Self {')
    lib = _replace(lib, '        Self(workers)', '        Self(workers, empty_dispatch)')
    lib = _replace(lib, '            let range = size * (id + 1) / count .. size * (id + 2) / count;',
                   '            let range = if self.1 {\n'
                   '                0..0\n'
                   '            } else {\n'
                   '                size * (id + 1) / count .. size * (id + 2) / count\n'
                   '            };')
    lib = _replace(lib, '        let mut paths = shared.paths(0..size / count);',
                   '        let local_end = if self.1 { size } else { size / count };\n'
                   '        let mut paths = shared.paths(0..local_end);')
    lib = _replace(lib, '    pub parallel_waves: u32,',
                   '    pub parallel_waves: u32,\n    pub remote_endpoints: usize,')
    lib = _replace(lib, '            stats.parallel_waves += u32::from(parallel);',
                   '            stats.parallel_waves += u32::from(parallel);\n'
                   '            stats.remote_endpoints += paths.remote_endpoints;')
    lib = _replace(lib, 'struct Paths {\n    edges: Vec<Pair>,',
                   'struct Paths {\n    remote_endpoints: usize,\n    edges: Vec<Pair>,')
    lib = _replace(lib, '        let mut paths = Paths { edges: Vec::with_capacity(range.len() / 2), max_path: 0 };',
                   '        let mut paths = Paths { edges: Vec::with_capacity(range.len() / 2), max_path: 0,\n'
                   '                                remote_endpoints: range.len() };')
    lib = _replace(lib, '            let paths = wires.paths(0..size);',
                   '            let mut paths = wires.paths(0..size);\n            paths.remote_endpoints = 0;')
    lib = _replace(lib, '        let mut paths = shared.paths(0..local_end);',
                   '        let mut paths = shared.paths(0..local_end);\n        paths.remote_endpoints = 0;')
    lib = _replace(lib, '            paths.edges.extend(partial.edges);',
                   '            paths.remote_endpoints += partial.remote_endpoints;\n'
                   '            paths.edges.extend(partial.edges);')
    texts['src/lib.rs'] = lib
    texts['src/main.rs'] = _replace(texts['src/main.rs'], '    let pool = Pool::new(workers);',
                                    f'    let empty = std::env::var_os("{EMPTY_DISPATCH}").is_some();\n'
                                    '    let pool = Pool::new(workers, empty);')
    main = _replace(texts['src/main.rs'], r'\"prepare_ns\":{},\"resolve_ns\":{},\"commit_ns\":{}}}',
                    r'\"prepare_ns\":{},\"resolve_ns\":{},\"commit_ns\":{},\"remote_endpoints\":{}}}')
    texts['src/main.rs'] = _replace(main, 'stats.prepare_ns, stats.resolve_ns, stats.commit_ns',
                                    'stats.prepare_ns, stats.resolve_ns, stats.commit_ns, stats.remote_endpoints')
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'src').mkdir(exist_ok=True)
    for path, content in texts.items():
        (destination / path).write_text(content, encoding='utf-8', newline='\n')
    return {path: sha256(content.encode()).hexdigest() for path, content in sorted(texts.items())}


def frozen_case_ids(archive):
    return [row['id'] for row in archive['timings']]


def summarize(passes, protocol):
    if [[entry['arm'] for entry in row] for row in passes] != protocol['orders']:
        raise ValueError('dispatch timing order differs from the protocol')
    for row in passes:
        for entry in row:
            if (type(entry['ns']) is not int or entry['ns'] <= 0
                    or any(type(entry[p]) is not int or entry[p] < 0 for p in PHASES)
                    or sum(entry[p] for p in PHASES) > entry['ns']):
                raise ValueError('invalid dispatch phase timing')
    metrics = ('ns', *PHASES)
    medians = {arm: {key: statistics.median(e[key] for row in passes for e in row if e['arm'] == arm)
                     for key in metrics} for arm in ARMS}
    resolve = {arm: values['resolve_ns'] for arm, values in medians.items()}
    base = resolve['parallel'] - resolve['serial']
    fraction = ((resolve['empty'] - resolve['serial']) / base) if base > 0 else None
    return {'median_ns': medians, 'recovered_fraction': fraction,
            'prediction_hit': fraction is not None and fraction >= protocol['prediction_min_recovered_fraction']}


def _invoke(binary, scratch, capture, arm, *, trace):
    args = [str(binary), str(scratch / 'input.bin'), str(scratch / 'terminal.bin'), str(ARMS[arm])]
    env = os.environ.copy()
    env.pop(EMPTY_DISPATCH, None)
    if arm == 'empty':
        env[EMPTY_DISPATCH] = '1'
    if trace:
        args.append(str(scratch / 'trace.bin'))
    job = subprocess.run(args, env=env, check=True, capture_output=True, text=True, timeout=180)
    result = json.loads(job.stdout)
    if (scratch / 'terminal.bin').read_bytes() != capture.result:
        raise ValueError(f'{arm} differs from the reference terminal matching')
    if trace and (scratch / 'trace.bin').read_bytes() != capture.trace:
        raise ValueError(f'{arm} differs from the reference frontier trace')
    if (result['work'], result['waves']) != (sum(capture.widths), len(capture.widths)):
        raise ValueError(f'{arm} differs from the reference work or wave count')
    return result


def _stable(stats):
    return {key: stats[key] for key in ('work', 'waves', 'parallel_waves', 'max_path')}


def report(binary, *, measure):
    protocol, archive = _frozen_sources()
    predicates = {row['case']['id']: row for row in read(PREDICATE)['measurements']}
    prior = {row['id']: row for row in archive['correctness']}
    evidence, timings = [], []
    with TemporaryDirectory(prefix='cpu-dispatch-') as directory:
        scratch = Path(directory)
        source_binding = prepare(scratch / 'source')
        for name in frozen_case_ids(archive):
            expected = predicates[name]
            capture = _Capture(expected['case'], False)
            observed = run(expected['case'], capture)
            if observed['output'] != expected['result']['output'] or capture.widths != expected['result']['wave_sizes']:
                raise ValueError(f'predicate evidence changed: {name}')
            digests = {'input_sha256': sha256(capture.input).hexdigest(),
                       'result_sha256': sha256(capture.result).hexdigest(),
                       'frontiers_sha256': sha256(capture.trace).hexdigest()}
            if any(value != prior[name][key] for key, value in digests.items()):
                raise ValueError(f'CPU evidence changed: {name}')
            (scratch / 'input.bin').write_bytes(capture.input)
            checked = {arm: _invoke(binary, scratch, capture, arm, trace=True) for arm in ARMS}
            if _stable(checked['serial']) != prior[name]['workers']['1'] or any(
                    _stable(checked[arm]) != prior[name]['workers']['4'] for arm in ('parallel', 'empty')):
                raise ValueError(f'frontier counts, paths or dispatches changed: {name}')
            endpoints = {arm: stats['remote_endpoints'] for arm, stats in checked.items()}
            if endpoints['empty'] != 0 or endpoints['serial'] != 0 or endpoints['parallel'] <= 0:
                raise ValueError(f'worker endpoint counts do not distinguish the arms: {name}')
            checked = {arm: {**_stable(stats), 'remote_endpoints': endpoints[arm]}
                       for arm, stats in checked.items()}
            evidence.append({'id': name, **digests, 'arms': checked})
            if not measure:
                continue
            for _ in range(protocol['calibrations_per_arm']):
                for arm in ARMS:
                    _invoke(binary, scratch, capture, arm, trace=False)
            passes = []
            for order in protocol['orders']:
                row = []
                for arm in order:
                    stats = _invoke(binary, scratch, capture, arm, trace=False)
                    if {**_stable(stats), 'remote_endpoints': stats['remote_endpoints']} != checked[arm]:
                        raise ValueError(f'timed dispatch count differs from exact evidence: {name}/{arm}')
                    row.append({'arm': arm, **{key: stats[key] for key in ('ns', *PHASES)}})
                passes.append(row)
            summary = summarize(passes, protocol)
            timings.append({'id': name, 'passes': passes, **summary})
            print(name, json.dumps(summary), flush=True)
    hits = sum(row['prediction_hit'] for row in timings)
    host = {'os': platform.platform(), 'reported_logical_cpus': os.cpu_count(), 'python': platform.python_version(),
            'binary_sha256': hash_file(binary), 'rustc': subprocess.check_output(['rustc', '-vV'], text=True).splitlines()}
    if hasattr(os, 'sched_getaffinity'):
        host['available_logical_cpus'] = len(os.sched_getaffinity(0))
    return {'format': FORMAT, 'protocol_sha256': _text_hash(PROTOCOL), 'reference_sha256': hash_file(CPU),
            'runner_sha256': _text_hash(Path(__file__)),
            'experiment_source_sha256': source_binding, 'correctness': evidence, 'timings': timings,
            'host': host, 'prediction_hits': hits, 'prediction_met': hits >= protocol['prediction_min_cases']}


def verify_summary(expected):
    protocol, archive = _frozen_sources()
    if [row['id'] for row in expected['timings']] != frozen_case_ids(archive):
        raise ValueError('the timing archive omits a registered workload')
    summaries = [summarize(row['passes'], protocol) for row in expected['timings']]
    if any(summary != {key: row[key] for key in summary}
           for summary, row in zip(summaries, expected['timings'], strict=True)):
        raise ValueError('archived dispatch timing summaries do not reproduce')
    hits = sum(row['prediction_hit'] for row in summaries)
    if (hits, hits >= protocol['prediction_min_cases']) != (expected['prediction_hits'], expected['prediction_met']):
        raise ValueError('archived prediction outcome does not reproduce')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', type=Path)
    mode.add_argument('--output', type=Path)
    mode.add_argument('--verify', type=Path)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--measure-output', type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare)
        return
    if args.binary is None or (args.measure_output is not None and not args.verify):
        parser.error('provide a built --binary, and use --measure-output with --verify')
    if args.verify:
        expected = read(args.verify)
        verify_summary(expected)
        fresh = report(args.binary.resolve(), measure=args.measure_output is not None)
        keys = ('format', 'protocol_sha256', 'reference_sha256', 'runner_sha256', 'experiment_source_sha256', 'correctness')
        if canonical([expected[k] for k in keys]) != canonical([fresh[k] for k in keys]):
            parser.exit(1, 'dispatch evidence differs from independent reconstruction\n')
        if args.measure_output:
            verify_summary(fresh)
            write(args.measure_output, fresh)
        print(f"Verified {len(fresh['correctness'])} workloads in all three dispatch arms")
    else:
        fresh = report(args.binary.resolve(), measure=True)
        verify_summary(fresh)
        write(args.output, fresh)


if __name__ == '__main__':
    main()
