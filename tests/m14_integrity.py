"""Exercise cycle4 proof boundaries with the literal Python replay."""

from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from math import inf
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ic_m14 as m14
from ic_m14_freeze import FULL_INPUT_COUNT, full_domain, input_batch, require_frozen
import ic_m14_runtime as runtime


def setUpModule():
    global BINDINGS, CLASSES, SEEDS, LOWER, WINNERS, ORDER
    BINDINGS = require_frozen()
    CLASSES, SEEDS, LOWER, WINNERS, ORDER, _ = m14._catalog(BINDINGS)


class DomainAndCatalog(unittest.TestCase):
    def test_all_batch_indices_and_raw_ids(self):
        domain = full_domain()
        self.assertEqual(len(domain), FULL_INPUT_COUNT)
        for start in range(0, FULL_INPUT_COUNT, 256):
            self.assertEqual(input_batch(start, start + 256), domain[start:start + 256])
        self.assertEqual(sorted(identifier for row in CLASSES for identifier in row["members"]),
                         [f"Q{index:03}" for index in range(770)])
        self.assertEqual(len(SEEDS), 32)
        self.assertEqual(set(identifier for row in SEEDS for identifier in row["members"]), WINNERS)

    def test_template_build_matches_literal_verifier(self):
        inputs = input_batch(1024, 1028)
        job = runtime.Scan(SEEDS[0], BINDINGS["budget"], len(inputs), 2, LOWER, "python", None, inf,
                           inputs=inputs, constructor="template")
        evidence, metrics = runtime.scan(job)
        self.assertEqual(metrics["template_builds"], len(inputs))
        checked, _ = runtime.scan(replace(job, constructor="literal", expected=evidence))
        self.assertEqual(checked, evidence)


class Checkpoints(unittest.TestCase):
    def test_interruption_retains_only_durable_batches(self):
        with TemporaryDirectory() as directory:
            builder = Path(directory) / "build"
            verifier = Path(directory) / "verify"
            job = runtime.Scan(SEEDS[0], BINDINGS["budget"], 6, 2, LOWER, "python", builder, inf)
            replay_batch = runtime.replay_batch

            def interrupt(*args):
                if args[4] == 2:
                    raise RuntimeError("interrupted")
                return replay_batch(*args)

            with patch.object(runtime, "replay_batch", side_effect=interrupt):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    runtime.scan(job)
            evidence, work = runtime.scan(job)
            self.assertEqual((work["resumed_batches"], work["new_batches"]), (1, 2))
            self.assertEqual((work["resumed_inputs"], work["new_inputs"]), (2, 4))
            checked, work = runtime.scan(replace(job, checkpoint=verifier, expected=evidence))
            self.assertEqual(checked, evidence)
            self.assertEqual((work["resumed_batches"], work["new_batches"]), (0, 3))
            _, work = runtime.scan(replace(job, checkpoint=verifier, expected=evidence, deadline=0))
            self.assertEqual((work["resumed_batches"], work["new_batches"]), (3, 0))
            with closing(sqlite3.connect(next(builder.rglob("*.sqlite3")))) as connection, connection:
                connection.execute("UPDATE batches SET sha256 = 'changed' WHERE start = 0")
            with self.assertRaisesRegex(ValueError, "checkpoint batch digest differs"):
                runtime.scan(job)

    def test_segment_expiration_creates_no_finished_batch(self):
        with TemporaryDirectory() as directory:
            job = runtime.Scan(SEEDS[0], BINDINGS["budget"], 6, 2, LOWER, "python", Path(directory), 0)
            self.assertEqual(runtime.scan(job), (None, {}))
            self.assertEqual(list(Path(directory).rglob("*.sqlite3")), [])


class ProofTampering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.classes = sorted(CLASSES, key=lambda row: row["representative"])[:4] + SEEDS[:2]
        cls.classes = list({row["representative"]: row for row in cls.classes}.values())
        cls.inputs = input_batch(0, 3) + input_batch(FULL_INPUT_COUNT - 3, FULL_INPUT_COUNT)
        cls.order = sorted(identifier for row in cls.classes for identifier in row["members"])
        cls.rows, cls.summary = m14.search(cls.session(), cls.classes, [], 0, set(), cls.order, cls.inputs)

    @classmethod
    def session(cls, budget=None):
        return m14.Session(None, budget or BINDINGS["budget"], "python", None, inf,
                           inputs=cls.inputs, batch_size=2)

    def verify(self, rows, summary=None):
        summary = self.summary if summary is None else summary
        m14._check_classes(rows, summary, self.classes, self.inputs, 0, set(), self.order, 2)
        expected = {row["representative"]: row["evidence"] for row in rows}
        return self.session().scans(self.classes, summary["best_known_worst_fifo_interactions"], expected)

    def test_search_and_independent_replay(self):
        self.assertEqual(self.summary["status"], "exact")
        self.assertTrue(self.verify(self.rows))
        self.assertGreater(self.summary["best_known_worst_fifo_interactions"], 0)

    def test_achieving_m11_lower_bound_reuses_strict_exclusions(self):
        winner = SEEDS[0]
        excluded = next(row for row in CLASSES if WINNERS.isdisjoint(row["members"]))
        classes = [excluded, winner]
        order = sorted(excluded["members"] + winner["members"])
        rows, summary = m14.search(self.session(), classes, [winner], LOWER, WINNERS, order, self.inputs)
        self.assertEqual(rows[0]["evidence"], m14.M11_EXCLUSION)
        self.assertIsNone(rows[1]["evidence"]["witness"])
        self.assertEqual(summary["status"], "exact")
        self.assertEqual(summary["best_known_worst_fifo_interactions"], LOWER)
        self.assertEqual(summary["winners"], winner["members"])

    def test_batch_omission_reorder_and_digest(self):
        for edit in ("omitted", "reordered", "digest"):
            with self.subTest(edit=edit):
                rows = deepcopy(self.rows)
                batches = next(row["evidence"]["batches"] for row in rows if row["evidence"]["witness"] is None)
                if edit == "omitted":
                    batches.pop()
                elif edit == "reordered":
                    batches.reverse()
                else:
                    batches[0]["sha256"] = "0" * 64
                with self.assertRaisesRegex(ValueError, "batch|replay evidence differs"):
                    self.verify(rows)

    def test_equal_bound_cannot_exclude(self):
        rows = deepcopy(self.rows)
        witness = next(row["evidence"]["witness"] for row in rows
                       if m14._witness_kind(row["evidence"]) == "above-upper")
        witness["record"]["steps"] = self.summary["best_known_worst_fifo_interactions"]
        with self.assertRaisesRegex(ValueError, "strictly exceed"):
            self.verify(rows)

    def test_resource_cutoff_stays_unresolved(self):
        row = self.classes[0]
        session = self.session({**BINDINGS["budget"], "max_steps": 1})
        rows, summary = m14.search(session, [row], [], 0, set(), row["members"], self.inputs)
        self.assertEqual(summary["status"], "best-known")
        self.assertEqual(summary["unresolved_candidates"], row["members"])
        self.assertEqual(rows[0]["evidence"]["witness"]["kind"], "budget")


if __name__ == "__main__":
    unittest.main()
