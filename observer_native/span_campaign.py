"""Reconstruct the registered primitive-span comparisons."""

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
from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import validate_record
from ic_scale.storage import canonical, digest, hash_file, read, write

from .campaign import validate_observation
from .span import run
from .stream_campaign import verify_transfers


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('span_protocol.json')
REFERENCES = {name: ROOT / f'results/observer_native/{file}-matrix.json.gz'
              for name, file in (('serial', 'stream'), ('batch', 'batch'))}
COUNTS = {'pilot': 6, 'matrix': 126}


def inventory(protocol, suite):
    for group in protocol['cases']:
        depth = group['depth']
        if suite == 'pilot' and depth != 3:
            continue
        hidden_words = words(depth) if group['words'] == 'all' else group['words']
        for hidden in ('101',) if suite == 'pilot' else hidden_words:
            for blocks in group['blocks']:
                strategy = 'blocks-' + '+'.join(map(str, blocks))
                base = f'd{depth}-{hidden}-fifo-{strategy}'
                for layout in protocol['layouts']:
                    yield {'id': f'{base}-{layout}', 'reference_id': base, 'layout': layout,
                           'depth': depth, 'hidden': hidden, 'blocks': blocks, 'strategy': strategy,
                           'schedule': 'fifo', 'seed': None}


def verify_waves(case, result, stage):
    widths = result['wave_sizes']
    endpoints = list(accumulate(widths))
    if not endpoints or endpoints[-1] != stage['cost']['W'] or any(type(w) is not int or w <= 0 for w in widths):
        raise ValueError('wave sizes do not partition the primitive reduction trace')
    transfers, ready = (result['details'][key] for key in ('transfers', 'ready'))
    if len(ready) != len(transfers):
        raise ValueError('expected one launch token for each transferred prefix block')
    for event in (*result['events'], *transfers, *ready):
        if not 1 <= event['step'] <= endpoints[-1] or event['wave'] != bisect_left(endpoints, event['step']) + 1:
            raise ValueError('anchor wave does not contain its primitive event')

    requests = {e['serial']: e['wave'] for e in result['events'] if e['role'] == 'request'}
    replies = {e['serial']: e['wave'] for e in result['events'] if e['role'] == 'response'}
    if any(requests[i] >= replies[i] for i in requests):
        raise ValueError('a request and its reply must occupy distinct ordered waves')
    counts = [2**b - 1 for b in case['blocks']]
    start, last_launch = 0, 0
    boundaries = []
    for index, (width, count) in enumerate(zip(case['blocks'], counts, strict=True)):
        stop = start + count
        first = min(requests[i] for i in range(start, stop))
        end = max(replies[i] for i in range(start, stop))
        if first <= last_launch:
            raise ValueError('a request entered its launch wave or an earlier wave')
        boundary = {'first_request': first, 'last_reply': end}
        if index < len(counts) - 1:
            transfer, launch = transfers[index], ready[index]
            leaves = 1 + 2 * width * sum(counts[index + 1:])
            expected = leaves.bit_length() - 1 if case['layout'] == 'balanced' else leaves - 1
            if (launch['block'] != index or launch['bits'] != transfer['bits'] or end >= transfer['wave']
                    or launch['wave'] - transfer['wave'] != expected):
                raise ValueError('the ready-token wave lag differs from the bundle frame depth')
            boundary.update({'bundle': transfer['wave'], 'ready': launch['wave'], 'leaf_depth': expected})
            last_launch = launch['wave']
        boundaries.append(boundary)
        start = stop
    completion, = (event['wave'] for event in result['events'] if event['role'] == 'completion')
    if completion <= boundaries[-1]['last_reply']:
        raise ValueError('completion must occupy a later wave than the last reply')
    return {'span': len(widths), 'max_width': max(widths), 'completion': completion, 'boundaries': boundaries}


def execute(job, *, literal=False, reverse=False):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    status, reason, result = 'passed', None, None
    try:
        observed = run(case, audit, literal=literal, reverse=reverse)
        stage, = audit.stages
        boundaries = validate_observation(case, observed, stage)
        verify_transfers(observed, boundaries)
        observed['waves'] = verify_waves(case, observed, stage)
        if any(stage['rule_census'][rule] for rule in ('gd', 'dd', 'de')) or stage['cost']['I'] != stage['cost']['P']:
            raise ValueError('the observer escapes the registered gamma/epsilon fragment')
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


def summarize(rows, references):
    groups = defaultdict(dict)
    mismatches = []
    for row in rows:
        case, result = row['case'], row['result']
        if row['status'] != 'passed':
            continue
        key, layout = case['reference_id'], case['layout']
        archive = references['serial' if layout == 'serial' else 'batch'][key]
        stage, = row['stages']
        original, = archive['stages']
        if (archive['status'] != 'passed' or result['output'] != archive['result']['output']
                or row['cost'] != archive['cost'] or stage['rule_census'] != original['rule_census']
                or (layout != 'balanced' and stage['initial_sha256'] != original['initial_sha256'])):
            mismatches.append(case['id'])
        groups[key][layout] = row
    pairs = []
    for key, layouts in groups.items():
        if set(layouts) != {'serial', 'batch', 'balanced'}:
            continue
        depth = layouts['batch']['case']['depth']
        spans = {layout: row['result']['waves']['span'] for layout, row in layouts.items()}
        pairs.append({'depth': depth, 'id': key, 'spans': spans,
                      'batch_saving': spans['serial'] - spans['batch'],
                      'balanced_saving': spans['batch'] - spans['balanced']})
    prediction = [pair['id'] for pair in pairs if pair['depth'] == 24 and pair['balanced_saving'] <= 0]
    return pairs, mismatches, prediction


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
        if len(rows) % 6 == 0 or row['case']['depth'] >= 16:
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
    archives, references = {}, {}
    for layout, path in REFERENCES.items():
        if hash_file(path) != protocol['reference_sha256'][layout]:
            raise ValueError(f'{layout} reference archive differs from the registered file')
        archives[layout] = read(path)
        references[layout] = {row['case']['id']: row for row in archives[layout]['measurements']}
    sources = {'observer_native/span.py', 'observer_native/span_campaign.py',
               'observer_native/balanced_transfer.py'}
    for archive in archives.values():
        sources.update(archive['manifest']['normalized_sources_sha256'])
    hashes = {name: sha256((ROOT / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
              for name in sorted(sources)}
    binding = {'suite': suite, 'protocol_sha256': digest(protocol), 'cases_sha256': digest(cases),
               'reference_sha256': protocol['reference_sha256'], 'normalized_sources_sha256': hashes,
               'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz')}
    spool = checkpoints / digest(binding) if checkpoints else None
    rows = _measure(cases, protocol, workers, spool)
    pairs, mismatches, prediction = summarize(rows, references)
    complete = len(pairs) * 3 == len(cases) and not mismatches and all(r['status'] == 'passed' for r in rows)
    return {'format': 'IC-PREFIX-SPAN-EVIDENCE-1', 'manifest': binding, 'measurements': rows, 'pairs': pairs,
            'mismatches': mismatches, 'depth_24_prediction_failures': prediction, 'complete': complete}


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
            parser.exit(1, 'span archive differs from the reconstructed evidence\n')
        print(f'Verified {args.verify}')
    else:
        write(args.output, fresh)
    if not fresh['complete']:
        parser.exit(1, 'one or more registered span tests remain unresolved\n')


if __name__ == '__main__':
    main()
