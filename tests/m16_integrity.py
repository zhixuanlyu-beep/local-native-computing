"""Exercise the M16 host baseline, replay evidence, and durable checkpoints."""

from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ic_m16 as m16
from ic_schedule_audit import Schedule


def case(name):
    return next(row for row in m16.matrix() if row["name"] == name)


class FrozenMatrix(unittest.TestCase):
    def test_complete_product_and_schedule_coverage(self):
        rows = m16.matrix()
        self.assertEqual(len(rows), 54)
        self.assertEqual(
            {(m16._case_number(row), m16._case_length(row), *m16._case_policy(row))
             for row in rows},
            {(number, length, policy, seed)
             for number in (0, 1, 2, 3, 4, 9)
             for length in (1, 2, 3)
             for policy, seed in m16.POLICIES},
        )
        self.assertEqual(len({row["name"] for row in rows}), 54)

    def test_schedule_is_taken_from_each_case(self):
        for policy, seed in m16.POLICIES:
            row = case(f"native-0-len1-{policy}")
            self.assertEqual(m16._schedule(row), Schedule(policy, seed))

    def test_source_bindings_include_matrix_and_construction_dependencies(self):
        host_paths = {row["path"] for row in m16.host_source_binding()["files"]}
        native_paths = {row["path"] for row in m16._native_source_binding()["files"]}
        self.assertIn("ic_m15.py", host_paths)
        self.assertIn("ic_m15.py", native_paths)
        self.assertIn("ic_program_suspension.py", native_paths)
        self.assertIn("ic_result_controlled_library.py", native_paths)


class HostSemantics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = m16.CoherentICCompiler()

    def run_case(self, name):
        return m16.run_host_case(case(name), compiler=self.compiler)

    def test_zero_is_not_remapped(self):
        row = self.run_case("native-0-len3-fifo")
        self.assertEqual(row["decoded_results"], [["SQ", 0]] * 3)
        self.assertEqual([stage["executed_number"] for stage in row["stages"]],
                         [0, 0, 0])
        self.assertEqual(row["status"], "passed")

    def test_early_br_retains_complete_expectation_and_skips(self):
        row = self.run_case("native-2-len3-fifo")
        self.assertEqual(row["expected_results"], [["BR", 1, 2], None, None])
        self.assertEqual(row["decoded_results"], [["BR", 1, 2]])
        self.assertEqual([stage["status"] for stage in row["stages"]],
                         ["passed", "skipped", "skipped"])
        self.assertEqual(row["termination_stage"], 0)
        self.assertTrue(row["trailing_clean"])

    def test_handoff_uses_actual_result_and_preserves_br(self):
        row = self.run_case("native-9-len3-fifo")
        self.assertEqual(row["expected_results"],
                         [["SQ", 3], ["BR", 1, 2], None])
        self.assertEqual(row["decoded_results"],
                         [["SQ", 3], ["BR", 1, 2]])
        self.assertEqual([stage.get("executed_number") for stage in row["stages"]],
                         [9, 3, None])
        self.assertEqual([stage["status"] for stage in row["stages"]],
                         ["passed", "passed", "skipped"])
        self.assertEqual(row["stages"][0]["decoded_result"], ["SQ", 3])
        self.assertEqual(row["stages"][1]["decoded_result"], ["BR", 1, 2])

    def test_expected_prefix_is_not_truncated_to_actual(self):
        row = self.run_case("native-0-len3-fifo")
        expected = deepcopy(row["expected_results"])
        expected[1] = ["BR", 0, 1]
        row["expected_results"] = expected
        self.assertNotEqual(row["expected_results"],
                            m16.expected_observables(case("native-0-len3-fifo")))

    def test_initial_and_allocation_accounting_are_measured(self):
        row = self.run_case("native-0-len1-fifo")
        stage = row["stages"][0]
        self.assertEqual(stage["initial_cells"], 7_517)
        self.assertEqual(stage["primitive_interactions"], 21_912)
        self.assertGreater(stage["total_symbolic_cells_allocated"],
                           stage["initial_cells"] + stage["peak_live_cells"])
        self.assertEqual(stage["total_symbolic_cells_allocated"],
                         stage["initial_cells"]
                         + stage["runtime_cells_allocated"])
        self.assertEqual(row["total_symbolic_cells_allocated"],
                         stage["total_symbolic_cells_allocated"])

    def test_lifo_uses_the_matched_schedule(self):
        fifo = self.run_case("native-0-len1-fifo")
        lifo = self.run_case("native-0-len1-lifo")
        self.assertEqual(fifo["decoded_results"], lifo["decoded_results"])
        self.assertEqual(lifo["schedule"]["policy"], "lifo")
        self.assertNotEqual(fifo["stages"][0]["interaction_digest"]["sha256"],
                            lifo["stages"][0]["interaction_digest"]["sha256"])

    def test_terminal_graph_is_verified_against_decoded_result(self):
        row = self.run_case("native-1-len1-fifo")
        stage = row["stages"][0]
        self.assertEqual(stage["decoded_result"], ["SQ", 1])
        self.assertEqual(len(stage["terminal_graph_sha256"]), 64)


