"""Run the frozen primitive prefix experiment and reconstruct its evidence."""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path
from statistics import median
from time import monotonic

from ic_observer_rounds import block_cost, words
from ic_scale import observation
from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import validate_record
from ic_scale.storage import digest, hash_file, read, write


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = Path(__file__).with_name('protocol.json')
RESOURCES = ('I', 'W', 'A', 'P', 'F')
CASE_COUNTS = {'pilot': 13, 'main': 408, 'holdout': 168}


def inventory(protocol, suite):
    for fixture in protocol[suite]:
        depth = fixture['depth']
        hidden_words = words(depth) if fixture['words'] == 'all' else fixture['words']
        plans = [(strategy, None) for strategy in protocol['anchors']]
        plans += [('blocks-' + '+'.join(map(str, sizes)), sizes) for sizes in fixture['blocks']]
        schedules = protocol['schedules'][:1] if suite == 'pilot' else protocol['schedules']
        for hidden in hidden_words:
            for schedule, seed in schedules:
                for strategy, blocks in plans:
                    case = {'id': f'd{depth}-{hidden}-{schedule}-{strategy}', 'depth': depth,
                            'hidden': hidden, 'strategy': strategy, 'schedule': schedule,
                            'seed': seed}
                    if blocks:
                        case['blocks'] = blocks
                    yield case


def expected_batches(case):
    """Construct numbered answers directly from the protocol and hidden word."""
    hidden = case['hidden']
    if case['strategy'] == 'adaptive':
        blocks = [1] * len(hidden)
    elif case['strategy'] == 'fixed-all':
        blocks = [len(hidden)]
    else:
        blocks = case['blocks']
    batches = []
    offset = 0
    for size in blocks:
        batch = []
        for extra in range(size):
            for suffix in words(extra):
                probe = hidden[:offset] + suffix
                # Probe IDs are breadth-first heap indices. The response is
                # computed without the candidate's graph builder or readout.
                index = int('1' + probe, 2) - 1
                batch.append([index, int(hidden.startswith(probe + '1'))])
        batches.append(batch)
        offset += size
    return batches


def validate_observation(case, result, stage):
    batches = expected_batches(case)
    expected = [answer for batch in batches for answer in batch]
    output = result['output']
    if (output['done'] is not True or output['candidates'] != [case['hidden']]
            or output['record'] != expected or result['probe_count'] != len(expected)):
        raise ValueError('terminal transcript differs from the frozen oracle')
    events = result['events']
    if events != stage['events']:
        raise ValueError('terminal and reducer event logs differ')
    requests = {}
    replies = {}
    completed = []
    previous_step = 0
    for event in events:
        role, step = event['role'], event['step']
        if type(step) is not int or not previous_step <= step <= stage['cost']['W'] or step < 1:
            raise ValueError('invalid reducer event order')
        if not isinstance(event['cell'], str) or not isinstance(event['partner'], str):
            raise ValueError('reducer event must identify both interacting cells')
        previous_step = step
        if role == 'completion':
            completed.append(step)
            continue
        event_map = {'request': requests, 'response': replies}.get(role)
        if event_map is None or event['serial'] in event_map:
            raise ValueError('unexpected or repeated reducer event')
        event_map[event['serial']] = event
    if set(requests) != set(range(len(expected))) or set(replies) != set(requests):
        raise ValueError('reducer events omit a probe or reply')

    last_reply = 0
    serial = 0
    boundaries = []
    for batch in batches:
        stop = serial + len(batch)
        first_request = min(requests[index]['step'] for index in range(serial, stop))
        if first_request <= last_reply:
            raise ValueError('next batch started before the previous replies completed')
        for index in range(serial, stop):
            request, reply = requests[index], replies[index]
            query, bit = expected[index]
            if request['q'] != query or reply['q'] != query or reply['bit'] != bit:
                raise ValueError('reducer event differs from the expected probe or reply')
            if not last_reply < request['step'] < reply['step']:
                raise ValueError('request/reply pair violates round causality')
        last_reply = max(replies[index]['step'] for index in range(serial, stop))
        boundaries.append({'first_request': first_request, 'last_reply': last_reply})
        serial = stop
    if len(completed) != 1 or completed[0] <= last_reply:
        raise ValueError('completion did not follow the last reply')
    return boundaries


