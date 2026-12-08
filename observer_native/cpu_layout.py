"""Replay a counterbalanced CPU timing comparison of depth-24 layouts."""

import argparse
import json
import os
import platform
import statistics
import subprocess
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ic_scale.storage import canonical, hash_file, read, write

from .cpu_dispatch import CPU, PREDICATE, _frozen_sources, _stable, _text_hash
from .cpu_wave import PHASES, _Binary, _Capture
from .logic_span import run


PROTOCOL = Path(__file__).with_name('cpu_layout_protocol.json')
FORMAT = 'IC-CPU-LAYOUT-EVIDENCE-1'


def registered():
    protocol = read(PROTOCOL)
    _, cpu = _frozen_sources()
    if hash_file(CPU) != protocol['cpu_sha256'] or hash_file(PREDICATE) != protocol['predicate_sha256']:
        raise ValueError('layout references differ from preregistration')
    orders = protocol['orders']
    arms = protocol['arms']
    if (len(orders) != 8 or len(arms) != 4 or any(set(order) != set(arms) or len(order) != 4 for order in orders)
            or any(set(Counter(order[i] for order in orders).values()) != {2} for i in range(4))
            or Counter(pair for order in orders for pair in zip(order, order[1:])) != {
                (a, b): 2 for a in arms for b in arms if a != b}):
        raise ValueError('orders must balance each position and ordered adjacency')
    return protocol, cpu


def inventory(protocol):
    by_case = {}
    for row in read(PREDICATE)['measurements']:
        case = row['case']
        if case['depth'] != protocol['depth'] or len(case['blocks']) not in protocol['rounds']:
            continue
        key = (len(case['blocks']), case['hidden'])
        layouts = by_case.setdefault(key, {})
        layout = case['layout']
        if layout in layouts:
            raise ValueError('duplicate layout in the registered comparison')
        layouts[layout] = row
    words = {word for _, word in by_case}
    if (len(words) != 3 or set(by_case) != {(r, w) for r in protocol['rounds'] for w in words}
            or any(set(layouts) != {'frame', 'strict'} for layouts in by_case.values())):
        raise ValueError('registered comparison must contain both layouts for every word and plan')
    return sorted(by_case.items())


def summarize(passes, protocol):
    if [[entry['arm'] for entry in p] for p in passes] != protocol['orders']:
        raise ValueError('timed pass order differs from preregistration')
    for row in (e for p in passes for e in p):
        if (type(row['ns']) is not int or row['ns'] <= 0
                or any(type(row[k]) is not int or row[k] < 0 for k in PHASES)
                or sum(row[k] for k in PHASES) > row['ns']):
            raise ValueError('invalid phase timing')
    records = [{entry['arm']: entry for entry in group} for group in passes]
    medians = {arm: {k: statistics.median(row[arm][k] for row in records) for k in ('ns', *PHASES)}
               for arm in protocol['arms']}
    contrasts = {}
    for workers in (1, 4):
        frame, strict = f'frame{workers}', f'strict{workers}'
        contrast = [row[frame]['ns'] / row[strict]['ns'] for row in records]
        contrasts[str(workers)] = {'frame_over_strict': statistics.median(contrast),
                                   'strict_wins': sum(ratio > 1 for ratio in contrast),
                                   'ties': contrast.count(1.0)}
    return {'median_ns': medians, 'contrasts': contrasts}


def _outcome(rows, protocol):
    limit = protocol['minimum_ratio']
    ratios = [row['contrasts']['1']['frame_over_strict'] for row in rows if row['rounds'] == 6]
    hits = {'windows_strict': sum(ratio >= limit for ratio in ratios),
            'linux_frame': sum(ratio <= 1 / limit for ratio in ratios)}
    return {'hits': hits, 'met': {key: count >= protocol['minimum_words'] for key, count in hits.items()}}


def _exact_single(binary, row, prior):
    case = row['case']
    capture = _Capture(case, False)
    observed = run(case, capture)
    if (observed['output'] != row['result']['output'] or capture.widths != row['result']['wave_sizes']
            or capture.totals() != row['cost']):
        raise ValueError(f'predicate transcript, work or span differs: {case["id"]}')
    digests = {'input_sha256': sha256(capture.input).hexdigest(),
               'result_sha256': sha256(capture.result).hexdigest(),
               'frontiers_sha256': sha256(capture.trace).hexdigest()}
    binary.stage(capture)
    workers = {str(w): _stable(binary.invoke(w, capture, trace=True)) for w in (1, 4)}
    record = {'id': case['id'], **digests, 'workers': workers}
    if case['id'] in prior:
        baseline = prior[case['id']]
        if record != {**baseline, 'workers': {str(w): baseline['workers'][str(w)] for w in (1, 4)}}:
            raise ValueError(f'archived all-one CPU run differs: {case["id"]}')
    return record, capture