class InteractionDigest(unittest.TestCase):
    def test_batched_digest_is_deterministic_and_covered(self):
        first = m16.BatchedInteractionDigest(batch_steps=2)
        second = m16.BatchedInteractionDigest(batch_steps=2)
        for pair in (("c0", "c1"), ("c2", "c3"), ("c4", "c5")):
            first.record(pair)
            second.record(pair)
        self.assertEqual(first.finish(), second.finish())
        evidence = first.finish()
        self.assertEqual(evidence["steps"], 3)
        self.assertEqual([batch["steps"] for batch in evidence["batches"]],
                         [2, 1])
        self.assertEqual(evidence["batches"][0]["start"], 0)
        self.assertEqual(evidence["batches"][1]["stop"], 3)
        self.assertEqual(evidence["batch_steps"], 2)
        self.assertEqual(evidence["steps"], 3)

    def test_tampering_is_rejected(self):
        digest = m16.BatchedInteractionDigest(batch_steps=2)
        for pair in (("c0", "c1"), ("c2", "c3"), ("c4", "c5")):
            digest.record(pair)
        evidence = digest.finish()
        for edit in ("omitted", "reordered", "digest", "steps"):
            with self.subTest(edit=edit):
                changed = deepcopy(evidence)
                if edit == "omitted":
                    changed["batches"].pop()
                elif edit == "reordered":
                    changed["batches"].reverse()
                elif edit == "digest":
                    changed["batches"][0]["sha256"] = "0" * 64
                else:
                    changed["steps"] += 1
                with self.assertRaisesRegex(ValueError, "batch|cover|count|interior"):
                    m16.validate_interaction_digest(changed)


class DurableCheckpoints(unittest.TestCase):
    def test_case_checkpoint_roundtrip_and_tampering(self):
        with TemporaryDirectory() as directory:
            case = m16.matrix()[0]
            source = m16.host_source_binding()
            identity = m16._checkpoint_identity(m16.matrix(), source)
            result = m16.run_host_case(case)
            path = m16._checkpoint_path(Path(directory), identity, case["name"])
            m16._save_checkpoint(path, identity, case, result)
            self.assertEqual(
                m16._load_checkpoint(path, identity, case)["case"], case["name"])
            saved = m16.read_json(path)
            saved["result"]["expected_results"] = [["BR", 0, 1]]
            m16.write_json(path, saved)
            with self.assertRaisesRegex(ValueError, "result digest"):
                m16._load_checkpoint(path, identity, case)

    def test_saved_case_source_edit_is_revalidated(self):
        row = m16.run_host_case(m16.matrix()[0])
        row.pop("observed_results")
        case = m16.matrix()[0]
        expected = m16.expected_observables(case)
        row["observed_results"] = [
            *row["decoded_results"],
            *([None] * (len(expected) - len(row["decoded_results"]))),
        ]
        self.assertTrue(m16._validate_saved_case(row, case))