def execute_case(job):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    result = None
    status = 'passed'
    reason = None
    try:
        audit.check_deadline()
        if 'blocks' in case:
            from .runtime import run
        else:
            run = observation.run
        result = run(case, audit)
        if len(audit.stages) != 1:
            raise ValueError('observer must execute as one native graph')
        result['batch_boundaries'] = validate_observation(case, result, audit.stages[0])
        if 'blocks' in case and not result['details'].get('observer_sha256'):
            raise ValueError('missing digest of the standalone observer graph')
        audit.check_deadline()
    except BudgetExceeded as error:
        status, reason, result = 'incomplete', str(error), None
    except Exception as error:
        status, reason, result = 'failed', f'{type(error).__name__}: {error}', None

    full = {'case': case, 'status': status, 'reason': reason, 'result': result,
            'cost': audit.totals(), 'stages': audit.stages}
    validate_record({**full, 'seconds': {**audit.seconds, 'elapsed': sum(audit.seconds.values())}},
                    case, budget)
    # The compact archive retains the complete transcript and reducer events.
    # Whole terminal graphs and exact pair streams are bound in the full digest.
    ledger = [{key: stage[key] for key in ('label', 'cost', 'terminal', 'initial_categories',
                                          'initial_sha256', 'final_sha256', 'rule_census')}
              | {'trace': {key: value for key, value in stage['trace'].items()
                           if key != 'pairs_hex'}} for stage in audit.stages]
    return {**full, 'stages': ledger, 'execution_sha256': digest(full)}


def compare(rows):
    pairs = defaultdict(list)
    for row in rows:
        case = row['case']
        pairs[(case['depth'], case['hidden'], case['schedule'])].append(row)
    contrasts = defaultdict(list)
    for group in pairs.values():
        for left, right in combinations(group, 2):
            first, second = left['case'], right['case']
            depth = first['depth']
            first_plan, second_plan = first.get('blocks'), second.get('blocks')
            if second_plan is None:
                continue
            probes = sum(2**size - 1 for size in second_plan)
            optimum = block_cost(depth, len(second_plan))
            if first_plan is None:
                if probes != optimum:
                    continue
                kind = f'against-{first["strategy"]}'
            elif len(first_plan) != len(second_plan):
                continue
            elif sorted(first_plan) == sorted(second_plan) and probes == optimum:
                kind = 'optimal-block-permutation'
            elif (probes == optimum) != (sum(2**size - 1 for size in first_plan) == optimum):
                kind = 'unbalanced-minus-balanced'
                if probes == optimum:
                    left, right = right, left
                    first, second = second, first
            else:
                continue
            key = (depth, first['schedule'], kind, first['strategy'], second['strategy'])
            deltas = None
            if left['status'] == right['status'] == 'passed':
                deltas = {name: right['cost'][name] - left['cost'][name] for name in RESOURCES}
            contrasts[key].append((first['id'], second['id'], deltas))

    summaries = []
    for (depth, schedule, kind, first, second), entries in sorted(contrasts.items()):
        measured = [(base, target, delta) for base, target, delta in entries if delta is not None]
        stats = {}
        for metric in ('W', 'P'):
            delta = [value[metric] for _, _, value in measured]
            stats[metric] = {'lower': sum(value < 0 for value in delta),
                             'equal': delta.count(0), 'higher': sum(value > 0 for value in delta),
                             'range': [min(delta), median(delta), max(delta)] if delta else None}
        witness = next(({'base': base, 'target': target, 'delta': delta}
                        for base, target, delta in measured
                        if (kind == 'optimal-block-permutation' and (delta['W'] or delta['P']))
                        or (kind == 'against-fixed-all' and (delta['W'] > 0 or delta['P'] > 0))), None)
        summaries.append({'depth': depth, 'schedule': schedule, 'contrast': kind,
                          'base': first, 'target': second, 'expected_pairs': len(entries),
                          'measured_pairs': len(measured), 'deltas': stats, 'witness': witness})
    return summaries


