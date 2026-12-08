"""Regression controls for the independent quota witness checker."""

import unittest

from ic_observer_quotas import LiteralMinimax, block_plan, check_strategy


class QuotaWitnessTests(unittest.TestCase):
    def test_laminar_product_bound_can_overestimate_feasibility(self):
        caps = (2, 2, 2)
        self.assertGreater(3**3, 2**4)
        self.assertIsNone(block_plan(4, caps))
        self.assertIsNone(LiteralMinimax(4).strategy(caps))

    def test_checked_strategy_respects_tight_and_empty_rounds(self):
        caps = (2, 0, 2, 3)
        self.assertEqual(block_plan(4, caps), (1, 0, 1, 2))
        strategy = LiteralMinimax(4).strategy(caps)
        self.assertEqual(check_strategy(4, caps, strategy), {
            'worst_probes': 5, 'hidden_word_count': 16, 'cost_distribution': [[5, 16]],
        })

    def test_false_counterexamples_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'fails to distinguish'):
            check_strategy(2, (3,), {'word': '00'})
        with self.assertRaisesRegex(ValueError, 'exceeded round cap'):
            check_strategy(1, (0,), {'batch': [''], 'branches': {'0': {'word': '0'}, '1': {'word': '1'}}})
        with self.assertRaisesRegex(ValueError, 'branch keys'):
            check_strategy(1, (1,), {'batch': [''], 'branches': {'0': {'word': '0'}}})


if __name__ == '__main__':
    unittest.main()
