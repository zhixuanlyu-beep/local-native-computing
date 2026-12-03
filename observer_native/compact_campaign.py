"""Measure and independently reconstruct the frozen compact-address campaign."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from time import monotonic

from ic_observer_rounds import block_cost, words
from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import validate_record
from ic_scale.storage import canonical, digest, hash_file, read, write

from .campaign import validate_observation
from .compact import run


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('compact_protocol.json')
METRICS = ('I', 'W', 'A', 'P', 'F')
COUNT = {'pilot': 6, 'matrix': 108}
REFERENCE_HASHES = {
    'main': '56015cf6ab282a1f55febb6e52c5c6bd1d2798c2e20789c81de9f58e49f0033c',
    'holdout': 'faf88792e228a0e22400cd13e19586bc8a92c4d9c5560b6c4b4067bfa217791b',
}


def inventory(protocol, suite):
    for group in protocol['cases']:
        depth = group['depth']
        if suite == 'pilot' and depth != 3:
            continue
        hidden_words = words(depth) if group['words'] == 'all' else group['words']
        if suite == 'pilot':
            hidden_words = ('101',)
        for hidden in hidden_words:
            for schedule, seed in protocol['schedules']:
                for blocks in group['blocks']:
                    if sum(blocks) != depth or sum(2**b - 1 for b in blocks) != block_cost(depth, len(blocks)):
                        raise ValueError('frozen block plan is not query optimal')
                    strategy = 'blocks-' + '+'.join(map(str, blocks))
                    yield {'id': f'd{depth}-{hidden}-{schedule}-{strategy}', 'depth': depth,
                           'hidden': hidden, 'schedule': schedule, 'seed': seed,
                           'blocks': blocks, 'strategy': strategy}


def execute(job):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    status, reason, output = 'passed', None, None
    try:
        result = run(case, audit)
        if len(audit.stages) != 1:
            raise ValueError('compact observer did not use one graph')
        result['batch_boundaries'] = validate_observation(case, result, audit.stages[0])
        audit.check_deadline()
        output = result
    except BudgetExceeded as error:
        status, reason = 'incomplete', str(error)
    except Exception as error:
        status, reason = 'failed', f'{type(error).__name__}: {error}'
    full = {'case': case, 'status': status, 'reason': reason, 'result': output,
            'cost': audit.totals(), 'stages': audit.stages}
    validate_record({**full, 'seconds': {**audit.seconds, 'elapsed': sum(audit.seconds.values())}},
                    case, budget)
    ledger = [{key: stage[key] for key in ('label', 'cost', 'terminal', 'initial_categories',
                                          'initial_sha256', 'final_sha256', 'rule_census', 'events')}
              | {'trace': {key: value for key, value in stage['trace'].items() if key != 'pairs_hex'}}
              for stage in audit.stages]
    return {**full, 'stages': ledger, 'execution_sha256': digest(full)}


def legacy_selector_cells(depth):
    """Exact selector-only size of the published flat-address observer."""
    return (2**depth - 1) * (2**(depth + 1) - 4)


def layout_delta(depth, queries):
    """Compact minus legacy initial cells when only address wiring changes."""
    return 2 * depth * (2**depth - 1) - legacy_selector_cells(depth) + 2 * queries


def summarize(rows, archives, paired_depths):
    references = {row['case']['id']: row for report in archives.values()
                  for row in report['measurements']}
    depths = defaultdict(list)
    for row in rows:
        depths[row['case']['depth']].append(row)
    summaries = []
    for depth, group in sorted(depths.items()):
        passed = [row for row in group if row['status'] == 'passed']
        pairs = []
        discrepancies = []
        topology = defaultdict(set)
        schedules = defaultdict(set)
        for row in passed:
            case = row['case']
            result = row['result']
            stage = row['stages'][0]
            topology[case['strategy']].add(result['details']['observer_sha256'])
            schedules[(case['hidden'], case['strategy'])].add(digest(
                [stage['initial_sha256'], stage['rule_census'], [row['cost'][k] for k in ('I', 'W', 'A', 'F')]]
            ))
            old = references.get(case['id'])
            if old is None:
                if depth in paired_depths:
                    discrepancies.append(case['id'])
                continue
            delta = {m: row['cost'][m] - old['cost'][m] for m in METRICS}
            equivalent = old['status'] == 'passed' and old['result']['output'] == result['output']
            predicted_delta = layout_delta(depth, result['probe_count'])
            if not equivalent or delta['I'] != predicted_delta or delta['I'] >= 0:
                discrepancies.append(case['id'])
            pairs.append({'id': case['id'], 'delta': delta, 'equivalent': equivalent,
                          'predicted_initial_delta': predicted_delta})
        shape_matches = all(len(choices) == 1 for choices in topology.values())
        schedule_matches = all(len(choices) == 1 for choices in schedules.values())
        ranges = {m: [min(row['cost'][m] for row in passed), max(row['cost'][m] for row in passed)]
                  for m in METRICS} if passed else None
        delta_ranges = {m: [min(pair['delta'][m] for pair in pairs), max(pair['delta'][m] for pair in pairs)]
                        for m in METRICS} if pairs else None
        summaries.append({'depth': depth, 'case_count': len(group), 'passed': len(passed),
                          'legacy_selector_cells': legacy_selector_cells(depth),
                          'compact_selector_cells': 2 * depth * (2**depth - 1),
                          'ranges': ranges, 'paired_delta_ranges': delta_ranges, 'pairs': pairs,
                          'paired_discrepancies': discrepancies, 'shape_matches': shape_matches,
                          'schedule_matches': schedule_matches})
    return summaries


def bindings():
    sources = ('compact.py', 'compact_selector.py', 'compact_campaign.py', 'campaign.py')
    paths = [ROOT / 'observer_native' / name for name in sources] + [
        ROOT / name for name in ('ic_observer_rounds.py', 'ic_m21_runtime.py', 'ic_primitive_port_verifier.py',
                                 'ic_fast_reducer.py', 'ic_schedule_audit.py', 'ic_research_artifacts.py',
                                 'ic_native_control_packets.py', 'ic_safe_program_activation.py',
                                 'ic_program_suspension.py', 'lafont_ic_macro_builder.py',
                                 'ic_scale/observation.py', 'ic_scale/audit.py', 'ic_scale/campaign.py')]
    archived = {name: ROOT / f'results/observer_native/{name}.json.gz' for name in ('main', 'holdout')}
    archive_hashes = {name: hash_file(path) for name, path in archived.items()}
    if archive_hashes != REFERENCE_HASHES:
        raise ValueError('paired references differ from the frozen publication')
    return {'normalized_sources_sha256': {p.relative_to(ROOT).as_posix():
                sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest() for p in paths},
            'archives_sha256': archive_hashes,
            'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz')}, archived


def measure(cases, protocol, workers, spool):
    rows = {}
    pending = []
    for case in cases:
        case_id = case['id']
        saved = sorted((spool / case_id).glob('*.json.gz')) if spool else []
        if len(saved) > 1:
            raise ValueError(f'checkpoint has conflicting measurements for {case_id}')
        if saved:
            row = read(saved[0])
            if row['case'] != case or saved[0].name != digest(row) + '.json.gz':
                raise ValueError('checkpoint does not match its frozen case')
            rows[case_id] = row
        else:
            pending.append((case, protocol['budget'], protocol['case_seconds']))

    def record(row):
        case_id = row['case']['id']
        if row['status'] != 'passed':
            print(f'{case_id}: {row["status"]}: {row["reason"]}', flush=True)
        if spool:
            write(spool / case_id / (digest(row) + '.json.gz'), row)
        rows[case_id] = row
        if row['case']['depth'] >= 8 or len(rows) % 6 == 0:
            print(f'{len(rows)}/{len(cases)} recorded', flush=True)

    if workers == 1:
        for job in pending:
            record(execute(job))
    elif pending:
        with ProcessPoolExecutor(workers, mp_context=get_context('spawn')) as pool:
            futures = [pool.submit(execute, job) for job in pending]
            for future in as_completed(futures):
                record(future.result())
    return [rows[case['id']] for case in cases]


def build_report(suite, workers, checkpoints=None):
    protocol = read(PROTOCOL)
    cases = list(inventory(protocol, suite))
    if len(cases) != COUNT[suite] or len({case['id'] for case in cases}) != len(cases):
        raise ValueError('case inventory differs from the frozen design')
    digests, archives = bindings()
    manifest = {'suite': suite, 'cases_sha256': digest(cases), 'protocol_sha256': digest(protocol),
                **digests}
    spool = checkpoints / digest(manifest) if checkpoints else None
    rows = measure(cases, protocol, workers, spool)
    paired_depths = {entry['depth'] for entry in protocol['cases'] if 'reference' in entry}
    summaries = summarize(rows, {name: read(path) for name, path in archives.items()}, paired_depths)
    complete = all(s['passed'] == s['case_count'] and not s['paired_discrepancies']
                   and s['shape_matches'] and s['schedule_matches'] for s in summaries)
    return {'format': 'IC-COMPACT-PREFIX-EVIDENCE-1', 'manifest': manifest,
            'complete': complete, 'by_depth': summaries, 'measurements': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--suite', choices=COUNT)
    modes.add_argument('--verify', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--checkpoints', type=Path)
    parser.add_argument('--workers', type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or (args.suite and not args.output) or (args.verify and args.output):
        parser.error('use --suite with --output or --verify alone, and choose positive workers')
    if args.verify:
        expected = read(args.verify)
        fresh = build_report(expected['manifest']['suite'], args.workers, args.checkpoints)
        if canonical(fresh) != canonical(expected):
            parser.exit(1, 'compact archive differs from the reconstructed evidence\n')
        print(f'Verified {args.verify}')
    else:
        fresh = build_report(args.suite, args.workers, args.checkpoints)
        write(args.output, fresh)
    if not fresh['complete']:
        parser.exit(1, 'one or more frozen compact-address tests remain unresolved\n')


if __name__ == '__main__':
    main()