def source_bindings():
    paths = [
        'observer_native/campaign.py', 'observer_native/runtime.py', 'ic_observer_rounds.py',
        'ic_scale/observation.py', 'ic_scale/audit.py', 'ic_scale/campaign.py', 'ic_scale/storage.py',
        'ic_coherent_output_decoder.py', 'ic_fast_reducer.py', 'ic_m21_runtime.py',
        'ic_native_control_packets.py', 'ic_primitive_port_verifier.py', 'ic_program_suspension.py',
        'ic_research_artifacts.py', 'ic_result_controlled_library.py', 'ic_safe_program_activation.py',
        'ic_schedule_audit.py', 'lafont_ic_macro_builder.py', 'requirements.txt',
    ]
    return {name: sha256((ROOT / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
            for name in paths}


def verdict(contrasts, name):
    selected = [summary for summary in contrasts if summary['contrast'] == name]
    measured = sum(summary['measured_pairs'] for summary in selected)
    expected = sum(summary['expected_pairs'] for summary in selected)
    witnesses = [summary['witness'] for summary in selected if summary['witness'] is not None]
    if witnesses:
        result = 'refuted'
    elif measured == expected and expected:
        result = 'holds-in-complete-suite'
    else:
        result = 'unresolved'
    return {'status': result, 'measured_pairs': measured, 'expected_pairs': expected,
            'first_witness': witnesses[0] if witnesses else None}


def build_report(suite, workers):
    protocol = read(PROTOCOL_PATH)
    cases = list(inventory(protocol, suite))
    if len({case['id'] for case in cases}) != len(cases) or len(cases) != CASE_COUNTS[suite]:
        raise ValueError('missing or repeated cases in the frozen design')
    jobs = [(case, protocol['budget'], protocol['case_seconds']) for case in cases]
    if workers == 1:
        rows = list(map(execute_case, jobs))
    else:
        with ProcessPoolExecutor(workers, mp_context=get_context('spawn')) as pool:
            rows = list(pool.map(execute_case, jobs))
    digests = defaultdict(set)
    schedule_invariants = defaultdict(set)
    for row in rows:
        case = row['case']
        if row['status'] != 'passed':
            continue
        stage = row['stages'][0]
        # Disjoint active pairs commute, so completed rewrites of a fixed
        # graph agree on work and allocations even when its peak differs.
        schedule_invariants[(case['depth'], case['hidden'], case['strategy'])].add(
            digest([stage['initial_sha256'], stage['rule_census'],
                    [row['cost'][key] for key in ('I', 'W', 'A', 'F')]])
        )
        if 'blocks' in case:
            digests[(case['depth'], case['strategy'])].add(row['result']['details']['observer_sha256'])
    topology_mismatches = [list(key) for key, values in sorted(digests.items()) if len(values) != 1]
    schedule_mismatches = [list(key) for key, values in sorted(schedule_invariants.items())
                           if len(values) != 1]
    complete = all(row['status'] == 'passed' for row in rows) and not (
        topology_mismatches or schedule_mismatches
    )
    contrasts = compare(rows)
    return {'format': 'IC-PREFIX-ROUNDS-EVIDENCE-1', 'suite': suite,
            'protocol_sha256': digest(protocol), 'cases_sha256': digest(cases),
            'normalized_sources_sha256': source_bindings(),
            'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz'),
            'complete': complete,
            'schedule_equivalence_groups': len(schedule_invariants),
            'observer_topology_mismatches': topology_mismatches,
            'schedule_mismatches': schedule_mismatches,
            'measurements': rows, 'contrasts': contrasts,
            'propositions': {name: verdict(contrasts, name)
                             for name in ('optimal-block-permutation', 'against-fixed-all')}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--suite', choices=('pilot', 'main', 'holdout'))
    mode.add_argument('--verify', type=Path, metavar='REPORT')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1 or (args.suite and not args.output) or (args.verify and args.output):
        parser.error('use --suite with --output or --verify alone, and choose positive workers')
    if args.verify:
        archived = read(args.verify)
        fresh = build_report(archived['suite'], args.workers)
        if fresh != archived:
            parser.exit(1, 'native experiment differs from the archived reconstruction\n')
        print(f'Verified {args.verify}')
    else:
        fresh = build_report(args.suite, args.workers)
        write(args.output, fresh)
    rows = fresh['measurements']
    print(f'{fresh["suite"]}: {sum(row["status"] == "passed" for row in rows)}/{len(rows)} passed')
    if not fresh['complete']:
        parser.exit(1)


if __name__ == '__main__':
    main()