def _passes(binaries, captures, records, protocol):
    def measure(arm):
        layout, w = protocol['arms'][arm]
        result = binaries[layout].invoke(w, captures[layout], trace=False)
        if _stable(result) != records[layout]['workers'][str(w)]:
            raise ValueError(f'timed trial differs from exact evidence: {arm}')
        return {'arm': arm, **{key: result[key] for key in ('ns', *PHASES)}}

    for arm in protocol['orders'][0]:
        measure(arm)
    return [[measure(arm) for arm in order] for order in protocol['orders']]


def report(executable, *, measure):
    protocol, cpu = registered()
    prior = {row['id']: row for row in cpu['correctness']}
    correctness, timings = [], []
    with TemporaryDirectory(prefix='cpu-layout-') as root:
        # Each graph has its own pre-encoded file throughout timing.
        binaries = {}
        for layout in ('frame', 'strict'):
            path = Path(root) / layout
            path.mkdir()
            binaries[layout] = _Binary(executable, path)
        for (rounds, word), layouts in inventory(protocol):
            records, captures = {}, {}
            if layouts['frame']['result']['output'] != layouts['strict']['result']['output']:
                raise ValueError('canonical output differs across layouts')
            for layout, row in layouts.items():
                subrecord, subcapture = _exact_single(binaries[layout], row, prior)
                records[layout], captures[layout] = subrecord, subcapture
            key = {'rounds': rounds, 'word': word}
            correctness.append({**key, 'layouts': records})
            if not measure:
                continue
            passes = _passes(binaries, captures, records, protocol)
            summary = summarize(passes, protocol)
            timings.append({**key, 'passes': passes, **summary})
            print(f'{rounds} rounds {word} ' + json.dumps(summary['contrasts']), flush=True)
    host = {'system': platform.system(), 'platform': platform.platform(), 'cpus': os.cpu_count(),
            'python': platform.python_version(), 'binary_sha256': hash_file(executable),
            'rustc': subprocess.check_output(['rustc', '-vV'], text=True).splitlines()}
    if hasattr(os, 'sched_getaffinity'):
        host['available_logical_cpus'] = len(os.sched_getaffinity(0))
    return {'format': FORMAT, 'protocol_sha256': _text_hash(PROTOCOL), 'cpu_sha256': protocol['cpu_sha256'],
            'predicate_sha256': protocol['predicate_sha256'], 'runner_sha256': _text_hash(Path(__file__)),
            'evidence': correctness, 'timings': timings, 'outcome': _outcome(timings, protocol),
            'host': host}


def verify_summary(expected):
    protocol, _ = registered()
    if [(row['rounds'], row['word']) for row in expected['timings']] != [key for key, _ in inventory(protocol)]:
        raise ValueError('timing corpus differs from the registered inventory')
    for row in expected['timings']:
        summary = summarize(row['passes'], protocol)
        if summary != {key: row[key] for key in summary}:
            raise ValueError('timing summary differs from raw passes')
    if _outcome(expected['timings'], protocol) != expected['outcome']:
        raise ValueError('prediction result differs from raw passes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--output', type=Path)
    modes.add_argument('--verify', type=Path)
    parser.add_argument('--measure-output', type=Path)
    args = parser.parse_args()
    if args.measure_output and not args.verify:
        parser.error('--measure-output requires --verify')
    if args.verify:
        expected = read(args.verify)
        verify_summary(expected)
    fresh = report(args.binary.resolve(), measure=args.output is not None or args.measure_output is not None)
    if args.verify:
        exclude = {'timings', 'outcome', 'host'}
        if canonical({k: v for k, v in fresh.items() if k not in exclude}) != canonical(
                {k: v for k, v in expected.items() if k not in exclude}):
            parser.exit(1, 'deterministic CPU layout evidence differs from reconstruction\n')
    output = args.output or args.measure_output
    if output:
        verify_summary(fresh)
        write(output, fresh)
    print(f"Verified {len(fresh['evidence'])} matched CPU layout cases")


if __name__ == '__main__':
    main()
