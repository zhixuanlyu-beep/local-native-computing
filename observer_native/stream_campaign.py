"""Execute and reconstruct the registered native block-transfer experiment."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
from time import monotonic

from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import validate_record
from ic_scale.storage import canonical, digest, hash_file, read, write

from .campaign import validate_observation
from .predicate_campaign import inventory, summarize
from .stream import run


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = Path(__file__).with_name('stream_protocol.json')
REFERENCE = ROOT / 'results/observer_native/predicate-matrix.json.gz'
REFERENCE_SHA256 = '72715c155d13e4877d8e41fff5b1eaa43ef8f2047dcb2726be37f41774ec786b'
CASE_COUNTS = {'pilot': 6, 'matrix': 126}


def verify_transfers(result, boundaries):
    chunks = result['details']['block_chunks']
    transfers = result['details']['transfers']
    if len(chunks) != len(boundaries) or len(transfers) != len(chunks) - 1:
        raise ValueError('native block transfer count differs from the transcript')
    for index, event in enumerate(transfers):
        if event['block'] != index or event['bits'] != chunks[index]:
            raise ValueError('native bundle bits differ from the learned block')
        if not boundaries[index]['last_reply'] < event['step'] < boundaries[index + 1]['first_request']:
            raise ValueError('native bundle transfer violates round causality')


def observer_cell_count(depth, blocks):
    """Exact static observer size, including every unselected local bundle."""
    counts = [2**width - 1 for width in blocks]
    q = sum(counts)
    prefix_width, remaining = 0, q
    cells = 3 * q + counts[-1] + len(blocks) - 1
    for width, count in zip(blocks, counts, strict=True):
        cells += count * (8 * depth - 6 * prefix_width + 2)
        prefix_width += width
        remaining -= count
        if remaining:
            uses = width * remaining
            cells += 2**width * (8 * uses + 1) + 2 * uses
    return cells


def check_resource_bound(case, result, stage):
    cost = stage['cost']
    q, d = result['probe_count'], case['depth']
    if stage['initial_categories']['hidden_component'] != q * (30 * d + 6):
        raise ValueError('hidden component differs from the bound predicate construction')
    if stage['initial_categories']['observer'] != observer_cell_count(d, case['blocks']):
        raise ValueError('observer size disagrees with the serial-slot and local-bundle count')
    if (cost['P'] != cost['I'] or 2 * cost['W'] > 3 * cost['I']
            or any(stage['rule_census'][rule] for rule in ('gd', 'dd', 'de'))):
        raise ValueError('streamed observer escapes the gamma/epsilon resource bound')


def execute(job):
    case, budget, seconds = job
    audit = Audit(case, budget, monotonic() + seconds)
    status, reason, result = 'passed', None, None
    try:
        observed = run(case, audit)
        if len(audit.stages) != 1:
            raise ValueError('block transfer must run in one primitive graph')
        stage = audit.stages[0]
        observed['batch_boundaries'] = validate_observation(case, observed, stage)
        verify_transfers(observed, observed['batch_boundaries'])
        check_resource_bound(case, observed, stage)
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
    ledgers = [{key: stage[key] for key in ('label', 'cost', 'terminal', 'initial_categories',
                                           'initial_sha256', 'final_sha256', 'rule_census', 'events')}
               | {'trace': {key: value for key, value in stage['trace'].items() if key != 'pairs_hex'}}
               for stage in audit.stages]
    return {**full, 'stages': ledgers, 'execution_sha256': digest(full)}


def measure(cases, protocol, workers, spool):
    records, pending = {}, []
    for case in cases:
        case_id = case['id']
        saved = sorted((spool / case_id).glob('*.json.gz')) if spool else []
        if len(saved) > 1:
            raise ValueError(f'conflicting checkpoints for {case_id}')
        if not saved:
            pending.append((case, protocol['budget'], protocol['case_seconds']))
            continue
        row = read(saved[0])
        if row['case'] != case or saved[0].name != digest(row) + '.json.gz':
            raise ValueError(f'invalid checkpoint for {case_id}')
        records[case_id] = row

    def store(row):
        case_id = row['case']['id']
        records[case_id] = row
        if spool:
            write(spool / case_id / (digest(row) + '.json.gz'), row)
        if row['status'] != 'passed':
            print(f'{case_id}: {row["status"]}: {row["reason"]}', flush=True)
        if len(records) % 6 == 0 or row['case']['depth'] >= 16:
            print(f'{len(records)}/{len(cases)} recorded', flush=True)

    if workers == 1:
        for job in pending:
            store(execute(job))
    elif pending:
        with ProcessPoolExecutor(workers, mp_context=get_context('spawn')) as pool:
            for future in as_completed([pool.submit(execute, job) for job in pending]):
                store(future.result())
    return [records[case['id']] for case in cases]


def manifest(suite, protocol, cases):
    sources = ('observer_native/stream.py', 'observer_native/stream_observer.py',
               'observer_native/stream_campaign.py', 'observer_native/predicate_component.py',
               'observer_native/predicate_splice.py', 'observer_native/campaign.py',
               'observer_native/predicate_campaign.py', 'observer_native/compact_campaign.py',
               'ic_observer_rounds.py', 'ic_scale/observation.py', 'ic_scale/audit.py',
               'ic_scale/campaign.py', 'ic_scale/storage.py', 'ic_m21_runtime.py',
               'ic_primitive_port_verifier.py', 'ic_fast_reducer.py', 'ic_schedule_audit.py',
               'ic_research_artifacts.py', 'ic_coherent_output_decoder.py',
               'ic_native_control_packets.py', 'ic_safe_program_activation.py',
               'lafont_ic_macro_builder.py', 'requirements.txt')
    if hash_file(REFERENCE) != REFERENCE_SHA256:
        raise ValueError('predicate reference differs from the bound published archive')
    hashes = {name: sha256((ROOT / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
              for name in sources}
    return {'suite': suite, 'cases_sha256': digest(cases), 'protocol_sha256': digest(protocol),
            'predicate_reference_sha256': REFERENCE_SHA256, 'normalized_sources_sha256': hashes,
            'control_library_sha256': hash_file(ROOT / 'results/structure_library.json.gz')}


def build_report(suite, workers, checkpoints):
    protocol = read(PROTOCOL)
    cases = list(inventory(protocol, suite))
    if len(cases) != CASE_COUNTS[suite] or len({case['id'] for case in cases}) != len(cases):
        raise ValueError('case inventory differs from the registered stream experiment')
    binding = manifest(suite, protocol, cases)
    spool = checkpoints / digest(binding) if checkpoints else None
    observations = measure(cases, protocol, workers, spool)
    paired = {entry['depth'] for entry in protocol['cases'] if entry.get('reference') == 'predicate'}
    summaries = summarize(observations, read(REFERENCE)['measurements'], paired)
    complete = all(s['passed'] == s['cases'] and not s['mismatches'] and s['shape_matches']
                   and s['schedule_matches'] for s in summaries)
    return {'format': 'IC-PREFIX-STREAM-EVIDENCE-1', 'manifest': binding,
            'measurements': observations, 'by_depth': summaries, 'complete': complete}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--suite', choices=CASE_COUNTS)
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
            parser.exit(1, 'stream archive differs from the reconstructed evidence\n')
        print(f'Verified {args.verify}')
    else:
        fresh = build_report(args.suite, args.workers, args.checkpoints)
        write(args.output, fresh)
    if not fresh['complete']:
        parser.exit(1, 'one or more registered stream tests remain unresolved\n')


if __name__ == '__main__':
    main()
