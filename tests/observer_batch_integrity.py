"""Check physical activation cuts, barriers, and evidence against literal rules."""

import unittest
from time import monotonic
from unittest.mock import patch

from ic_scale.audit import Audit
from ic_scale.storage import read
from lafont_ic_macro_builder import macro_connect
from observer_native.batch import run
from observer_native.batch_campaign import PROTOCOL, execute, inventory, verify_readiness
from observer_native.batch_observer import _launch, build_observer
from observer_native.campaign import validate_observation
from observer_native.stream_campaign import observer_cell_count, verify_transfers
from observer_native.stream_observer import build_observer as build_serial


class SnapshotAudit(Audit):
    def reduce(self, spec, *, on_pair, **kwargs):
        pairs = [pair for group in spec.groups for pair in group]
        self.first_active = {}

        def snapshot(step, pair, net):
            for serial, (left, right) in enumerate(pairs):
                if net.adj.get((left, 0)) == (right, 0):
                    self.first_active.setdefault(serial, step - 1)
            on_pair(step, pair, net)

        return super().reduce(spec, on_pair=snapshot, **kwargs)


class BatchObserverIntegrity(unittest.TestCase):
    def setUp(self):
        self.protocol = read(PROTOCOL)
        self.cases = list(inventory(self.protocol, 'pilot'))
        self.witnesses = [case for case in self.cases if case['schedule'] == 'witness']

    def test_literal_rules_agree_on_pilot_traces_and_all_cut_ledgers(self):
        for case in self.cases:
            with self.subTest(case=case['id']):
                job = case, self.protocol['budget'], self.protocol['case_seconds']
                direct = execute(job)
                literal = execute(job, literal=True)
                self.assertEqual(literal['status'], 'passed', literal['reason'])
                self.assertEqual(direct, literal)
                snapshots = SnapshotAudit(case, self.protocol['budget'], monotonic() + 45)
                result = run(case, snapshots, literal=True)
                self.assertEqual(result['details']['activation_cuts'],
                                 [snapshots.first_active[serial] for serial in range(result['probe_count'])])

    def test_serial_negative_control_cannot_release_a_multi_request_block(self):
        for case in self.witnesses:
            with patch('observer_native.batch.build_observer', side_effect=build_serial):
                audit = Audit(case, self.protocol['budget'], monotonic() + 45)
                with self.assertRaisesRegex(ValueError, 'simultaneously active'):
                    run(case, audit, literal=True)

    def test_physical_early_wire_fails_even_when_witness_defers_execution(self):
        case = next(c for c in self.witnesses if c['blocks'] == [1, 2])

        def bypass_one_request(net, ready, requests):
            early, *waiting = requests
            macro_connect(net, *early)
            _launch(net, ready, waiting)

        with patch('observer_native.batch_observer._launch', side_effect=bypass_one_request):
            audit = Audit(case, self.protocol['budget'], monotonic() + 45)
            result = run(case, audit, literal=True)
        boundaries = validate_observation(case, result, audit.stages[0])
        verify_transfers(result, boundaries)
        self.assertEqual(result['details']['activation_cuts'][1], 0)
        self.assertGreater(boundaries[1]['first_request'], boundaries[0]['last_reply'])
        with self.assertRaisesRegex(ValueError, 'enabled before the barrier'):
            verify_readiness(case, result, boundaries)

    def test_balanced_gate_and_request_frame_counts(self):
        for blocks in ([2], [1, 2], [2, 1], [2, 2, 2], [3, 4]):
            depth = sum(blocks)
            graph, _, _, _ = build_observer(depth, blocks)
            self.assertLessEqual(set(graph.nodes.values()), {'g', 'e'})
            self.assertEqual(len(graph.nodes), observer_cell_count(depth, blocks)
                             + 2 * sum(2**b - 2 for b in blocks[1:]))


if __name__ == '__main__':
    unittest.main()
