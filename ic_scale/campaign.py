"""Execute, archive, and independently reconstruct the frozen suites."""

from collections import Counter
from importlib import import_module
from multiprocessing import TimeoutError, get_context
from pathlib import Path
from time import monotonic, perf_counter

from ic_primitive_port_verifier import RULES
from ic_research_artifacts import GraphSpec

from . import analysis
from .audit import Audit, BATCH_STEPS, BudgetExceeded, FULL_TRACE_STEPS, PAIR, TIMINGS, Trace
from .fixtures import BUDGET, SECONDS, WORKERS, cases, manifest
from .storage import digest, hash_file, read, write


FORMAT = 'IC-SCALE-1'


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def run_case(case, budget, deadline=float('inf')):
    started = perf_counter()
    audit = Audit(case, budget, deadline)
    result, reason = None, None
    try:
        audit.check_deadline()
        result = import_module(f'.{case["family"]}', __package__).run(case, audit)
        status = 'passed'
    except BudgetExceeded as error:
        status, reason = 'incomplete', str(error)
    except Exception as error:
        status, reason = 'failed', f'{type(error).__name__}: {error}'
    return {'case': case, 'status': status, 'reason': reason, 'cost': audit.totals(),
            'stages': audit.stages, 'result': result,
            'seconds': {**audit.seconds, 'elapsed': perf_counter() - started}}


def replay_digest(record):
    return digest({key: value for key, value in record.items() if key != 'seconds'})


def _validate_trace(trace, steps):
    _require(trace['format'] == 'u32le-cell-pairs-v1' and trace['steps'] == steps,
             'ordered trace step count or format differs')
    batches = trace['batches']
    expected = [(start + 1, min(BATCH_STEPS, steps - start)) for start in range(0, steps, BATCH_STEPS)]
    _require([(batch['first'], batch['steps']) for batch in batches] == expected,
             'ordered trace batches are not contiguous')
    hashes = [trace['sha256'], *(batch['sha256'] for batch in batches)]
    _require(all(len(value) == 64 and bytes.fromhex(value).hex() == value for value in hashes),
             'invalid ordered trace digest')
    if steps > FULL_TRACE_STEPS:
        _require(trace['pairs_hex'] is None, 'unexpected full records in a batched trace')
        return
    raw = bytes.fromhex(trace['pairs_hex'])
    _require(len(raw) == PAIR.size * steps, 'full primitive trace length differs')
    full = Trace()
    size = BATCH_STEPS * PAIR.size
    for i in range(0, len(raw), size):
        full.pending = bytearray(raw[i:i + size])
        full.steps += len(full.pending) // PAIR.size
        full.flush()
    _require(full.evidence() == trace, 'full primitive records and trace digests differ')


def validate_record(record, case, budget):
    _require(record['case'] == case, 'archive case differs from frozen case')
    status = record['status']
    _require(status in ('passed', 'failed', 'incomplete'), 'unknown execution status')
    times = record['seconds']
    _require(set(times) == {*TIMINGS, 'elapsed'} and all(type(s) in (int, float) and s >= 0 for s in times.values()),
             'invalid host timings')
    stages = record['stages']
    _require(len(stages) == len({stage['label'] for stage in stages}), 'duplicate reduction stage')
    for stage in stages:
        _require(isinstance(stage['events'], list), 'stage event log must be ordered')
        cost, census = stage['cost'], stage['rule_census']
        _require(set(cost) == {'I', 'W', 'A', 'P', 'F'}
                 and all(type(n) is int and n >= 0 for n in cost.values()), 'invalid resource ledger')
        _require(set(census) == {''.join(rule) for rule in RULES}
                 and all(type(n) is int and n >= 0 for n in census.values()), 'invalid rule census')
        _require(sum(census.values()) == cost['W'] and cost['A'] == cost['F'] + 2 * cost['W']
                 and cost['I'] + sum(census[''.join(rule)] * len(rhs[0]) for rule, rhs in RULES.items()) == cost['A']
                 and max(cost['I'], cost['F']) <= cost['P'] <= cost['I'] + 2 * census['gd'],
                 'primitive resource equations differ')
        categories = stage['initial_categories']
        _require(all(type(n) is int and n >= 0 for n in categories.values())
                 and sum(categories.values()) == cost['I'], 'initial categories omit graph cells')
        terminal = GraphSpec.from_dict(stage['final'])
        _require(len(terminal.kinds) == cost['F'] and digest(stage['final']) == stage['final_sha256'],
                 'complete final graph differs from the ledger')
        _validate_trace(stage['trace'], cost['W'])
    combined = {key: sum(stage['cost'][key] for stage in stages) for key in ('I', 'W', 'A', 'F')}
    combined['P'] = max((stage['cost']['P'] for stage in stages), default=0)
    _require(record['cost'] == combined, 'whole-case cost differs from its stage ledgers')
    if status == 'passed':
        result = record['result']
        _require(stages and all(stage['terminal'] is True for stage in stages)
                 and record['reason'] is None and isinstance(result['events'], list)
                 and type(result['probe_count']) is int and result['probe_count'] >= 0
                 and 'output' in result, 'passed case lacks terminal or semantic evidence')
        _require(combined['W'] <= budget['interactions'] and combined['P'] <= budget['live_cells'],
                 'passed case exceeds its frozen resource limits')
    else:
        _require(isinstance(record['reason'], str) and record['result'] is None,
                 'non-passing case lacks a failure reason')


