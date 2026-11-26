"""Measure complete native graphs and record their ordered reduction evidence."""

from contextlib import contextmanager
from hashlib import sha256
from struct import Struct
from time import monotonic, perf_counter

from ic_primitive_port_verifier import RULES
from ic_research_artifacts import GraphSpec
from ic_schedule_audit import Schedule, ScheduledNet

from .storage import digest


BATCH_STEPS = 4096
FULL_TRACE_STEPS = 8192
PAIR = Struct('<II')
TIMINGS = ('compile', 'construction', 'encode', 'readout', 'reduction')


class BudgetExceeded(Exception):
    """The case used its permitted interactions, live cells, or wall time."""


class Trace:
    def __init__(self):
        self.steps = 0
        self.full = bytearray()
        self.pending = bytearray()
        self.batches = []
        self.hash = sha256()

    def record(self, pair):
        self.pending.extend(PAIR.pack(int(pair[0][1:]), int(pair[1][1:])))
        self.steps += 1
        if self.steps % BATCH_STEPS == 0:
            self.flush()

    def flush(self):
        if not self.pending:
            return
        count = len(self.pending) // PAIR.size
        self.batches.append({'first': self.steps - count + 1, 'steps': count,
                             'sha256': sha256(self.pending).hexdigest()})
        self.hash.update(self.pending)
        if self.steps <= FULL_TRACE_STEPS:
            self.full.extend(self.pending)
        else:
            self.full.clear()
        self.pending.clear()

    def evidence(self):
        self.flush()
        return {'format': 'u32le-cell-pairs-v1', 'steps': self.steps,
                'sha256': self.hash.hexdigest(), 'batches': self.batches,
                'pairs_hex': self.full.hex() if self.steps <= FULL_TRACE_STEPS else None}


class Audit:
    def __init__(self, case, budget, deadline):
        self.schedule = Schedule(case['schedule'], case['seed'])
        self.budget = budget
        self.deadline = deadline
        self.stages = []
        self.work = 0
        self.seconds = dict.fromkeys(TIMINGS, 0.0)
        self._timers = []

    @contextmanager
    def timed(self, name):
        started = perf_counter()
        self._timers.append(0.0)
        try:
            yield
        finally:
            elapsed = perf_counter() - started
            self.seconds[name] += elapsed - self._timers.pop()
            if self._timers:
                self._timers[-1] += elapsed

    def check_deadline(self):
        if monotonic() >= self.deadline:
            raise BudgetExceeded('phase wall-time limit reached')

    def reduce(self, graph, *, label, on_pair=None, event_log=None, initial_categories=None):
        """Start a separate ledger for each sequentially constructed graph."""
        if any(stage['label'] == label for stage in self.stages):
            raise ValueError(f'duplicate reduction stage {label!r}')
        with self.timed('construction'):
            spec = graph if isinstance(graph, GraphSpec) else GraphSpec.from_net(graph)
            initial = len(spec.kinds)
            if initial_categories is None:
                initial_categories = {'network': initial}
            if (any(type(n) is not int or n < 0 for n in initial_categories.values())
                    or sum(initial_categories.values()) != initial):
                raise ValueError('initial categories must account for every graph cell')
            net = spec.instantiate(ScheduledNet(self.schedule))
            net.begin_audit()
        initial_digest = digest(spec.to_dict())
        trace = Trace()
        terminal = False
        try:
            if initial > self.budget['live_cells']:
                raise BudgetExceeded('initial graph exceeds live-cell limit')
            with self.timed('reduction'):
                while True:
                    if trace.steps % 1024 == 0:
                        self.check_deadline()
                    pair = net.next_active()
                    if pair is None:
                        terminal = True
                        break
                    if self.work >= self.budget['interactions']:
                        raise BudgetExceeded('primitive interaction limit reached')
                    kinds = (net.nodes[pair[0]], net.nodes[pair[1]])
                    rule = kinds if kinds in RULES else kinds[::-1]
                    if len(net.nodes) + len(RULES[rule][0]) - 2 > self.budget['live_cells']:
                        raise BudgetExceeded('next interaction exceeds live-cell limit')
                    if on_pair is not None:
                        on_pair(trace.steps + 1, pair, net)
                    net.reduce(*pair)
                    trace.record(pair)
                    self.work += 1
        finally:
            resources = net.statistics()
            totals = {
                'I': initial, 'W': resources['primitive_interactions'],
                'A': resources['total_symbolic_cells_allocated'],
                'P': resources['peak_live_cells'], 'F': resources['final_cells'],
            }
            if totals['A'] != totals['F'] + 2 * totals['W'] or totals['W'] != trace.steps:
                raise ValueError('allocation balance or ordered trace count differs from reducer')
            final = GraphSpec.from_net(net).to_dict()
            self.stages.append({'label': label, 'cost': totals, 'terminal': terminal,
                                'initial_categories': initial_categories,
                                'initial_sha256': initial_digest,
                                'final': final, 'final_sha256': digest(final),
                                'events': list(event_log) if event_log is not None else [],
                                'rule_census': resources['rule_census'],
                                'trace': trace.evidence()})
        return net

    def totals(self):
        costs = [stage['cost'] for stage in self.stages]
        combined = {key: sum(cost[key] for cost in costs) for key in ('I', 'W', 'A', 'F')}
        combined['P'] = max((cost['P'] for cost in costs), default=0)
        return combined
