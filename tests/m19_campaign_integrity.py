"""Check failure and replay behavior for the single-stage campaign."""

from time import monotonic
import unittest

from ic_m19 import CampaignTrace, MATRIX, SMOKES, _complete, _rows
from ic_m18 import DeadlineReached


class ReplayIntegrity(unittest.TestCase):
    def test_reordering_a_partial_batch_keeps_failure_evidence(self):
        pairs = [("c1", "c2"), ("c3", "c4")]
        deadline = monotonic() + 60
        measured = CampaignTrace(deadline, None)
        for pair in pairs:
            measured.record(pair)
        execution = measured.finish()

        replay = CampaignTrace(deadline, execution)
        for pair in reversed(pairs):
            replay.record(pair)
        with self.assertRaisesRegex(ValueError, "batch differs"):
            replay.finish()
        self.assertEqual(replay.snapshot()["steps"], 2)
        self.assertNotEqual(replay.snapshot()["batches"], execution["batches"])

    def test_deadline_preserves_the_completed_prefix(self):
        measured = CampaignTrace(monotonic() + 60, None)
        measured.record(("c1", "c2"))
        measured.deadline = monotonic() - 1
        with self.assertRaises(DeadlineReached):
            measured.finish()
        self.assertEqual(measured.snapshot()["steps"], 1)


class CampaignCoverage(unittest.TestCase):
    def test_matrix_requires_every_replay_after_successful_smoke(self):
        smoke = _rows(SMOKES, {}, {})
        rows = _rows(MATRIX, {}, {})
        self.assertEqual(len(smoke), 12)
        self.assertEqual(len(rows), 72)
        for row in smoke + rows:
            row["execution"] = {"status": "passed"}
        self.assertTrue(_complete("smoke", smoke, []))
        self.assertFalse(_complete("matrix", smoke, rows))
        for row in rows:
            row["replay"] = {"status": "passed"}
        self.assertTrue(_complete("matrix", smoke, rows))
        rows[-1]["replay"] = {"status": "deadline"}
        self.assertFalse(_complete("matrix", smoke, rows))


if __name__ == "__main__":
    unittest.main()