def _case_path(directory, case):
    return directory / 'cases' / (case['id'] + '.json.gz')


def _replay_path(directory, case):
    return directory / 'replays' / (case['id'] + '.json')


def _execute_job(args):
    directory, case, budget, deadline = args
    if monotonic() >= deadline:
        return case['id']
    path = _case_path(directory, case)
    write(path, run_case(case, budget, deadline))
    return case['id']


def _replay_job(args):
    directory, case, budget, deadline, expected = args
    record = run_case(case, budget, deadline)
    actual = replay_digest(record)
    replay = {'status': 'matched' if actual == expected and record['status'] == 'passed' else 'mismatch',
              'expected_execution_sha256': expected, 'reconstructed_execution_sha256': actual}
    if replay['status'] != 'matched':
        replay['reason'] = record['reason'] or 'fresh graph, ordered trace, events, output, or resource ledger differs'
    if directory is not None:
        write(_replay_path(directory, case), replay)
        if replay['status'] != 'matched':
            write(directory / 'replay-failures' / (case['id'] + '.json.gz'), record)
    return case['id'], replay


def _phase(label, worker, jobs, workers, deadline, progress):
    if not jobs:
        return []
    completed = []
    with get_context('spawn').Pool(processes=min(workers, len(jobs))) as pool:
        pending = pool.imap_unordered(worker, jobs)
        while len(completed) < len(jobs):
            time_left = deadline - monotonic()
            if time_left <= 0:
                break
            try:
                result = pending.next(timeout=min(time_left, 5))
            except TimeoutError:
                continue
            completed.append(result)
            if len(completed) % 25 == 0 or len(completed) == len(jobs):
                progress(f'{label} {len(completed)}/{len(jobs)}')
        # Running cases get a short grace period to flush a partial archive after
        # their deadline. The phase never schedules work beyond the wall limit.
        if len(completed) < len(jobs) and worker is _execute_job:
            grace = monotonic() + 5
            while len(completed) < len(jobs) and monotonic() < grace:
                try:
                    completed.append(pending.next(timeout=max(0, grace - monotonic())))
                except TimeoutError:
                    break
    return completed


def _valid_checkpoint(directory, case, budget):
    path = _case_path(directory, case)
    if not path.exists():
        return False
    try:
        record = read(path)
        validate_record(record, case, budget)
        return record['status'] == 'passed'
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return False


def _summary(record, path, report_path, replay):
    result = record['result'] or {}
    row = {'case': record['case'], 'status': record['status'], 'reason': record['reason'],
           'cost': record['cost'], 'probe_count': result.get('probe_count'),
           'comparison_output': result.get('comparison_output', result.get('output')),
           'seconds': record['seconds'], 'path': path.relative_to(report_path.parent).as_posix(),
           'archive_sha256': hash_file(path), 'execution_sha256': replay_digest(record),
           'replay': replay.get('status', 'missing')}
    if 'reason' in replay:
        row['replay_reason'] = replay['reason']
    return row


def _failure_ledger(rows):
    return [{'id': row['case']['id'], 'status': row['status'], 'replay': row['replay'],
             'reason': row.get('replay_reason') or row['reason'] or 'independent replay missing'}
            for row in rows if row['status'] != 'passed' or row['replay'] != 'matched']


def _replay_checkpoint(directory, case, expected):
    path = _replay_path(directory, case)
    if not path.exists():
        return {}
    try:
        result = read(path)
        if (result['expected_execution_sha256'] == expected
                and (result['status'] == 'mismatch' or result['status'] == 'matched'
                     and result['reconstructed_execution_sha256'] == expected)):
            return result
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def _missing(case):
    return {'case': case, 'status': 'incomplete', 'reason': 'case archive missing at phase deadline',
            'replay': 'missing', 'path': None}


def _check_limits(budget, seconds):
    _require(set(budget) == set(BUDGET) and all(type(value) is int and 0 <= value <= BUDGET[key]
                                               for key, value in budget.items()), 'invalid case budgets')
    _require(type(seconds) is int and 1 <= seconds <= SECONDS, 'invalid phase wall-time limit')


