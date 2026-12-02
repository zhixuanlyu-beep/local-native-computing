"""Check native barrier evidence and replay a small case with the literal reducer."""

from copy import deepcopy
from itertools import product
import unittest
from unittest.mock import patch

from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_scale.audit import Audit, PAIR
from observer_native.campaign import execute_case, validate_observation
from observer_native.runtime import _continuation_menu, build_observer, run


BUDGET = {'interactions': 100_000, 'live_cells': 10_000}
SCHEDULES = (('fifo', None), ('lifo', None), ('seeded', 17))


def fixture(hidden='101', schedule='fifo', seed=None):
    return {'id': f'd3-{hidden}-{schedule}-blocks-1+2', 'depth': 3, 'hidden': hidden,
            'strategy': 'blocks-1+2', 'blocks': [1, 2], 'schedule': schedule, 'seed': seed}


class CapturingAudit(Audit):
    def reduce(self, graph, **kwargs):
        self.initial = GraphSpec.from_net(graph)
        return super().reduce(graph, **kwargs)


class ObserverNativeIntegrity(unittest.TestCase):
    def test_observer_independent_and_causal_across_schedules(self):
        signatures = set()
        for hidden, (policy, seed) in product(('000', '101', '111'), SCHEDULES):
            case = fixture(hidden, policy, seed)
            row = execute_case((case, BUDGET, 30))
            self.assertEqual(row['status'], 'passed', row['reason'])
            signatures.add(row['result']['details']['observer_sha256'])
            first, second = row['result']['batch_boundaries']
            self.assertLess(first['last_reply'], second['first_request'])
        self.assertEqual(len(signatures), 1)

    def test_literal_replay_agrees_on_complete_graph_and_work(self):
        case = fixture()
        audit = CapturingAudit(case, BUDGET, float('inf'))
        run(case, audit)
        stage = audit.stages[0]
        literal = audit.initial.instantiate(Net())
        count, peak = 0, len(literal.nodes)
        for left, right in PAIR.iter_unpack(bytes.fromhex(stage['trace']['pairs_hex'])):
            literal.reduce(f'c{left}', f'c{right}')
            count += 1
            peak = max(peak, len(literal.nodes))
        self.assertFalse(literal.active())
        self.assertEqual(GraphSpec.from_net(literal).to_dict(), stage['final'])
        self.assertEqual(count, stage['cost']['W'])
        self.assertEqual(peak, stage['cost']['P'])

    def test_barrier_and_wrong_probe_controls(self):
        case = fixture()
        audit = CapturingAudit(case, BUDGET, float('inf'))
        result = run(case, audit)
        stage = audit.stages[0]

        def modified(change):
            changed = deepcopy(result)
            stage_copy = deepcopy(stage)
            change(changed['events'])
            changed['events'].sort(key=lambda event: event['step'])
            stage_copy['events'] = changed['events']
            return changed, stage_copy

        def premature(events):
            first_reply = next(event for event in events if event['role'] == 'response')
            first_next_request = next(event for event in events
                                      if event['role'] == 'request' and event['serial'] == 1)
            first_next_request['step'] = first_reply['step']

        def wrong_probe(events):
            first_next_request = next(event for event in events
                                      if event['role'] == 'request' and event['serial'] == 1)
            first_next_request['q'] ^= 1

        with self.assertRaisesRegex(ValueError, 'previous replies completed'):
            validate_observation(case, *modified(premature))
        with self.assertRaisesRegex(ValueError, 'expected probe or reply'):
            validate_observation(case, *modified(wrong_probe))

    def test_cutoff_retains_accounted_prefix(self):
        row = execute_case((fixture(), {**BUDGET, 'interactions': 1}, 30))
        self.assertEqual(row['status'], 'incomplete', row['reason'])
        self.assertEqual(row['cost']['W'], 1)
        self.assertFalse(row['stages'][0]['terminal'])
        self.assertEqual(row['stages'][0]['trace']['steps'], 1)

    def test_swapped_native_continuation_is_rejected(self):
        def reversed_menu(net, proposal, current):
            return _continuation_menu(net, current, proposal)

        with patch('observer_native.runtime._continuation_menu', side_effect=reversed_menu):
            row = execute_case((fixture(), BUDGET, 30))
        self.assertEqual(row['status'], 'failed')
        self.assertIn('terminal transcript differs', row['reason'])
        self.assertTrue(row['stages'][0]['terminal'])

    def test_initial_cells_depend_on_final_block_size_at_fixed_query_count(self):
        for first, second in (((1, 2), (2, 1)), ((2, 3), (3, 2)),
                              ((1, 2, 3), (3, 2, 1)), ((3, 4), (4, 3))):
            with self.subTest(first=first, second=second):
                first_net, _, _ = build_observer(sum(first), first)
                second_net, _, _ = build_observer(sum(second), second)
                self.assertEqual(len(second_net.nodes) - len(first_net.nodes),
                                 2 * (2**second[-1] - 2**first[-1]))


if __name__ == '__main__':
    unittest.main()
