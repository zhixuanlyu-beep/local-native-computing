"""Check M15 native result dataflow, durable evidence, and falsifiers."""

from copy import deepcopy
import gzip
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ic_coherent_feedback import read_json, spec_digest
import ic_m15
import ic_m15_evidence as evidence
from ic_result_controlled_library import load_control_library
from source_ic_coherent_compiler import CoherentICCompiler
from tests.m15_archive_guard import restored_accepted_trace


def case(name):
    return next(row for row in ic_m15.cases() if row["name"] == name)


class FrozenMatrix(unittest.TestCase):
    def test_complete_product_and_unique_identity(self):
        rows = ic_m15.cases()
        self.assertEqual(len(rows), 54)
        self.assertEqual(rows, list(ic_m15.MATRIX))
        self.assertEqual(len({row["name"] for row in rows}), 54)
        self.assertEqual(
            {(row["numbers"][0], row["length"], row["strategy"], row["seed"])
             for row in rows},
            {(number, length, policy, seed)
             for number in (0, 1, 2, 3, 4, 9)
             for length in (1, 2, 3)
             for policy, seed in (("fifo", None), ("lifo", None),
                                  ("seeded", 17))},
        )

    def test_only_one_external_number_is_accepted(self):
        for numbers in ((), (0, 0), (0, 0, 0), [True], [-1], [0.5]):
            with self.subTest(numbers=numbers), self.assertRaises(ValueError):
                ic_m15.schedule_for({"name": "bad", "numbers": list(numbers),
                                     "length": 1, "strategy": "fifo", "seed": None})

    def test_independent_integer_recurrence(self):
        compiler = CoherentICCompiler()
        self.assertEqual(ic_m15.expected_sequence(compiler, [9, 0, 0]),
                         [["SQ", 3], ["BR", 1, 2], None])
        self.assertEqual(ic_m15.expected_sequence(compiler, [2, 9, 9]),
                         [["BR", 1, 2], None, None])
        self.assertEqual(ic_m15.expected_sequence(compiler, [0, 1, 2]),
                         [["SQ", 0], ["SQ", 0], ["SQ", 0]])


