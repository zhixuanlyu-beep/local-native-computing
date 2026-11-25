"""Check M12 class reconstruction, small-domain search, and proof coverage."""

from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
import ic_m10_core as core
import ic_m11_freeze as m11
import ic_m12 as m12
import ic_m12_freeze as frozen
import ic_m12_runtime as runtime


def setUpModule():
    global BINDINGS, CLASSES, ORDER, BUDGET
    BINDINGS = frozen.require_frozen()
    candidates = BINDINGS["candidates"]
    CLASSES, _ = runtime.classify_candidates(candidates, "star4")
    ORDER = [candidate["id"] for candidate in candidates]
    BUDGET = BINDINGS["budget"]


class ClassConstruction(unittest.TestCase):
    def test_partition_and_canonical_representatives(self):
        self.assertEqual(len(CLASSES), 242)
        self.assertCountEqual([member for row in CLASSES for member in row["members"]], ORDER)
        candidates = {candidate["id"]: candidate for candidate in BINDINGS["candidates"]}
        m11_winners = set(BINDINGS["m11"]["optima"]["star4"]["winners"])
        seed_classes = 0
        for row in CLASSES:
            members = row["members"]
            self.assertEqual(members, sorted(members))
            self.assertEqual(row["representative"], min(members, key=lambda q: candidates[q]["canonical"]))
            if m11_winners.intersection(members):
                self.assertTrue(m11_winners.issuperset(members))
                seed_classes += 1
        self.assertEqual(seed_classes, 48)

    def test_equal_digests_cannot_merge_distinct_ir(self):
        prepare = core.prepare_candidate

        def colliding_digest(*args):
            return {**prepare(*args), "compiled_ir_sha256": "0" * 64}

        candidates = [row["candidate"] for row in CLASSES[:2]]
        with patch.object(core, "prepare_candidate", side_effect=colliding_digest):
            rows, _ = runtime.classify_candidates(candidates, "star4")
        self.assertEqual([row["members"] for row in rows], [[row["id"]] for row in candidates])


class ClassReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.classes = CLASSES[::24]
        cls.inputs = [[False] * 14, [True] * 14]
        cls.rows, cls.summary, _ = m12._build_classes(
            cls.classes, cls.inputs, BUDGET, 0, [], workers=1,
            candidate_order=ORDER, batch_size=1,
        )

    def verify(self, rows=None, summary=None):
        return m12._verify_classes(
            self.rows if rows is None else rows,
            self.summary if summary is None else summary,
            self.classes, self.inputs, BUDGET, 0, [], workers=1,
            candidate_order=ORDER, batch_size=1,
        )

    def test_matches_ungrouped_exhaustive_search(self):
        replay = runtime.Replay("star4", BUDGET)
        candidates = {candidate["id"]: candidate for candidate in BINDINGS["candidates"]}
        costs = {}
        for row in self.classes:
            reference_records = None
            for member in row["members"]:
                candidate = candidates[member]
                prepared = replay.prepare(candidate)
                records = [replay.full(replay.build(candidate, prepared, bits, index))
                           for index, bits in enumerate(self.inputs)]
                self.assertTrue(all(record["status"] == "passed" for record in records))
                if reference_records is None:
                    reference_records = records
                self.assertEqual(records, reference_records)
                costs[member] = max(record["steps"] for record in records)
        best = min(costs.values())
        self.assertEqual(self.summary, {
            "status": "exact", "best_known_worst_fifo_interactions": best,
            "winners": [candidate for candidate in ORDER if costs.get(candidate) == best],
            "unresolved_candidates": [],
        })
        self.assertEqual(self.verify()["class_scans"], len(self.classes))

    def test_candidate_coverage_and_order_tampering(self):
        for edit in ("omitted", "duplicate", "reordered", "moved", "digest", "representative"):
            with self.subTest(edit=edit):
                rows = deepcopy(self.rows)
                aliases = next(row for row in rows if len(row["members"]) > 1)
                if edit == "omitted":
                    aliases["members"].pop()
                elif edit == "duplicate":
                    aliases["members"].append(aliases["members"][0])
                elif edit == "reordered":
                    aliases["members"].reverse()
                elif edit == "moved":
                    target = next(row for row in rows if row is not aliases)
                    target["members"].append(aliases["members"].pop())
                elif edit == "digest":
                    aliases["ir_sha256"] = "0" * 64
                else:
                    aliases["representative"] = next(member for member in aliases["members"]
                                                     if member != aliases["representative"])
                with self.assertRaisesRegex(ValueError, "IR class membership, order, or representative differs"):
                    self.verify(rows)

    def test_class_coverage_and_order_tampering(self):
        for rows in (self.rows[1:], [*self.rows[:-1], self.rows[0]], self.rows[::-1]):
            with self.assertRaisesRegex(ValueError, "class coverage|class membership, order"):
                self.verify(rows)

    def test_batch_coverage_and_order_tampering(self):
        for edit in ("omitted", "duplicate", "reordered", "digest", "maximum", "argmax"):
            with self.subTest(edit=edit):
                rows = deepcopy(self.rows)
                batches = next(row["evidence"]["batches"] for row in rows if row["evidence"]["witness"] is None)
                if edit == "omitted":
                    batches.pop()
                elif edit == "duplicate":
                    batches[1] = deepcopy(batches[0])
                elif edit == "reordered":
                    batches.reverse()
                elif edit == "digest":
                    batches[0]["sha256"] = "0" * 64
                elif edit == "maximum":
                    batches[0]["maximum"] = self.summary["best_known_worst_fifo_interactions"] + 1
                else:
                    batches[0]["first_maximum"] = batches[0]["stop"]
                with self.assertRaisesRegex(ValueError, "batch|replay evidence differs"):
                    self.verify(rows)

    def test_strict_witness_and_graph_tampering(self):
        for field, value, error in (
            ("steps", self.summary["best_known_worst_fifo_interactions"], "strictly exceed"),
            ("initial_graph_sha256", "0" * 64, "replay evidence differs"),
        ):
            with self.subTest(field=field):
                rows = deepcopy(self.rows)
                witness = next(row["evidence"]["witness"] for row in rows if row["evidence"]["witness"]
                               and row["evidence"]["witness"]["kind"] == "above-upper")
                witness["record"][field] = value
                with self.assertRaisesRegex(ValueError, error):
                    self.verify(rows)

    def test_resource_cutoff_cannot_certify_an_exact_result(self):
        budget = {**BUDGET, "max_steps": 1}
        classes = self.classes[:1]
        rows, summary, _ = m12._build_classes(classes, self.inputs, budget, 0, [], workers=1)
        self.assertEqual(summary["status"], "best-known")
        self.assertEqual(summary["unresolved_candidates"], classes[0]["members"])
        self.assertIsNone(summary["best_known_worst_fifo_interactions"])
        self.assertEqual(rows[0]["evidence"]["witness"]["kind"], "budget")
        with self.assertRaisesRegex(ValueError, "summary differs"):
            m12._verify_classes(rows, {**summary, "status": "exact"}, classes, self.inputs, budget, 0, [], workers=1)

    def test_checkpoint_restores_the_same_evidence(self):
        with TemporaryDirectory() as directory:
            checkpoint = m12._Checkpoint(directory, spec_digest(BINDINGS), "python")
            settings = {"workers": 1, "batch_size": 1, "candidate_order": ORDER, "checkpoint": checkpoint}
            first = m12._build_classes(self.classes, self.inputs, BUDGET, 0, [], **settings)
            resumed = m12._build_classes(self.classes, self.inputs, BUDGET, 0, [], **settings)
        self.assertEqual(first[:2], resumed[:2])
        self.assertEqual(first[2]["resumed_class_scans"], 0)
        self.assertEqual(resumed[2]["resumed_class_scans"], resumed[2]["class_scans"])


class FreezeAndArchive(unittest.TestCase):
    def test_freeze_binds_m11_and_both_input_sets(self):
        domain = frozen.full_domain("star4")
        self.assertEqual(len(domain), 16_384)
        self.assertEqual(frozen.inputs_digest(domain), BINDINGS["domains"][0]["inputs_sha256"])
        m11_bindings = read_json(m11.FREEZE)
        self.assertEqual(BINDINGS["m11"]["freeze_sha256"], spec_digest(m11_bindings))
        pilot = {tuple(bits) for bits in frozen.pilot_inputs()}
        self.assertEqual(len(pilot), 4096)
        for collection in ("domains", "holdouts"):
            cycle4 = next(row for row in m11_bindings[collection] if row["id"] == "cycle4")
            self.assertTrue(pilot.isdisjoint(tuple(bits) for bits in cycle4["inputs"]))

    def test_source_and_m11_digest_tampering(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "M12_FREEZE.json"
            for section, field in (("sources", "ic_m12.py"), ("m11", "proof_sha256")):
                with self.subTest(field=field):
                    changed = deepcopy(BINDINGS)
                    changed[section][field] = "0" * 64
                    _atomic_json(path, changed)
                    with self.assertRaisesRegex(ValueError, "source|M11 proof"):
                        frozen.require_frozen(path)


if __name__ == "__main__":
    unittest.main()
