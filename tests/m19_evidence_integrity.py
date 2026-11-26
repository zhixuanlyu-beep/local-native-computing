"""Check M19 aggregation and M20 selection guards on synthetic evidence."""

import unittest

from ic_m19_evidence import _select_candidate
from ic_m19 import MATRIX


def _totals(costs):
    def delta(actual, baseline):
        return {"primitive_interactions": costs[actual] - costs[baseline],
                "total_symbolic_cells_allocated": 0, "peak_live_cells": 0}
    return {**costs, "B-A": delta("B", "A"), "D-B": delta("D", "B"),
            "D-C": delta("D", "C"), "C-A": delta("C", "A"),
            "M18-D": delta("M18", "D")}


class SelectionGuards(unittest.TestCase):
    def test_complete_matrix_requires_a_unique_positive_contrast(self):
        costs = {"A": 100, "B": 130, "C": 105, "D": 140, "M18": 160}
        selection = _select_candidate(_totals(costs), True)
        self.assertEqual(selection["optimization_priority"][0], "program-supply")
        self.assertFalse(selection["contrast_sign_reversal"])
        self.assertEqual(selection["m20_candidate"], "program-supply")

    def test_contrast_sign_flip_suppresses_the_m20_choice(self):
        costs = {"A": 100, "B": 140, "C": 105, "D": 104, "M18": 160}
        selection = _select_candidate(_totals(costs), True)
        self.assertIn(["B-A", "D-C"], selection["contrast_sign_reversal"])
        self.assertIsNone(selection["m20_candidate"])

    def test_tied_largest_contrasts_are_left_for_a_finer_comparison(self):
        costs = {"A": 100, "B": 130, "C": 100, "D": 130, "M18": 160}
        selection = _select_candidate(_totals(costs), True)
        self.assertEqual(selection["optimization_priority"],
                         ["program-supply", "stage-protocol"])
        self.assertIsNone(selection["m20_candidate"])


if __name__ == "__main__":
    unittest.main()
