"""Measure and reconstruct the native batch-readiness experiment."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from time import monotonic

from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import validate_record
from ic_scale.storage import canonical, digest, hash_file, read, write

from .batch import run
from .campaign import validate_observation
from .compact_campaign import inventory
from .stream_campaign import observer_cell_count, verify_transfers


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('batch_protocol.json')
REFERENCE = ROOT / 'results/observer_native/stream-matrix.json.gz'
COUNTS = {'pilot': 8, 'matrix': 168}


def _peak_ready(cuts, steps):
    changes = Counter(cuts)
    changes.subtract(steps)
    current = peak = 0
    for cut in sorted(changes):
        current += changes[cut]
        peak = max(peak, current)
    return peak


def verify_readiness(case, result, boundaries):
    cuts = result['details']['activation_cuts']
    requests = {e['serial']: e['step'] for e in result['events'] if e['role'] == 'request'}
    if len(cuts) != len(requests) or any(type(cut) is not int or not 0 <= cut < requests[i]
                                         for i, cut in enumerate(cuts)):
        raise ValueError('request activation ledger is incomplete or outside the lifetime of a pair')
    transfers = result['details']['transfers']
    readings, start, gate = [], 0, -1
    for block, (width, boundary) in enumerate(zip(case['blocks'], boundaries, strict=True)):
        count = 2**width - 1
        stop = start + count
        activations = cuts[start:stop]
        steps = [requests[i] for i in range(start, stop)]
        if block == 0 and any(activations):
            raise ValueError('first-round requests must be active on the initial cut')
        if min(activations) <= gate:
            raise ValueError('request pair enabled before the barrier and bundle transfer')
        common_cut = max(activations)
        if common_cut >= min(steps):
            common_cut = None
        if case['schedule'] == 'witness' and (common_cut is None or max(steps) - min(steps) != count - 1):
            raise ValueError('witness did not release a whole co-enabled block')
        readings.append({'count': count, 'common_cut': common_cut,
                         'peak_ready': _peak_ready(activations, steps)})
        start = stop
        if block < len(transfers):
            gate = max(boundary['last_reply'], transfers[block]['step'])
    return readings


def execute(job, *, literal=False):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    status, reason, result = 'passed', None, None
    try:
        observed = run(case, audit, literal=literal)
        stage, = audit.stages
        boundaries = validate_observation(case, observed, stage)
        verify_transfers(observed, boundaries)
        observed['batch_boundaries'] = boundaries
        observed['readiness'] = verify_readiness(case, observed, boundaries)
        depth, blocks = case['depth'], case['blocks']
        increase = 2 * sum(2**width - 2 for width in blocks[1:])
        expected = observer_cell_count(depth, blocks) + increase
        counts, cost = stage['initial_categories'], stage['cost']
        if (counts['observer'] != expected or counts['hidden_component'] != observed['probe_count'] * (30 * depth + 6)
                or cost['P'] != cost['I'] or 2 * cost['W'] > 3 * cost['I']
                or any(stage['rule_census'][rule] for rule in ('gd', 'dd', 'de'))):
            raise ValueError('initial cells or gamma/epsilon resource bounds differ from the registered construction')
        audit.check_deadline()
        result = observed
    except BudgetExceeded as error:
        status, reason = 'incomplete', str(error)
    except Exception as error:
        status, reason = 'failed', f'{type(error).__name__}: {error}'
    full = {'case': case, 'status': status, 'reason': reason, 'result': result,
            'cost': audit.totals(), 'stages': audit.stages}
    validate_record({**full, 'seconds': {**audit.seconds, 'elapsed': sum(audit.seconds.values())}}, case, budget)
    ledgers = [{key: stage[key] for key in ('label', 'cost', 'terminal', 'initial_categories',
                                           'initial_sha256', 'final_sha256', 'rule_census', 'events')}
               | {'trace': {key: value for key, value in stage['trace'].items() if key != 'pairs_hex'}}
               for stage in audit.stages]
    return {**full, 'stages': ledgers, 'execution_sha256': digest(full)}


def _serial_control(row):
    events = row['result']['events']
    requests = {event['serial']: event['step'] for event in events if event['role'] == 'request'}
    replies = {event['serial']: event['step'] for event in events if event['role'] == 'response'}
    return all(replies[i] < requests[i + 1] for i in range(len(requests) - 1))


def summarize(rows, reference):
    lookup = {row['case']['id']: row for row in reference}
    per_depth = defaultdict(list)
    for row in rows:
        per_depth[row['case']['depth']].append(row)
    output = []
    for depth, cases in sorted(per_depth.items()):
        pairs, mismatches, shapes, schedules = [], [], defaultdict(set), defaultdict(set)
        readiness = defaultdict(Counter)
        for row in cases:
            case, result = row['case'], row['result']
            if row['status'] != 'passed':
                continue
            stage, = row['stages']
            shapes[case['strategy']].add(result['details']['observer_sha256'])
            invariant = [stage['initial_sha256'], stage['rule_census'], row['cost']]
            schedules[(case['hidden'], case['strategy'])].add(digest(invariant))
            for block in result['readiness']:
                if block['count'] > 1:
                    readiness[case['schedule']]['multi_request_blocks'] += 1
                    readiness[case['schedule']]['coenabled'] += block['common_cut'] is not None
            if case['schedule'] == 'witness':
                continue
            prior = lookup.get(case['id'])
            if (prior is None or prior['status'] != 'passed' or not _serial_control(prior)
                    or result['output'] != prior['result']['output']):
                mismatches.append(case['id'])
                continue
            pairs.append({'id': case['id'], 'delta': {metric: value - prior['cost'][metric]
                                                     for metric, value in row['cost'].items()}})
        output.append({'depth': depth, 'cases': len(cases), 'passed': sum(r['status'] == 'passed' for r in cases),
                       'pairs': pairs, 'mismatches': mismatches, 'readiness': dict(readiness),
                       'shape_matches': all(len(group) == 1 for group in shapes.values()),
                       'schedule_matches': all(len(group) == 1 for group in schedules.values())})
    return output


def _measure(cases, protocol, workers, spool):
    rows, pending = {}, []
    for case in cases:
        path = spool / (case['id'] + '.json.gz') if spool else None
        if path is not None and path.exists():
            checked = read(path)
            row = checked['row']
            if checked['digest'] != digest(row) or row['case'] != case:
                raise ValueError(f'invalid checkpoint for {case["id"]}')
            rows[case['id']] = row
        else:
            pending.append((case, protocol['budget'], protocol['case_seconds']))

    def accept(row):
        case_id = row['case']['id']
        rows[case_id] = row
        if spool:
            write(spool / (case_id + '.json.gz'), {'digest': digest(row), 'row': row})
        if row['status'] != 'passed':
            print(f'{case_id}: {row["status"]}: {row["reason"]}', flush=True)
        if len(rows) % 8 == 0 or row['case']['depth'] >= 16:
            print(f'{len(rows)}/{len(cases)} recorded', flush=True)

    if workers == 1:
        for job in pending:
            accept(execute(job))
    elif pending:
        with ProcessPoolExecutor(workers, mp_context=get_context('spawn')) as pool:
            for future in as_completed([pool.submit(execute, job) for job in pending]):
                accept(future.result())
    return [rows[case['id']] for case in cases]


def build_report(suite, workers, checkpoints):
    protocol = read(PROTOCOL)
    cases = list(inventory(protocol, suite))
    if len(cases) != COUNTS[suite] or len({case['id'] for case in cases}) != len(cases):
        raise ValueError('inventory differs from the registered experiment')
    serial = read(REFERENCE)
    if hash_file(REFERENCE) != protocol['reference_sha256']:
        raise ValueError('serial reference differs from the registered archive')
    sources = set(serial['manifest']['normalized_sources_sha256']) | {
        'observer_native/batch.py', 'observer_native/batch_campaign.py', 'observer_native/batch_observer.py',
        'observer_native/stream_campaign.py', 'ic_evidence_json.py'}
    hashes = {name: sha256((ROOT / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
              for name in sorted(sources)}
    binding = {'suite': suite, 'protocol_sha256': digest(protocol), 'cases_sha256': digest(cases),
               'serial_reference_sha256': protocol['reference_sha256'], 'normalized_sources_sha256': hashes,
               'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz')}
    spool = checkpoints / digest(binding) if checkpoints else None
    rows = _measure(cases, protocol, workers, spool)
    sections = summarize(rows, serial['measurements'])
    complete = all(s['passed'] == s['cases'] and not s['mismatches'] and s['shape_matches']
                   and s['schedule_matches'] for s in sections)
    return {'format': 'IC-PREFIX-BATCH-EVIDENCE-1', 'manifest': binding, 'measurements': rows,
            'by_depth': sections, 'complete': complete}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--suite', choices=COUNTS)
    modes.add_argument('--verify', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--checkpoints', type=Path)
    parser.add_argument('--workers', type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or (args.suite and not args.output) or (args.verify and args.output):
        parser.error('choose positive workers and use --suite with --output or --verify alone')
    expected = read(args.verify) if args.verify else None
    fresh = build_report(expected['manifest']['suite'] if expected else args.suite, args.workers, args.checkpoints)
    if args.verify:
        if canonical(fresh) != canonical(expected):
            parser.exit(1, 'batch archive differs from the reconstructed evidence\n')
        print(f'Verified {args.verify}')
    else:
        write(args.output, fresh)
    if not fresh['complete']:
        parser.exit(1, 'one or more registered batch tests remain unresolved\n')


if __name__ == '__main__':
    main()