class Construction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = load_control_library(evidence.LIBRARY)
        cls.compiler = CoherentICCompiler()

    def test_build_is_prewired_and_does_not_evaluate_references(self):
        for length in (1, 2, 3):
            with self.subTest(length=length), \
                 patch.object(ic_m15, "_integer_reference",
                              side_effect=AssertionError("reference")), \
                 patch.object(ic_m15_runtime := __import__("ic_m15_runtime"),
                              "reference_results",
                              side_effect=AssertionError("reference")), \
                 patch.object(ic_m15_runtime, "terminal_reference",
                              side_effect=AssertionError("reference")):
                built = ic_m15.build_case(
                    case(f"native-9-len{length}-fifo"), self.library,
                    compiler=self.compiler)
                built.net.check()
                self.assertEqual(built.case_name, f"native-9-len{length}-fifo")
                self.assertEqual(built.numbers, (9,))
                self.assertEqual(len(built.stages), length)
                self.assertEqual(len(built.stage_cells), length)
                self.assertTrue(all(row["number"] is None
                                    for row in built.stages[1:]))
                self.assertTrue(all(row["result"] is None
                                    and row["decoded"] is None
                                    for row in built.stages))
                self.assertEqual(sum(map(len, built.stage_cells)),
                                 built.initial_categories["stage_cells"])

    def test_invalid_case_metadata_is_rejected_before_construction(self):
        valid = case("native-0-len1-fifo")
        for edit in ({"length": 0}, {"length": 4}, {"strategy": "witness"},
                     {"strategy": "seeded", "seed": 18},
                     {"strategy": "fifo", "seed": 17}, {"name": ""}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                ic_m15.build_case({**valid, **edit}, self.library,
                                  compiler=self.compiler)


class NativeSemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = load_control_library(evidence.LIBRARY)
        cls.compiler = CoherentICCompiler()

    def run_case(self, name):
        row = case(name)
        built = ic_m15.build_case(row, self.library, compiler=self.compiler)
        expected = ic_m15.expected_sequence(
            self.compiler, [row["numbers"][0]] + [0] * (row["length"] - 1))
        return row, built, ic_m15.run_case(
            built, ic_m15.schedule_for(row), None, budget=ic_m15.BUDGET,
            expected_sequence=expected)

    def test_zero_handoff_is_native_and_exact(self):
        row, built, record = self.run_case("native-0-len2-fifo")
        self.assertEqual(record["status"], "passed")
        self.assertEqual(record["decoded_results"], [["SQ", 0], ["SQ", 0]])
        self.assertEqual(record["primitive_interactions"], 120_323)
        self.assertEqual(record["resources"]["final_cells"], 17_515)
        self.assertEqual(record["resources"]["cyclic_wires"], 0)
        self.assertEqual(record["handoffs"], [{
            "from": 0, "to": 1, "value": 0,
            "complete_step": 29_631, "activation_step": 31_265,
        }])
        self.assertEqual([event["symbol"] for event in record["native_events"]
                          if event["kind"] == "mirror-constructor"], ["Z"])
        self.assertTrue(all(row["status"] == "passed"
                            for row in record["stages"]))
        evidence.validate_case_record(row, evidence.serializable_record(record),
                                      self.compiler)

    def test_key_case_hands_three_then_retains_br_and_cleans_skip(self):
        row, built, record = self.run_case("native-9-len3-fifo")
        self.assertEqual(record["status"], "passed")
        self.assertEqual(record["decoded_results"],
                         [["SQ", 3], ["BR", 1, 2], None])
        self.assertEqual(record["observables"]["termination_stage"], 1)
        self.assertEqual([stage["status"] for stage in record["stages"]],
                         ["passed", "passed", "skipped"])
        self.assertEqual(record["stages"][2]["activation_step"], None)
        self.assertEqual(record["stages"][2]["completion_step"], None)
        self.assertIsNotNone(record["stages"][2]["advance_step"])
        self.assertEqual(record["handoffs"], [{
            "from": 0, "to": 1, "value": 3,
            "complete_step": record["handoffs"][0]["complete_step"],
            "activation_step": record["handoffs"][0]["activation_step"],
        }])
        self.assertLess(record["handoffs"][0]["complete_step"],
                        record["handoffs"][0]["activation_step"])
        self.assertTrue(record["handoffs"][0]["complete_step"]
                        < record["stages"][1]["completion_step"])
        self.assertEqual(record["stages"][2]["stage_boundaries"],
                         record["stage_boundaries"]["2"])
        evidence.validate_case_record(row, evidence.serializable_record(record),
                                      self.compiler)

    def test_wrong_expected_sequence_cannot_change_native_result(self):
        row = case("native-0-len1-fifo")
        built = ic_m15.build_case(row, self.library, compiler=self.compiler)
        with self.assertRaisesRegex(ValueError, "independent recurrence"):
            ic_m15.run_case(built, ic_m15.schedule_for(row), None,
                            expected_sequence=[["BR", 0, 1]])


class DurableEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = load_control_library(evidence.LIBRARY)
        cls.compiler = CoherentICCompiler()

    def test_case_checkpoint_roundtrip_and_tamper_rejection(self):
        row = case("native-0-len1-fifo")
        with TemporaryDirectory() as directory:
            first, reused = evidence.run_case_durable(
                row, library=self.library, compiler=self.compiler,
                directory=directory)
            self.assertFalse(reused)
            self.assertNotIn("final", first)
            second, reused = evidence.run_case_durable(
                row, library=self.library, compiler=self.compiler,
                directory=directory)
            self.assertTrue(reused)
            self.assertEqual(first, second)
            path = evidence._path(directory, row["name"])
            saved = read_json(path)
            saved["record"]["decoded_results"] = [["BR", 0, 1]]
            evidence._atomic(path, saved)
            with self.assertRaisesRegex(ValueError, "digest"):
                evidence.run_case_durable(
                    row, library=self.library, compiler=self.compiler,
                    directory=directory)

    def test_parallel_case_group_is_durable(self):
        matrix = [case(f"native-0-len{length}-{policy}")
                  for length in (1, 2, 3)
                  for policy in ("fifo", "lifo", "seeded")]
        with TemporaryDirectory() as directory:
            first = evidence.run_matrix(checkpoint=directory, resume=False,
                                        workers=4, matrix=matrix,
                                        include_negative_probes=False)
            second = evidence.run_matrix(checkpoint=directory, resume=True,
                                         workers=4, matrix=matrix,
                                         include_negative_probes=False)
        self.assertEqual(first["counts"], {
            "cases": 9, "resumed": 0, "new": 9, "passed": 9})
        self.assertEqual(second["counts"], {
            "cases": 9, "resumed": 9, "new": 0, "passed": 9})
        self.assertEqual([evidence.comparable_record(row["record"])
                          for row in first["cases"]],
                         [evidence.comparable_record(row["record"])
                          for row in second["cases"]])
        self.assertTrue(all("final" not in row["record"]
                            for row in first["cases"]))

    def test_corrupt_trace_under_matching_identity_is_rejected(self):
        row = case("native-0-len1-fifo")
        metadata = evidence._trace_metadata()
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            trace = directory / "chunk.gz"
            first, reused = evidence.run_case_durable(
                row, library=self.library, compiler=self.compiler,
                directory=directory / "checkpoint", trace=trace)
            self.assertFalse(reused)
            self.assertEqual(first["trace_summary"],
                             evidence._scan_trace(
                                 trace, metadata,
                                 first["primitive_interactions"]))
            original = trace.read_bytes()
            corrupt = original[:-64]
            trace.write_bytes(corrupt)
            checkpoint_path = evidence._path(directory / "checkpoint", row["name"])
            checkpoint = read_json(checkpoint_path)
            with self.assertRaisesRegex(ValueError, "trace"):
                evidence.run_case_durable(
                    row, library=self.library, compiler=self.compiler,
                    directory=directory / "checkpoint", trace=trace)
            self.assertEqual(trace.read_bytes(), corrupt)
            self.assertEqual(read_json(checkpoint_path), checkpoint)

    def test_stale_identity_allows_a_new_trace_publication(self):
        row = case("native-0-len1-fifo")
        metadata = evidence._trace_metadata()
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            trace = directory / "chunk.gz"
            first, reused = evidence.run_case_durable(
                row, library=self.library, compiler=self.compiler,
                directory=directory / "checkpoint", trace=trace)
            self.assertFalse(reused)
            original = trace.read_bytes()
            checkpoint_path = evidence._path(directory / "checkpoint", row["name"])
            stale = read_json(checkpoint_path)
            stale["identity"]["source_sha256"] = "0" * 64
            evidence._atomic(checkpoint_path, stale)
            trace.write_bytes(original[:-64])
            second, reused = evidence.run_case_durable(
                row, library=self.library, compiler=self.compiler,
                directory=directory / "checkpoint", trace=trace)
            self.assertFalse(reused)
            self.assertEqual(evidence._scan_trace(
                trace, metadata, second["primitive_interactions"]),
                second["trace_summary"])
            refreshed = read_json(checkpoint_path)
            self.assertEqual(refreshed["identity"], evidence.identity(self.library))
            self.assertEqual(refreshed["trace_summary"], second["trace_summary"])
            self.assertEqual(first["trace_summary"], second["trace_summary"])

    def test_failed_trace_publication_preserves_previous_chunk(self):
        row = case("native-0-len1-fifo")
        with TemporaryDirectory() as directory:
            directory = Path(directory)
            trace = directory / "chunk.gz"
            first, _ = evidence.run_case_durable(
                row, library=self.library, compiler=self.compiler,
                directory=directory / "checkpoint", trace=trace)
            original = trace.read_bytes()
            real_replace = evidence.os.replace

            def fail_trace_replace(source, destination):
                if Path(destination) == trace:
                    raise OSError("injected trace publication failure")
                return real_replace(source, destination)

            with patch.object(evidence.os, "replace", side_effect=fail_trace_replace), \
                 self.assertRaises(OSError):
                evidence.run_case_durable(
                    row, library=self.library, compiler=self.compiler,
                    directory=directory / "checkpoint", trace=trace,
                    resume=False)
            self.assertEqual(trace.read_bytes(), original)
            self.assertEqual(evidence._scan_trace(
                trace, evidence._trace_metadata(),
                first["primitive_interactions"]), first["trace_summary"])


class Falsifiers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.library = load_control_library(evidence.LIBRARY)
        cls.compiler = CoherentICCompiler()

    def test_all_mutations_are_rejected_with_certificates(self):
        probes = evidence.negative_probes(library=self.library,
                                          compiler=self.compiler)
        self.assertEqual(set(probes), {
            "premature_handoff", "wrong_mirrored_constructor",
            "cleanup_residue", "final_cycle_mutation"})
        for label, probe in probes.items():
            with self.subTest(label=label):
                self.assertEqual(probe["status"], "rejected")
                self.assertTrue(probe["reason"])
                self.assertEqual(probe["certificate"]["case"],
                                 "native-9-len3-fifo")
        self.assertIn("order", probes["premature_handoff"]["reason"])
        self.assertIn("wrong unary numeral",
                      probes["wrong_mirrored_constructor"]["reason"])
        self.assertIn("handoff", probes["cleanup_residue"]["reason"])
        self.assertIn("cycle", probes["final_cycle_mutation"]["reason"])

    def test_saved_report_tampering_is_rejected(self):
        if not evidence.REPORT.exists():
            self.skipTest("full M15 archive has not been generated yet")
        report = read_json(evidence.REPORT)
        with restored_accepted_trace():
            self.assertEqual(evidence.verify_report(report), 54)
            changed = deepcopy(report)
            changed["cases"][0]["record"]["decoded_results"] = [["BR", 0, 1]]
            with self.assertRaises(ValueError):
                evidence.verify_report(changed)

    def test_batch_digest_and_resource_mutations_are_rejected(self):
        if not evidence.REPORT.exists():
            self.skipTest("full M15 archive has not been generated yet")
        report = read_json(evidence.REPORT)
        with restored_accepted_trace():
            mutations = (
                ("trace batch", lambda row: row["trace"]["batches"][0].__setitem__(
                    "sha256", "0" * 64)),
                ("peak", lambda row: row["resources"].__setitem__("peak_live_cells", 0)),
                ("stage cells", lambda row: row["stages"][0].__setitem__(
                    "stage_cells_count", row["stages"][0]["stage_cells_count"] + 1)),
            )
            for label, edit in mutations:
                with self.subTest(label=label):
                    changed = deepcopy(report)
                    edit(changed["cases"][0]["record"])
                    with self.assertRaises(ValueError):
                        evidence.verify_report(changed)
            changed = deepcopy(report)
            changed["negative_probes"]["premature_handoff"]["certificate"] = {
                "case": "forged"}
            with self.assertRaises(ValueError):
                evidence.verify_report(changed)


if __name__ == "__main__":
    unittest.main()
