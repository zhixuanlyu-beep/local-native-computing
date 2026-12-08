"""Execute and reconstruct the registered coordinate-predicate experiment."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from time import monotonic

from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import validate_record
from ic_scale.storage import canonical, digest, hash_file, read, write

from .campaign import validate_observation
from .compact_campaign import METRICS, inventory
from .predicate import run


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('predicate_protocol.json')
REFERENCE = ROOT / 'results/observer_native/compact-matrix.json.gz'
REFERENCE_SHA256 = 'c2cce6bfd03e5b4c2c7b95e84411a40268b5fc3d52b82d43baf25a552c1eab7d'
CASES = {'pilot': 6, 'matrix': 126}


def verify_counts(case, result, stage):
    depth = case['depth']
    sites = 2**depth - 1
    queries = result['probe_count']
    final_queries = 2**case['blocks'][-1] - 1
    expected = {'observer': (8 * depth + 4) * sites + 12 * queries + 2 * final_queries + 2,
                'hidden_component': queries * (30 * depth + 6)}
    if stage['initial_categories'] != expected or result['details']['query_cells'] != sites * (6 * depth - 1):
        raise ValueError('initial resources disagree with the coordinate-predicate count')
    cost = stage['cost']
    if (cost['I'] != cost['P'] or 2 * cost['W'] > 3 * cost['I']
            or any(stage['rule_census'][rule] for rule in ('gd', 'dd', 'de'))):
        raise ValueError('resource ledger escapes the gamma/epsilon bound')


def execute(job):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    status, reason, result = 'passed', None, None
    try:
        observed = run(case, audit)
        if len(audit.stages) != 1:
            raise ValueError('predicate observer did not run in one primitive graph')
        observed['batch_boundaries'] = validate_observation(case, observed, audit.stages[0])
        verify_counts(case, observed, audit.stages[0])
        audit.check_deadline()
        result = observed
    except BudgetExceeded as error:
        status, reason = 'incomplete', str(error)
    except Exception as error:
        status, reason = 'failed', f'{type(error).__name__}: {error}'
    full = {'case': case, 'status': status, 'reason': reason, 'result': result,
            'cost': audit.totals(), 'stages': audit.stages}
    validate_record({**full, 'seconds': {**audit.seconds, 'elapsed': sum(audit.seconds.values())}},
                    case, budget)
    ledger = [{key: stage[key] for key in ('label', 'cost', 'terminal', 'initial_categories',
                                          'initial_sha256', 'final_sha256', 'rule_census', 'events')}
              | {'trace': {key: value for key, value in stage['trace'].items() if key != 'pairs_hex'}}
              for stage in audit.stages]
    return {**full, 'stages': ledger, 'execution_sha256': digest(full)}


def measure(cases, budget, seconds, workers, spool):
    records, pending = {}, []
    for case in cases:
        case_id = case['id']
        saved = sorted((spool / case_id).glob('*.json.gz')) if spool else []
        if len(saved) > 1:
            raise ValueError(f'conflicting checkpoints for {case_id}')
        if not saved:
            pending.append((case, budget, seconds))
            continue
        row = read(saved[0])
        if row['case'] != case or saved[0].name != digest(row) + '.json.gz':
            raise ValueError(f'invalid checkpoint for {case_id}')
        records[case_id] = row

    def save(row):
        case = row['case']
        records[case['id']] = row
        if spool:
            write(spool / case['id'] / (digest(row) + '.json.gz'), row)
        if row['status'] != 'passed':
            print(f'{case["id"]}: {row["status"]}: {row["reason"]}', flush=True)
        if case['depth'] >= 10 or len(records) % 6 == 0:
            print(f'{len(records)}/{len(cases)} recorded', flush=True)

    if workers == 1:
        for job in pending:
            save(execute(job))
    elif pending:
        with ProcessPoolExecutor(workers, mp_context=get_context('spawn')) as pool:
            for future in as_completed([pool.submit(execute, job) for job in pending]):
                save(future.result())
    return [records[case['id']] for case in cases]


def _range(values):
    return [min(values), max(values)] if values else None


def summarize(rows, reference_rows, paired_depths):
    by_depth = defaultdict(list)
    archive = {row['case']['id']: row for row in reference_rows}
    for row in rows:
        by_depth[row['case']['depth']].append(row)
    summaries = []
    for depth, group in sorted(by_depth.items()):
        accepted = [row for row in group if row['status'] == 'passed']
        pairs, mismatches = [], []
        shapes, schedules = defaultdict(set), defaultdict(set)
        for row in accepted:
            case, result, stage = row['case'], row['result'], row['stages'][0]
            shapes[case['strategy']].add(result['details']['observer_sha256'])
            invariant = [stage['initial_sha256'], stage['rule_census'],
                         [row['cost'][name] for name in ('I', 'W', 'A', 'F')]]
            schedules[(case['hidden'], case['strategy'])].add(digest(invariant))
            if depth not in paired_depths:
                continue
            source = archive.get(case['id'])
            if (source is None or source['status'] != 'passed'
                    or source['result']['output'] != result['output']):
                mismatches.append(case['id'])
                continue
            pairs.append({'id': case['id'], 'delta': {k: row['cost'][k] - source['cost'][k]
                                                     for k in METRICS}})
        summaries.append({'depth': depth, 'cases': len(group), 'passed': len(accepted),
                          'probe_counts': sorted({r['result']['probe_count'] for r in accepted}),
                          'ranges': {k: _range([r['cost'][k] for r in accepted]) for k in METRICS},
                          'component_cells': _range([r['stages'][0]['initial_categories']['hidden_component']
                                                     for r in accepted]),
                          'pairs': pairs, 'paired_delta_ranges': {k: _range([r['delta'][k] for r in pairs])
                                                                  for k in METRICS},
                          'mismatches': mismatches,
                          'shape_matches': all(len(group) == 1 for group in shapes.values()),
                          'schedule_matches': all(len(group) == 1 for group in schedules.values())})
    return summaries


def make_manifest(suite, protocol, cases):
    sources = ('observer_native/predicate.py', 'observer_native/predicate_component.py',
               'observer_native/predicate_splice.py',
               'observer_native/predicate_campaign.py', 'observer_native/campaign.py',
               'observer_native/compact_campaign.py', 'ic_observer_rounds.py',
               'ic_scale/observation.py', 'ic_scale/campaign.py', 'ic_scale/storage.py',
               'ic_scale/audit.py', 'ic_primitive_port_verifier.py', 'ic_evidence_json.py',
               'ic_fast_reducer.py', 'ic_research_artifacts.py', 'ic_schedule_audit.py',
               'ic_coherent_output_decoder.py', 'ic_m21_runtime.py', 'ic_native_control_packets.py',
               'ic_safe_program_activation.py', 'lafont_ic_macro_builder.py', 'requirements.txt')
    if hash_file(REFERENCE) != REFERENCE_SHA256:
        raise ValueError('the compact reference differs from the bound published archive')
    return {'suite': suite, 'cases_sha256': digest(cases), 'protocol_sha256': digest(protocol),
            'compact_reference_sha256': REFERENCE_SHA256,
            'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz'),
            'normalized_sources_sha256': {name: sha256((ROOT / name).read_bytes()
                    .replace(b'\r\n', b'\n')).hexdigest() for name in sources}}


def build_report(suite, workers, checkpoints):
    protocol = read(PROTOCOL)
    cases = list(inventory(protocol, suite))
    if len(cases) != CASES[suite] or len({case['id'] for case in cases}) != len(cases):
        raise ValueError('case inventory differs from the registered experiment')
    manifest = make_manifest(suite, protocol, cases)
    spool = checkpoints / digest(manifest) if checkpoints else None
    rows = measure(cases, protocol['budget'], protocol['case_seconds'], workers, spool)
    paired_depths = {entry['depth'] for entry in protocol['cases'] if 'reference' in entry}
    summaries = summarize(rows, read(REFERENCE)['measurements'], paired_depths)
    complete = all(s['passed'] == s['cases'] and not s['mismatches'] and s['shape_matches']
                   and s['schedule_matches'] for s in summaries)
    return {'format': 'IC-PREFIX-PREDICATE-EVIDENCE-1', 'manifest': manifest,
            'complete': complete, 'by_depth': summaries, 'measurements': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--suite', choices=CASES)
    mode.add_argument('--verify', type=Path)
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
            parser.exit(1, 'predicate archive differs from the reconstructed evidence\n')
        print(f'Verified {args.verify}')
    else:
        fresh = build_report(args.suite, args.workers, args.checkpoints)
        write(args.output, fresh)
    if not fresh['complete']:
        parser.exit(1, 'one or more registered predicate tests remain unresolved\n')


if __name__ == '__main__':
    main()
