"""Publish comparisons over independently replayed, equivalent outputs."""

from collections import defaultdict
from itertools import combinations
from statistics import mean

from .storage import digest


SIZE = {'observation': 'depth', 'reuse': 'tasks', 'dataflow': 'length'}
CONTEXT = {'observation': ('hidden',), 'reuse': ('workload', 'disposition'),
           'dataflow': ('initial',)}
METRICS = ('W', 'P', 'A')


def coordinates(case):
    family = case['family']
    fields = ('family', SIZE[family], *CONTEXT[family], 'schedule', 'seed')
    return {field: case[field] for field in fields}


def _dominates(left, right):
    return (left['W'] <= right['W'] and left['P'] <= right['P']
            and (left['W'], left['P']) != (right['W'], right['P']))


def select(groups, filters, interactions, live_cells):
    selected = []
    for group in groups:
        scope = group['scope']
        if any(key not in scope or str(scope[key]) != value for key, value in filters.items()):
            continue
        feasible = [row for row in group['strategies']
                    if row['W'] <= interactions and row['P'] <= live_cells]
        selected.append({'scope': scope, 'output': group['output'], 'feasible': feasible,
                         'pareto': [row['strategy'] for row in feasible
                                    if not any(_dominates(other, row) for other in feasible)]})
    return selected


def build(rows):
    groups, curves, paired = {}, {}, []
    for row in rows:
        if row['replay'] != 'matched':
            continue
        case = row['case']
        scope = coordinates(case)
        output = row['comparison_output']
        key = (digest(scope), digest(output))
        group = groups.setdefault(key, {'scope': scope, 'output': output, 'strategies': []})
        group['strategies'].append({'strategy': case['strategy'], **row['cost']})
        curve_scope = {key: value for key, value in scope.items() if key != 'hidden'}
        curve_key = (digest(curve_scope), case['strategy'])
        curve = curves.setdefault(curve_key, {'scope': curve_scope, 'strategy': case['strategy'],
                                              'samples': []})
        curve['samples'].append(row['cost'])
    for group in groups.values():
        members = sorted(group['strategies'], key=lambda row: row['strategy'])
        group['strategies'] = members
        group['pareto'] = [row['strategy'] for row in members
                           if not any(_dominates(other, row) for other in members)]
        for left, right in combinations(members, 2):
            paired.append({'scope': group['scope'], 'output': group['output'],
                           'pair': [left['strategy'], right['strategy']],
                           'right_minus_left': {key: right[key] - left[key] for key in METRICS}})
    curve_rows = []
    for curve in curves.values():
        samples = curve['samples']
        curve_rows.append({'scope': curve['scope'], 'strategy': curve['strategy'], 'n': len(samples),
                           'cost': {metric: _distribution(row[metric] for row in samples)
                                    for metric in METRICS}})
    return {'comparisons': list(groups.values()), 'paired_differences': paired,
            'curves': curve_rows, 'crossovers': crossovers(paired),
            'replayed_cases': sum(row['replay'] == 'matched' for row in rows),
            'definitions': {'pareto': 'minimize measured interactions W and peak live cells P',
                            'paired_differences': 'right minus left, within identical scope and output',
                            'curve': 'mean and range across measured inputs within a scope',
                            'crossovers': 'adjacent sampled scales with strictly opposite mean paired differences'}}


def _distribution(values):
    values = list(values)
    return {'minimum': min(values), 'mean': mean(values), 'maximum': max(values)}


def _paired_series(paired):
    series, scopes = {}, {}
    for row in paired:
        family = row['scope']['family']
        size_key = SIZE[family]
        scope = {key: val for key, val in row['scope'].items() if key not in (size_key, 'hidden')}
        key = (digest(scope), tuple(row['pair']))
        scopes[key] = scope
        sizes = series.setdefault(key, defaultdict(list))
        sizes[row['scope'][size_key]].append(row['right_minus_left'])
    return series, scopes


def crossovers(paired, holdout_pairs=()):
    series, scopes = _paired_series(paired)
    holdout, _ = _paired_series(holdout_pairs)
    rows = []
    for key, sizes in series.items():
        scope = scopes[key]
        approved = {'observation': (2, 3, 4, 5), 'reuse': (1, 2, 4, 8, 16, 32),
                    'dataflow': (1, 2, 3, 4, 8)}[scope['family']]
        for lo, hi in zip(approved, approved[1:]):
            if lo not in sizes or hi not in sizes:
                continue
            for metric in METRICS:
                low = mean(sample[metric] for sample in sizes[lo])
                high = mean(sample[metric] for sample in sizes[hi])
                if low * high >= 0:
                    continue
                held = holdout.get(key, {})
                checks = []
                for size, samples in sorted(held.items()):
                    value = mean(sample[metric] for sample in samples)
                    checks.append({'size': size, 'mean_delta': value, 'n': len(samples),
                                   'direction': ('persists' if value * high > 0 else
                                                 'reversed' if value * high < 0 else 'tie')})
                rows.append({'scope': scope, 'pair': list(key[1]), 'metric': metric,
                             'interval': [lo, hi], 'mean_delta': [low, high],
                             'n': [len(sizes[lo]), len(sizes[hi])], 'holdout': checks})
    return rows