def run_suite(suite, report_path, *, workers=WORKERS, seconds=SECONDS, budget=BUDGET, progress=print):
    _check_limits(budget, seconds)
    report_path = Path(report_path).resolve()
    identity = manifest(suite, budget=budget, seconds=seconds)
    directory = report_path.with_name(f'{report_path.name}.data') / digest(identity)
    inventory = cases(suite)
    deadline = monotonic() + seconds
    jobs = [(directory, case, budget, deadline) for case in inventory
            if not _valid_checkpoint(directory, case, budget)]
    _phase('Execution', _execute_job, jobs, workers, deadline, progress)
    to_replay, rows = [], []
    for case in inventory:
        path = _case_path(directory, case)
        if not path.exists():
            rows.append(_missing(case))
            continue
        record = read(path)
        validate_record(record, case, budget)
        expected = replay_digest(record)
        replay = _replay_checkpoint(directory, case, expected)
        if record['status'] == 'passed' and replay.get('status') != 'matched':
            to_replay.append((case, expected))
        rows.append(_summary(record, path, report_path, replay))
    deadline = monotonic() + seconds
    jobs = [(directory, case, budget, deadline, expected) for case, expected in to_replay]
    replays = dict(_phase('Independent replay', _replay_job, jobs, workers, deadline, progress))
    for row in rows:
        replay = replays.get(row['case']['id'])
        if replay:
            row['replay'] = replay['status']
            row.pop('replay_reason', None)
            if 'reason' in replay:
                row['replay_reason'] = replay['reason']
    _require(identity == manifest(suite, budget=budget, seconds=seconds),
             'source or input evidence changed during the campaign')
    failures = _failure_ledger(rows)
    published = analysis.build(rows)
    write(report_path.with_name(report_path.name + '.failures.json'), failures)
    write(report_path.with_name(report_path.name + '.analysis.json.gz'), published)
    report = {'format': FORMAT, 'identity': identity, 'status': 'incomplete' if failures else 'complete',
              'counts': dict(Counter(row['status'] for row in rows)), 'rows': rows,
              'failures_sha256': digest(failures), 'analysis_sha256': digest(published),
              'matched_replays': published['replayed_cases']}
    write(report_path, report)
    return report


def verify_report(report_path, *, rerun=False, workers=WORKERS, seconds=SECONDS, progress=print):
    report_path = Path(report_path).resolve()
    report = read(report_path)
    _require(report['format'] == FORMAT, 'unknown scale report format')
    identity = report['identity']
    budget = identity['budget']
    _check_limits(budget, identity['phase_seconds'])
    _check_limits(budget, seconds)
    suite = identity['suite']
    _require(identity == manifest(suite, budget=budget, seconds=identity['phase_seconds']),
             'source, schedule, old reports, or frozen case inventory has changed')
    directory = report_path.with_name(f'{report_path.name}.data') / digest(identity)
    inventory, rows = cases(suite), report['rows']
    _require(len(inventory) == len(rows), 'report omits frozen case rows')
    to_replay = []
    for case, row in zip(inventory, rows, strict=True):
        if row['path'] is None:
            _require(row == _missing(case), 'missing case row is malformed')
            continue
        path = _case_path(directory, case)
        _require(row['path'] == path.relative_to(report_path.parent).as_posix()
                 and hash_file(path) == row['archive_sha256'], 'case archive binding differs')
        record = read(path)
        validate_record(record, case, budget)
        replay = {'status': row['replay']}
        if 'replay_reason' in row:
            replay['reason'] = row['replay_reason']
        if row['replay'] != 'missing':
            marker = _replay_checkpoint(directory, case, row['execution_sha256'])
            _require(replay == {k: v for k, v in marker.items() if k in ('status', 'reason')},
                     'independent replay marker differs from the report')
        _require(row['replay'] in ('missing', 'matched', 'mismatch')
                 and (row['replay'] == 'missing' or record['status'] == 'passed')
                 and row == _summary(record, path, report_path, replay), 'index differs from case archive')
        if record['status'] == 'passed':
            to_replay.append((case, row['execution_sha256']))
    failures = _failure_ledger(rows)
    published = analysis.build(rows)
    for suffix, value, key in (('.failures.json', failures, 'failures_sha256'),
                               ('.analysis.json.gz', published, 'analysis_sha256')):
        _require(value == read(report_path.with_name(report_path.name + suffix))
                 and digest(value) == report[key], 'derived report artifact differs from archives')
    _require(report['status'] == ('incomplete' if failures else 'complete')
             and report['counts'] == dict(Counter(row['status'] for row in rows))
             and report['matched_replays'] == published['replayed_cases'], 'delivery gate differs from evidence')
    if rerun:
        deadline = monotonic() + seconds
        jobs = [(None, case, budget, deadline, expected) for case, expected in to_replay]
        checked = _phase('Independent replay', _replay_job, jobs, workers, deadline, progress)
        _require(len(checked) == len(jobs), 'independent reconstruction missed the phase deadline')
        for case_id, replay in checked:
            _require(replay['status'] == 'matched', f'{case_id}: {replay.get("reason")}')
    return report, published