class HostReportVerification(unittest.TestCase):
    def test_report_bindings_and_acceptance(self):
        saved = m16.read_json(m16.HOST_REPORT)
        self.assertTrue(m16._verify_host_saved(saved))
        changed = deepcopy(saved)
        changed["host"][0]["expected_results"] = [["BR", 0, 1]]
        with self.assertRaisesRegex(ValueError, "expected sequence"):
            m16._verify_host_saved(changed)

    def test_host_only_verifier_rejects_stale_source(self):
        saved = m16.read_json(m16.HOST_REPORT)
        changed = deepcopy(saved)
        changed["bindings"]["host_source"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "source binding is stale"):
            m16._verify_host_saved(changed)


class NativeEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = m16.read_json(m16.REPORT)
        cls.by_name = {row["case"]: row for row in cls.report["native"]}

    def test_all_native_schedules_and_terminal_graphs_match(self):
        self.assertEqual(len(self.by_name), 54)
        for policy in ("fifo", "lifo", "seeded"):
            rows = [row for row in self.by_name.values()
                    if row["schedule"]["policy"] == policy]
            self.assertEqual(len(rows), 18)
            self.assertTrue(all(row["same_complete_terminal"] for row in rows))
            self.assertTrue(all(len(row["terminal_reference_sha256"]) == 64
                                for row in rows))

    def test_native_source_binding_is_current(self):
        self.assertEqual(self.report["bindings"]["native_source"],
                         m16._native_source_binding())

    def test_host_source_binding_is_current(self):
        self.assertEqual(self.report["bindings"]["host_source"],
                         m16.host_source_binding())

    def test_stale_native_checkpoint_is_rerun(self):
        case = m16.matrix()[0]
        old_source = deepcopy(m16._native_source_binding())
        old_source["sha256"] = "0" * 64
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory)
            path = checkpoint / f"{case['name']}.json"
            row = {"status": "passed"}
            identity = {
                "version": "M16-NATIVE-CHECKPOINT-1",
                "matrix_sha256": m16.spec_digest(m16.matrix()),
                "native_source_sha256": old_source["sha256"],
                "budget": m16.BUDGET,
            }
            m16.write_json(path, {
                "format": "M16-NATIVE-CHECKPOINT-1",
                "identity": identity,
                "case_sha256": m16.spec_digest(case),
                "result_sha256": m16.spec_digest(row),
                "result": row,
            })
            with (patch.object(m16, "matrix", return_value=[case]),
                  patch.object(m16, "run_native_case", return_value=row) as run):
                result = m16.run_native_matrix(
                    workers=1, checkpoint=checkpoint, resume=True)
            run.assert_called_once_with(
                case, library=m16._load_library(),
                compiler=unittest.mock.ANY)
            self.assertEqual(result["counts"]["new"], 1)
            self.assertEqual(result["counts"]["resumed"], 0)

    def test_stale_host_checkpoint_is_rerun(self):
        case = m16.matrix()[0]
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory)
            path = checkpoint / f"{case['name']}.json"
            identity = {
                "version": m16.CHECKPOINT_VERSION,
                "matrix_sha256": m16.spec_digest(m16.matrix()),
                "host_source_sha256": "0" * 64,
                "budget": m16.BUDGET,
            }
            row = {"status": "passed"}
            m16.write_json(path, {
                "format": m16.CHECKPOINT_VERSION,
                "identity": identity,
                "case_sha256": m16.spec_digest(case),
                "result_sha256": m16.spec_digest(row),
                "result": row,
            })
            with (patch.object(m16, "matrix", return_value=[case]),
                  patch.object(m16, "run_host_case", return_value=row) as run):
                result = m16.run_host_matrix(
                    workers=1, checkpoint=checkpoint, resume=True)
            run.assert_called_once_with(case, compiler=unittest.mock.ANY)
            self.assertEqual(result["counts"]["new"], 1)
            self.assertEqual(result["counts"]["resumed"], 0)

    def test_native_zero_handoff_and_early_br(self):
        zero = self.by_name["native-0-len3-fifo"]
        self.assertEqual(zero["observed_results"], [["SQ", 0]] * 3)
        self.assertEqual(len(zero["handoffs"]), 2)
        early = self.by_name["native-2-len3-fifo"]
        self.assertEqual(early["observed_results"], [["BR", 1, 2], None, None])
        self.assertEqual(early["termination_stage"], 0)
        self.assertEqual([row["status"] for row in early["stages"]],
                         ["passed", "skipped", "skipped"])

    def test_native_trace_and_allocation_accounting(self):
        for row in self.by_name.values():
            m16.validate_native_trace(row["trace"], row["primitive_interactions"])
            self.assertGreater(row["total_symbolic_cells_allocated"],
                               row["initial_cells"])
            self.assertLessEqual(row["peak_live_cells"], 250_000)

    def test_trace_archive_is_bound_to_report(self):
        archive = m16.read_json(m16.TRACE_ARCHIVE)
        self.assertTrue(m16.validate_trace_archive(archive, self.report))
        changed = deepcopy(archive)
        changed["cases"][0]["native"]["trace"]["interactions"] += 1
        with self.assertRaisesRegex(ValueError, "trace archive binding differs"):
            m16.validate_trace_archive(changed, self.report)
        changed = deepcopy(archive)
        changed["cases"][0]["matrix_case_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "report trace archive binding"):
            m16.validate_trace_archive(changed, self.report)

    def test_saved_native_events_handoffs_and_graph_are_revalidated(self):
        row = deepcopy(self.by_name["native-9-len3-fifo"])
        row["decoded_results"] = row["decoded_results"][:row["completion_stages"]]
        case = m16.matrix()[next(index for index, value in enumerate(m16.matrix())
                                 if value["name"] == row["case"])]
        compiler = m16.CoherentICCompiler()
        self.assertTrue(m16._validate_saved_native(row, case, compiler))
        for field, message in (
                ("handoffs", "handoffs differ"),
                ("native_events", "events are out of order"),
                ("final_graph", "graph is not the terminal reference")):
            with self.subTest(field=field):
                changed = deepcopy(row)
                if field == "handoffs":
                    changed[field][0]["value"] += 1
                elif field == "native_events":
                    changed[field][0]["step"], changed[field][1]["step"] = (
                        changed[field][1]["step"], changed[field][0]["step"])
                else:
                    wires = changed[field]["wires"]
                    first = next(index for index, wire in enumerate(wires)
                                 if wire[0] == [0, 0])
                    second = next(index for index, wire in enumerate(wires)
                                  if wire[0] == [1, 0])
                    wires[first][1], wires[second][1] = (
                        wires[second][1], wires[first][1])
                    changed["terminal_graph_sha256"] = m16.spec_digest(
                        changed[field])
                with self.assertRaisesRegex(ValueError, message):
                    m16._validate_saved_native(changed, case, compiler)

    def test_saved_comparison_and_archive_content_are_revalidated(self):
        report = deepcopy(self.report)
        report["comparisons"][0]["same_results"] = False
        with self.assertRaisesRegex(ValueError, "comparisons differ"):
            m16._verify_report_saved(report)
        archive = m16.read_json(m16.TRACE_ARCHIVE)
        changed = deepcopy(archive)
        handoff_case = next(entry for entry in changed["cases"]
                            if entry["native"]["handoffs"])
        handoff_case["native"]["handoffs"][0]["value"] += 1
        with self.assertRaisesRegex(ValueError, "trace archive binding differs"):
            m16.validate_trace_archive(changed, self.report)

    def test_archive_binding_protects_source_and_excludes_timing(self):
        changed = deepcopy(self.report)
        changed["bindings"]["native_source"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "report binding differs"):
            m16.validate_trace_archive(m16.read_json(m16.TRACE_ARCHIVE), changed)
        changed = deepcopy(self.report)
        changed["bindings"]["host_source"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "report binding differs"):
            m16.validate_trace_archive(m16.read_json(m16.TRACE_ARCHIVE), changed)
        changed = deepcopy(self.report)
        changed["timing"]["workers"] = 1
        self.assertTrue(m16.validate_trace_archive(
            m16.read_json(m16.TRACE_ARCHIVE), changed))

    def test_saved_native_zero_uses_completed_prefix(self):
        row = deepcopy(self.by_name["native-9-len3-fifo"])
        row["decoded_results"] = row["decoded_results"][:row["completion_stages"]]
        self.assertEqual(row["decoded_results"], [
            ["SQ", 3], ["BR", 1, 2]])
        self.assertEqual(row["observed_results"], [
            ["SQ", 3], ["BR", 1, 2], None])


if __name__ == "__main__":
    unittest.main()
