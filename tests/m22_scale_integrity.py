"""Small native regressions and evidence rejection for the scale campaign."""

import unittest
from copy import deepcopy
from hashlib import sha256

from ic_primitive_port_verifier import Net
from ic_scale import analysis
from ic_scale.audit import Audit, BudgetExceeded
from ic_scale.campaign import _replay_job, replay_digest, run_case, validate_record
from ic_scale.fixtures import BUDGET, cases, manifest, observation
from ic_scale.observation import analytical_check, run as run_observer


class ScaleIntegrity(unittest.TestCase):
    def test_frozen_inventory(self):
        for suite, count in [('smoke', 16), ('matrix', 1503), ('holdout', 231)]:
            with self.subTest(suite=suite):
                self.assertEqual(len(cases(suite)), count)
                self.assertEqual(manifest(suite)['case_count'], count)

    def test_segmented_accounting_and_limit(self):
        case = {'schedule': 'fifo', 'seed': None}
        net = Net()
        a, b = net.cell('e'), net.cell('e')
        net.link((a, 0), (b, 0))
        audit = Audit(case, {'interactions': 1, 'live_cells': 2}, float('inf'))
        audit.reduce(net, label='first')
        with self.assertRaisesRegex(BudgetExceeded, 'interaction limit'):
            audit.reduce(net, label='second')
        self.assertEqual(audit.totals(), {'I': 4, 'W': 1, 'A': 4, 'P': 2, 'F': 2})
        self.assertFalse(audit.stages[-1]['terminal'])
        with self.assertRaisesRegex(ValueError, 'every graph cell'):
            audit.reduce(net, label='omitted', initial_categories={'unselected': 1})

    def test_recomputed_trace_tamper(self):
        case = cases('smoke')[0]
        original = run_case(case, BUDGET)
        self.assertEqual(original['status'], 'passed', original['reason'])
        tampered = deepcopy(original)
        trace = tampered['stages'][0]['trace']
        full = bytes.fromhex(trace['pairs_hex'])
        self.assertGreater(len(full), 16)
        raw = full[8:16] + full[:8] + full[16:]
        trace['pairs_hex'] = raw.hex()
        trace['sha256'] = trace['batches'][0]['sha256'] = sha256(raw).hexdigest()
        validate_record(tampered, case, BUDGET)
        args = (None, case, BUDGET, float('inf'))
        self.assertEqual(_replay_job((*args, replay_digest(original)))[1]['status'], 'matched')
        self.assertEqual(_replay_job((*args, replay_digest(tampered)))[1]['status'], 'mismatch')

    def test_reversed_native_branch(self):
        case = observation(3, '101', 'adaptive', 'fifo', None)
        audit = Audit(case, BUDGET, float('inf'))
        self.assertEqual(run_observer(case, audit)['output']['candidates'], ['101'])
        audit = Audit(case, BUDGET, float('inf'))
        with self.assertRaisesRegex(ValueError, 'terminal differs'):
            run_observer(case, audit, reverse_branch=True)
        self.assertTrue(audit.stages[0]['terminal'])

    def test_transcript_and_budget_rejections(self):
        for depth in range(2, 7):
            self.assertEqual(analytical_check(depth), {'adaptive_probes': depth,
                                                       'complete_fixed_probes': 2**depth - 1})
        case = cases('smoke')[0]
        record = run_case(case, BUDGET)
        omitted = deepcopy(record)
        del omitted['stages'][0]['initial_categories']['hidden_component']
        with self.assertRaisesRegex(ValueError, 'categories omit'):
            validate_record(omitted, case, BUDGET)
        with self.assertRaisesRegex(ValueError, 'exceeds its frozen resource'):
            validate_record(record, case, {'interactions': record['cost']['W'] - 1,
                                          'live_cells': BUDGET['live_cells']})
        limited = run_case(case, {'interactions': 3, 'live_cells': BUDGET['live_cells']})
        self.assertEqual(limited['status'], 'incomplete')
        self.assertEqual(limited['stages'][0]['trace']['steps'], 3)
        limited = run_case(case, {'interactions': BUDGET['interactions'], 'live_cells': 1})
        self.assertEqual(limited['status'], 'incomplete')
        self.assertIn('initial graph exceeds', limited['reason'])

    def test_output_equivalence_and_budgets(self):
        def row(strategy, output, w, p):
            case = dict(cases('smoke')[0], strategy=strategy)
            return {'case': case, 'replay': 'matched', 'comparison_output': output,
                    'cost': {'W': w, 'P': p, 'A': 100}}

        published = analysis.build([row('fixed-all', '01', 100, 10), row('adaptive', '01', 80, 12),
                                    row('passive', 'DONE', 1, 1)])
        self.assertEqual(len(published['paired_differences']), 1)
        self.assertEqual(published['comparisons'][0]['pareto'], ['adaptive', 'fixed-all'])
        choice = analysis.select(published['comparisons'], {'depth': '2'}, 90, 12)
        self.assertEqual(choice[0]['pareto'], ['adaptive'])


if __name__ == '__main__':
    unittest.main()
