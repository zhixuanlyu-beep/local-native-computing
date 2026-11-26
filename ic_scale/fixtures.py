"""Frozen benchmark inputs and source and prior-evidence bindings."""

from itertools import product
from pathlib import Path

from ic_m21_model import SMOKE_CASES
from ic_schedule_audit import Schedule

from .storage import digest, hash_file


ROOT = Path(__file__).resolve().parents[1]
SCHEDULES = (('fifo', None), ('lifo', None), ('seeded', 17))
BUDGET = {'interactions': 2_000_000, 'live_cells': 500_000}
WORKERS = 4
SECONDS = 8 * 60 * 60
HOLDOUT_INPUTS = ('000000', '111111', '010101', '101010',
                  '000001', '100000', '001111', '111100')
OBSERVERS = ('passive', 'fixed-d', 'fixed-all', 'adaptive')
WORKLOADS = ('copy_A', 'Gamma_erase', 'tree_8', 'tree_32', 'tree_128', 'tree_512')
REUSE = ('literal', 'native_fanout', 'retained_chain')
DISPOSITIONS = ('retain1', 'dispose_all')
DATAFLOW = ('host', 'direct-first', 'compiled-first')
PRIOR = (
    'structure_reuse.json.gz', 'm16_end_to_end.json.gz', 'm18_cost_experiments.json.gz',
    'm20_compiled_first.json.gz', 'm21_observer_rules.json.gz', 'm21_smoke.json.gz',
    'structure_library.json.gz', 'program_code_bridge.json.gz',
    'composition_certificates.json.gz', 'multitask_discovery.json.gz',
)


def observation(depth, hidden, strategy, schedule, seed, **legacy):
    return {'id': f'observation-d{depth}-{hidden}-{legacy.get("legacy_strategy", strategy)}-{schedule}',
            'family': 'observation', 'depth': depth, 'hidden': hidden,
            'strategy': strategy, 'schedule': schedule, 'seed': seed, **legacy}


def reuse(workload, tasks, strategy, disposition, schedule, seed, **legacy):
    return {'id': f'reuse-{workload}-n{tasks}-{disposition}-{strategy}-{schedule}',
            'family': 'reuse', 'workload': workload, 'tasks': tasks, 'strategy': strategy,
            'disposition': disposition, 'schedule': schedule, 'seed': seed, **legacy}


def dataflow(initial, length, strategy, schedule, seed, **legacy):
    return {'id': f'dataflow-{initial}-l{length}-{strategy}-{schedule}',
            'family': 'dataflow', 'initial': initial, 'length': length,
            'strategy': strategy, 'schedule': schedule, 'seed': seed, **legacy}


def cases(suite):
    if suite == 'smoke':
        return [observation(2, row['rule'][1:],
                            'adaptive' if row['strategy'] == 'adaptive' else 'fixed_q1q2',
                            'fifo', None, legacy_strategy=row['strategy']) for row in SMOKE_CASES] + [
            reuse('Gamma_erase', 4, strategy, 'retain1', 'fifo', None, legacy=True)
            for strategy in REUSE] + [
            dataflow(initial, 3, strategy, 'fifo', None, legacy=True)
            for initial, strategy in product((0, 2, 9), DATAFLOW)
        ]
    if suite == 'matrix':
        hidden_inputs = ((d, f'{n:0{d}b}') for d in (2, 3, 4, 5) for n in range(2**d))
        counts, lengths = (1, 2, 4, 8, 16, 32), (1, 2, 3, 4, 8)
        expected = (720, 648, 135)
    elif suite == 'holdout':
        hidden_inputs = ((6, bits) for bits in HOLDOUT_INPUTS)
        counts, lengths, expected = (64,), (16,), (96, 108, 27)
    else:
        raise ValueError(f'unknown suite {suite!r}')
    families = (
        [observation(depth, hidden, strategy, policy, seed)
         for (depth, hidden), strategy, (policy, seed) in product(hidden_inputs, OBSERVERS, SCHEDULES)],
        [reuse(workload, tasks, strategy, disposition, policy, seed)
         for workload, tasks, strategy, disposition, (policy, seed)
         in product(WORKLOADS, counts, REUSE, DISPOSITIONS, SCHEDULES)],
        [dataflow(initial, length, strategy, policy, seed)
         for initial, length, strategy, (policy, seed) in product((0, 2, 9), lengths, DATAFLOW, SCHEDULES)],
    )
    if tuple(map(len, families)) != expected:
        raise ValueError('suite size differs from the approved design')
    return [case for family in families for case in family]


def manifest(suite, *, budget=BUDGET, seconds=SECONDS):
    from .storage import read

    frozen = read(Path(__file__).with_name('frozen.json'))
    inventory = cases(suite)
    if len({case['id'] for case in inventory}) != len(inventory):
        raise ValueError('duplicate case ID in frozen suite')
    if digest(inventory) != frozen['suites'][suite]:
        raise ValueError('case declarations differ from the frozen suite')
    old = {name: hash_file(ROOT / 'results' / name) for name in PRIOR}
    if old != frozen['prior_reports_sha256']:
        raise ValueError('prior reports differ from their frozen digests')
    sources = sorted(path for pattern in ('ic_*.py', 'lafont_*.py', 'source_*.py', 'ic_scale/*.py',
                                          'ic_scale/frozen.json', 'lafont_15_rules_phi_psi_split.json')
                     for path in ROOT.glob(pattern))
    return {'suite': suite, 'cases_sha256': frozen['suites'][suite], 'case_count': len(inventory),
            'budget': budget, 'phase_seconds': seconds,
            'schedules': [Schedule(*values).to_dict() for values in SCHEDULES],
            'sources_sha256': {path.relative_to(ROOT).as_posix(): hash_file(path) for path in sources},
            'prior_reports_sha256': old}
