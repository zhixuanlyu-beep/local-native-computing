"""Focused tests for M18's replay and recommendation rules."""

from copy import deepcopy
from hashlib import sha256
from time import monotonic
import unittest

from ic_m18 import DeadlineReached, METRICS, PAIR, ReplayTrace, summarize
from ic_m15 import cases


class ReplayEvidence(unittest.TestCase):
    def test_pair_reordering_breaks_the_archive_binding(self):
        pairs = [("c1", "c2"), ("c3", "c4")]
        digest = sha256(PAIR.pack(1, 2) + PAIR.pack(3, 4)).hexdigest()
        expected = [{"start": 0, "stop": 2, "sha256": digest}]
        trace = ReplayTrace(monotonic() + 5, expected)
        for pair in pairs:
            trace.record(pair)
        self.assertEqual(trace.finish(), {"steps": 2, "pair_stream_sha256": digest})
        trace = ReplayTrace(monotonic() + 5, expected)
        trace.record(pairs[1])
        with self.assertRaisesRegex(ValueError, "batch differs"):
            trace.record(pairs[0])

    def test_missing_pairs_and_expired_deadline_fail(self):
        trace = ReplayTrace(monotonic() + 5, [{"stop": 1}])
        with self.assertRaisesRegex(ValueError, "did not exhaust"):
            trace.finish()
        with self.assertRaises(DeadlineReached):
            ReplayTrace(monotonic() - 1).record(("c0", "c1"))


class Recommendation(unittest.TestCase):
    def test_ranking_requires_replay_and_resource_nonregression(self):
        baseline = dict(zip(METRICS, (100, 200, 40)))
        refs = {"M15_native": {case["name"]: baseline for case in cases()}}
        prices = {"a": (80, 180, 40), "b": (80, 190, 39), "c": (79, 180, 41)}
        rows = [{"variant": variant, "execution": {"status": "passed", "record": {
            "resources": dict(zip(METRICS, costs))}}, "replay": {"status": "passed"}}
                for variant, costs in prices.items() for _ in cases()]
        totals = summarize(rows, refs, tuple(prices))
        self.assertEqual(totals["recommendation"], "a")
        self.assertFalse(totals["variants"]["c"]["eligible"])
        missing = deepcopy(rows)
        missing[0]["replay"]["status"] = "deadline"
        self.assertEqual(summarize(missing, refs, tuple(prices))["recommendation"], "b")


if __name__ == "__main__":
    unittest.main()
