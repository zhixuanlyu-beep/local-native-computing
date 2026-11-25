"""Check M13 ordered templates against literal graphs and M12 replay evidence."""

from copy import deepcopy
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ic_coherent_feedback import read_json
import ic_m10_core as core
import ic_m12_freeze as frozen
import ic_m12_runtime as m12
import ic_m13_runtime as m13


def setUpModule():
    global BINDINGS, CLASSES, TIED
    BINDINGS = frozen.require_frozen()
    CLASSES, _ = m12.classify_candidates(BINDINGS["candidates"], "cycle4")
    winners = set(BINDINGS["m11"]["optima"]["cycle4"]["winners"])
    TIED = [row for row in CLASSES if winners.intersection(row["members"])]


class OrderedConstruction(unittest.TestCase):
    def test_all_tied_classes_match_literal_boundary_cases(self):
        self.assertEqual(len(TIED), 32)
        vectors = [
            (False,) * 18,
            (True,) * 18,
            tuple(index % 2 == 0 for index in range(18)),
            tuple(index % 3 == 0 for index in range(18)),
            tuple(index in (0, 17) for index in range(18)),
        ]
        for row in TIED:
            with self.subTest(candidate=row["representative"]):
                template = m13.build_ordered_template(row["candidate"], row["prepared"], "cycle4")
                self.assertEqual(template.contract, m13.CONTRACT)
                self.assertEqual(template.candidate, row["representative"])
                self.assertEqual(template.input_width, 18)
                self.assertEqual(len(template.patches), 2 * template.input_width)
                self.assertEqual(len(template.metadata()["patches_by_input"]), 18)
                for bits in vectors:
                    actual = template.build(bits)
                    expected = core.build_network(row["candidate"]["transform"], bits, topology="cycle4",
                                                  compiled=row["prepared"]["compiled"])
                    self.assertEqual(actual, expected)
                    self.assertEqual(core.graph_digest(actual), core.graph_digest(expected))

    def test_representation_boundary_stays_literal(self):
        representations = {row["prepared"]["compiled"].transform.representation for row in TIED}
        self.assertEqual(representations, {"S"})
        row = next(row for row in CLASSES if row["prepared"]["compiled"].transform.representation == "P")
        with self.assertRaisesRegex(ValueError, "template layout differs"):
            m13.build_ordered_template(row["candidate"], row["prepared"], "cycle4")
        self.assertFalse(m13.template_supported(row["candidate"], row["prepared"], "cycle4"))

    def test_wrong_input_width_or_type_is_rejected(self):
        row = TIED[0]
        template = m13.build_ordered_template(row["candidate"], row["prepared"], "cycle4")
        for bits in ((False,) * 17, [False] * 18, (0,) * 18):
            with self.assertRaisesRegex(ValueError, "template input"):
                template.build(bits)

    def test_template_digest_detects_wire_changes(self):
        row = TIED[0]
        template = m13.build_ordered_template(row["candidate"], row["prepared"], "cycle4")
        changed = deepcopy(template)
        object.__setattr__(changed, "base_wires", (("x", "y"), *template.base_wires[1:]))
        digest = m13._template_digest(changed.topology, changed.candidate, changed.representation,
                                      changed.input_width, changed.kinds, changed.boundaries,
                                      changed.cycles, changed.base_wires, changed.patches)
        self.assertNotEqual(digest, template.template_sha256)


class TemplateReplayEquivalence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.row = TIED[0]
        cls.inputs = frozen.pilot_inputs()[:16]
        cls.literal = m12.Replay("cycle4", BINDINGS["budget"], engine="python")
        cls.literal_prepared = cls.literal.prepare(cls.row["candidate"])
        cls.template = m13.template_replay("cycle4", BINDINGS["budget"], engine="python")
        cls.template_prepared = cls.template.prepare(cls.row["candidate"])

    def records(self, replay, prepared):
        rows = []
        for index, bits in enumerate(self.inputs):
            case = replay.build(self.row["candidate"], prepared, bits, index)
            rows.append(replay.full(case))
        return rows

    def test_complete_records_match_m12_literal_replay(self):
        expected = self.records(self.literal, self.literal_prepared)
        actual = self.records(self.template, self.template_prepared)
        self.assertEqual(actual, expected)
        self.assertEqual(max(record["steps"] for record in actual), 266)

    def test_batch_evidence_matches_m12(self):
        expected = m12.replay_batch(self.literal, self.row["candidate"], self.literal_prepared,
                                    self.inputs, 0, 266)
        actual = m12.replay_batch(self.template, self.row["candidate"], self.template_prepared,
                                  self.inputs, 0, 266)
        self.assertEqual(actual, expected)

    def test_template_metrics_are_separate_from_construction(self):
        metrics = self.template.metrics
        self.assertEqual(metrics["template_setups"], 1)
        self.assertEqual(metrics["template_builds"], 32)
        self.assertGreaterEqual(metrics["template_setup_seconds"], 0)
        self.assertGreaterEqual(metrics["template_build_seconds"], 0)
        self.assertEqual(metrics["compile_calls"], 1)


class PilotArchiveEquivalence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = read_json(frozen.PILOT)
        cls.rows = {row["representative"]: row for row in cls.archive["classes"]}
        cls.inputs = frozen.pilot_inputs()

    def test_one_complete_class_matches_frozen_pilot_batches(self):
        row = next(row for row in TIED if row["representative"] == "Q178")
        replay = m13.template_replay("cycle4", BINDINGS["budget"], engine="python")
        prepared = replay.prepare(row["candidate"])
        batches = []
        for start in range(0, len(self.inputs), BINDINGS["batch_size"]):
            batch = m12.pilot_batch(replay, row["candidate"], prepared,
                                    self.inputs[start:start + BINDINGS["batch_size"]], start, 266)
            batches.append(batch)
        expected = self.rows["Q178"]
        self.assertEqual(batches, expected["batches"])
        self.assertIsNone(expected["first_failure"])
        self.assertEqual(max(batch["maximum"] for batch in batches), 266)


class BoundaryFifo(unittest.TestCase):
    def test_all_classes_boundary_terminal_records_match(self):
        from m13_boundary_fifo import _worker

        jobs = ((row, BINDINGS["budget"], "python") for row in CLASSES)
        with ProcessPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(_worker, jobs))
        self.assertEqual(len(rows), 242)
        self.assertEqual({row["representation"] for row in rows}, {"S", "P"})
        self.assertTrue(all(row["status"] == "passed" for row in rows))


if __name__ == "__main__":
    unittest.main()
