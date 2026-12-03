"""Rebuild the registered predicate experiment and verify its normal forms."""

import argparse
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from itertools import accumulate
from multiprocessing import get_context
from pathlib import Path
from time import monotonic

from ic_observer_rounds import words
from ic_scale.audit import Audit, BudgetExceeded, PAIR
from ic_scale.campaign import validate_record
from ic_scale.storage import canonical, digest, hash_file, read, write

from .campaign import validate_observation
from .logic_span import run
from .span_campaign import verify_waves
from .stream_campaign import verify_transfers


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('logic_span_protocol.json')
REFERENCE = ROOT / 'results/observer_native/span-matrix.json.gz'
COUNTS = {'pilot': 4, 'matrix': 90}


def inventory(protocol, suite):
    period = protocol['periodic_word']
    for group in protocol['cases']:
        depth = group['depth']
        if suite == 'pilot' and depth != 3:
            continue
        aliases = {'zero': '0' * depth, 'periodic': (period * (depth // len(period) + 1))[:depth],
                   'one': '1' * depth}
        hidden_words = words(depth) if group['words'] == 'all' else [aliases.get(w, w) for w in group['words']]
        plans = group['blocks'] if 'blocks' in group else [[group['repeat_block']] * (depth // group['repeat_block'])]
        for hidden in ('010',) if suite == 'pilot' else hidden_words:
            for blocks in plans:
                strategy = 'blocks-' + '+'.join(map(str, blocks))
                base = f'd{depth}-{hidden}-fifo-{strategy}'
                for layout in group['layouts']:
                    yield {'id': f'{base}-{layout}', 'reference_id': base, 'layout': layout,
                           'depth': depth, 'hidden': hidden, 'blocks': blocks, 'strategy': strategy,
                           'schedule': 'fifo', 'seed': None}


def leaf_depths(count):
    if count == 1:
        return (0,)
    middle = count // 2
    return tuple(depth + 1 for child in (middle, count - middle) for depth in leaf_depths(child))


def require_all_coordinates(reply, handshakes):
    if reply <= max(handshakes):
        raise ValueError('strict reply did not wait for all coordinate handshakes')


def verify_coordinates(case, result, stage):
    events = result['details']['coordinates']
    endpoints = list(accumulate(result['wave_sizes']))
    requests = {e['serial']: e['wave'] for e in result['events'] if e['role'] == 'request'}
    replies = {e['serial']: e['wave'] for e in result['events'] if e['role'] == 'response'}
    coordinates = {(e['serial'], e['index']): e['wave'] for e in events}
    steps = {e['step'] for e in events}
    depths = leaf_depths(case['depth'])
    expected = {(serial, index): request + lag for serial, request in requests.items()
                for index, lag in enumerate(depths)}
    if len(events) != len(expected) or len(steps) != len(events) or coordinates != expected:
        raise ValueError('coordinate handshakes differ from the matched request-frame leaf depths')
    for event in events:
        step = event['step']
        if not 1 <= step <= endpoints[-1] or bisect_left(endpoints, step) + 1 != event['wave']:
            raise ValueError('coordinate anchor is outside its primitive wave')

    trace_hex = stage['trace']['pairs_hex']
    if trace_hex is not None:
        trace = bytes.fromhex(trace_hex)
        for event in (*result['events'], *result['details']['transfers'], *result['details']['ready'], *events):
            pair = {int(event[key][1:]) for key in ('cell', 'partner')}
            if set(PAIR.unpack_from(trace, (event['step'] - 1) * PAIR.size)) != pair:
                raise ValueError('anchor is not the claimed pair in the literal trace')

    lags = []
    for serial, request in sorted(requests.items()):
        handshakes = [coordinates[serial, index] for index in range(len(depths))]
        if case['layout'] == 'strict':
            require_all_coordinates(replies[serial], handshakes)
        lags.append({'first': min(handshakes) - request, 'last': max(handshakes) - request,
                     'reply': replies[serial] - request})
    return {'lags': lags, 'anchors_sha256': digest(events)}


def execute(job, *, literal=False, reverse=False):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    status, reason, result = 'passed', None, None
    try:
        observed = run(case, audit, literal=literal, reverse=reverse)
        stage, = audit.stages
        verify_transfers(observed, validate_observation(case, observed, stage))
        observed['waves'] = verify_waves({**case, 'layout': 'balanced'}, observed, stage)
        observed['arguments'] = verify_coordinates(case, observed, stage)
        depth = case['depth']
        counted = (56 * depth - 32 if case['layout'] == 'strict' else 30 * depth + 6) * observed['probe_count']
        if (counted != stage['initial_categories']['hidden_component'] or stage['cost']['I'] != stage['cost']['P']
                or any(stage['rule_census'][rule] for rule in ('gd', 'dd', 'de'))):
            raise ValueError('the predicate differs from its gamma/epsilon cell model')
        audit.check_deadline()
        result = observed
    except BudgetExceeded as error:
        status, reason = 'incomplete', str(error), None
    except Exception as error:
        status, reason = 'failed', f'{type(error).__name__}: {error}'
    full = {'case': case, 'status': status, 'reason': reason, 'result': result,
            'cost': audit.totals(), 'stages': audit.stages}
    validate_record({**full, 'seconds': {**audit.seconds, 'elapsed': sum(audit.seconds.values())}}, case, budget)
    fingerprint = digest(full)
    if result is not None:
        del result['details']['coordinates']
    ledgers = [{key: stage[key] for key in ('label', 'cost', 'terminal', 'initial_categories',
                                           'initial_sha256', 'final_sha256', 'rule_census', 'events')}
               | {'trace': {key: value for key, value in stage['trace'].items() if key != 'pairs_hex'}}
               for stage in audit.stages]
    return {**full, 'stages': ledgers, 'execution_sha256': fingerprint}


def summarize(rows, reference):
    comparable, mismatches, prediction = defaultdict(dict), [], []
    for row in rows:
        case, result = row['case'], row['result']
        if row['status'] != 'passed':
            continue
        prior = reference.get(case['reference_id'])
        if prior is None:
            if case['depth'] <= 24:
                mismatches.append(case['id'])
            continue
        same_cost = (row['cost'] == prior['cost'] and row['stages'][0]['rule_census'] == prior['stages'][0]['rule_census'])
        if result['output'] != prior['result']['output'] or (case['layout'] == 'frame' and not same_cost):
            mismatches.append(case['id'])
        comparable[case['reference_id']][case['layout']] = row
    comparisons = []
    for key, pair in comparable.items():
        if set(pair) != {'frame', 'strict'}:
            continue
        baseline = reference[key]
        spans = {layout: row['result']['waves']['span'] for layout, row in {'baseline': baseline, **pair}.items()}
        costs = {layout: row['cost'] for layout, row in {'baseline': baseline, **pair}.items()}
        comparisons.append({'id': key, 'depth': pair['frame']['case']['depth'], 'span': spans, 'cost': costs})
        if pair['frame']['case']['depth'] == 24 and spans['strict'] >= spans['frame']:
            prediction.append(key)
    return comparisons, mismatches, prediction


def _measure(cases, protocol, workers, spool):
    rows, pending = {}, []
    for case in cases:
        path = spool / (digest(case) + '.json.gz') if spool else None
        if path is not None and path.exists():
            checked = read(path)
            row = checked['row']
            if checked['digest'] != digest(row) or row['case'] != case:
                raise ValueError(f'invalid checkpoint for {case["id"]}')
            rows[case['id']] = row
        else:
            pending.append((case, protocol['budget'], protocol['case_seconds']))

    def accept(row):
        case = row['case']
        rows[case['id']] = row
        if spool:
            write(spool / (digest(case) + '.json.gz'), {'digest': digest(row), 'row': row})
        if row['status'] != 'passed':
            print(f'{case["id"]}: {row["status"]}: {row["reason"]}', flush=True)
        if len(rows) % 6 == 0 or case['depth'] >= 16 or len(rows) == len(cases):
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
    if hash_file(REFERENCE) != protocol['reference_sha256']:
        raise ValueError('span reference archive differs from its registered digest')
    prior = read(REFERENCE)
    reference = {row['case']['reference_id']: row for row in prior['measurements'] if row['case']['layout'] == 'balanced'}
    sources = set(prior['manifest']['normalized_sources_sha256']) | {
        'observer_native/balanced_predicate.py', 'observer_native/logic_span.py', 'observer_native/logic_span_campaign.py'}
    hashes = {name: sha256((ROOT / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
              for name in sorted(sources)}
    binding = {'suite': suite, 'protocol_sha256': digest(protocol), 'cases_sha256': digest(cases),
               'reference_sha256': protocol['reference_sha256'], 'normalized_sources_sha256': hashes,
               'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz')}
    spool = checkpoints / digest(binding) if checkpoints else None
    rows = _measure(cases, protocol, workers, spool)
    comparisons, mismatches, prediction = summarize(rows, reference)
    complete = not mismatches and all(row['status'] == 'passed' for row in rows)
    return {'format': 'IC-PREFIX-LOGIC-SPAN-EVIDENCE-1', 'manifest': binding, 'measurements': rows,
            'comparisons': comparisons, 'mismatches': mismatches, 'depth_24_prediction_failures': prediction,
            'complete': complete}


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
            parser.exit(1, 'predicate archive differs from the reconstructed evidence\n')
        print(f'Verified {args.verify}')
    else:
        write(args.output, fresh)
    if not fresh['complete']:
        parser.exit(1, 'one or more registered correctness or resource checks remain unresolved\n')


if __name__ == '__main__':
    main()
