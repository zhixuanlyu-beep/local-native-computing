"""Cross-check the query audit against the existing prefix observer."""

import unittest

from ic_observer_rounds import (
    _prefix_reply, block_search, minimum_cuts, partition_cut_dp,
    transcript_lower_bound, two_round_optimum, words,
)
from ic_scale.observation import answer, prefixes


class ObserverRoundIntegrity(unittest.TestCase):
    def test_reply_contract_matches_native_observer(self):
        for depth in range(1, 8):
            for hidden in words(depth):
                for probe in prefixes(depth):
                    self.assertEqual(_prefix_reply(hidden, probe), answer(hidden, probe))

    def test_branch_uses_previous_reply(self):
        issued = []

        def ask(batch):
            issued.append(batch)
            return tuple(answer("101", probe) for probe in batch)

        self.assertEqual(block_search((1, 2), ask), ("101", 4))
        self.assertEqual(issued, [("",), ("1", "10", "11")])

    def test_depth_seven_excludes_the_transcript_lower_bound(self):
        depth = 7
        optimistic = transcript_lower_bound(depth, 2)
        self.assertEqual(optimistic, 21)
        self.assertEqual(two_round_optimum(depth), 22)
        for first_size in range(optimistic + 1):
            capacity = optimistic - first_size + 1
            cuts = partition_cut_dp(depth, capacity)
            self.assertEqual(cuts, minimum_cuts(depth, capacity))
            self.assertGreater(cuts, first_size)


if __name__ == "__main__":
    unittest.main()
