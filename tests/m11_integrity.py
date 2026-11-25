"""Coverage, replay, and hostile edits to the M11 exact-optimum proof."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ic_m10
import ic_m11
import ic_m11_freeze as frozen
import ic_m11_runtime as runtime


def _proof_copy(bindings):
    """A structurally valid proof skeleton with every frozen winner present."""
    topologies = []
    for topology, domain, holdout in zip(
            bindings["topologies"], bindings["domains"], bindings["holdouts"], strict=True):
        optimum = bindings["optima"][topology["id"]]
        winners = set(optimum["winners"])
        rows = []
        for candidate in bindings["candidates"]:
            identifier = candidate["id"]
            if identifier in winners:
                rows.append({
                    "candidate": identifier,
                    "compiled_ir_sha256": "0" * 64,
                    "records": [
                        {"input_index": position, "bits": bits}
                        for position, bits in enumerate(domain["inputs"])
                    ],
                    "witness": None,
                })
            else:
                rows.append({
                    "candidate": identifier,
                    "compiled_ir_sha256": "0" * 64,
                    "records": None,
                    "witness": {
                        "kind": ic_m11.PREFIX,
                        "input_index": 0,
                        "bits": domain["inputs"][0],
                        "initial_graph_sha256": "0" * 64,
                        "steps": optimum["upper_bound"] + 1,
                        "budget": dict(bindings["budget"]),
                    },
                })
        topologies.append({
            "id": topology["id"],
            "upper_bound": optimum["upper_bound"],
            "candidates": rows,
            "holdout": {
                "candidate": optimum["representative"],
                "records": [
                    {"input_index": position, "bits": bits}
                    for position, bits in enumerate(holdout["inputs"])
                ],
                "all_correct": True,
                "worst_fifo_interactions": optimum["upper_bound"],
            },
        })
    return {
        "contract": ic_m11.VERSION,
        "freeze_sha256": ic_m11.spec_digest(bindings),
        "topologies": topologies,
    }


class FreezeAndCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bindings = frozen.require_frozen()
        cls.proof = _proof_copy(cls.bindings)

    def rejects(self, proof, message):
        with self.assertRaisesRegex(ValueError, message):
            ic_m11._check_coverage(proof, self.bindings)

    def test_freeze_reconstructs_m10_domain_without_archive(self):
        self.assertEqual(self.bindings["contract"], "M11-v1")
        self.assertEqual(len(self.bindings["candidates"]), 770)
        self.assertEqual(len(self.bindings["domains"][0]["inputs"]), 64)
        self.assertEqual(len(self.bindings["holdouts"][1]["inputs"]), 256)
        self.assertEqual(
            (self.bindings["optima"]["star4"]["upper_bound"],
             len(self.bindings["optima"]["star4"]["winners"])),
            (82, 96))
        self.assertEqual(
            (self.bindings["optima"]["cycle4"]["upper_bound"],
             len(self.bindings["optima"]["cycle4"]["winners"])),
            (266, 64))
        self.assertEqual(
            (self.bindings["optima"]["star4"]["representative"],
             self.bindings["optima"]["cycle4"]["representative"]),
            ("Q146", "Q178"))

    def test_candidate_omission_is_rejected(self):
        proof = deepcopy(self.proof)
        proof["topologies"][0]["candidates"].pop()
        self.rejects(proof, "candidate coverage")

    def test_candidate_identity_substitution_is_rejected(self):
        proof = deepcopy(self.proof)
        proof["topologies"][1]["candidates"][0]["candidate"] = "Q999"
        self.rejects(proof, "candidate omitted, substituted, or reordered")

    def test_tie_missing_record_is_rejected(self):
        proof = deepcopy(self.proof)
        proof["topologies"][0]["candidates"][146]["records"].pop()
        self.rejects(proof, "complete replay omitted")

    def test_holdout_input_cannot_enter_search(self):
        proof = deepcopy(self.proof)
        proof["topologies"][0]["candidates"][146]["records"][0]["bits"] = deepcopy(
            self.bindings["holdouts"][0]["inputs"][0])
        self.rejects(proof, "differs from frozen search")

    def test_holdout_record_identity_is_checked(self):
        proof = deepcopy(self.proof)
        proof["topologies"][0]["holdout"]["records"][0]["input_index"] = 1
        self.rejects(proof, "input evidence omitted, repeated, or reordered")

    def test_duplicate_candidate_id_is_rejected(self):
        proof = deepcopy(self.proof)
        candidates = proof["topologies"][0]["candidates"]
        candidates[1]["candidate"] = candidates[0]["candidate"]
        self.rejects(proof, "candidate omitted, substituted, or reordered")

    def test_witness_missing_is_rejected(self):
        proof = deepcopy(self.proof)
        proof["topologies"][0]["candidates"][0]["witness"] = None
        self.rejects(proof, "complete replay omitted")

    def test_freeze_archive_is_digest_bound(self):
        baseline = frozen.read_baseline(frozen.BASELINE, self.bindings)
        self.assertEqual(baseline["contract"], "M10-v1")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.json.gz"
            path.write_bytes(frozen.BASELINE.read_bytes() + b"x")
            with self.assertRaisesRegex(ValueError, "archive digest"):
                frozen.read_baseline(path, self.bindings)

    def test_source_tampering_invalidates_freeze(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "M11_FREEZE.json"
            path.write_text(json.dumps(self.bindings), encoding="utf-8")
            changed = json.loads(path.read_text(encoding="utf-8"))
            changed["sources"]["ic_m11.py"] = "0" * 64
            path.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "source digests"):
                frozen.require_frozen(path)


class WitnessAndPrefix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bindings = ic_m10.frozen_bindings()
        cls.bindings = bindings
        cls.candidate = bindings["candidates"][0]
        cls.inputs = bindings["domains"][0]["inputs"]
        cls.replay = runtime.Replay("star4", bindings["budget"], engine="python")
        cls.prepared = cls.replay.prepare(cls.candidate)

    def test_small_complete_replay_matches_m10(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        actual = self.replay.full(case)
        expected = ic_m10_search_evaluate(self.candidate, self.prepared, self.inputs[0])
        self.assertEqual(actual, expected)
        self.assertEqual((actual["status"], actual["steps"]), ("passed", 582))

    def test_prefix_above_upper_is_an_exact_cutoff(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        record = self.replay.prefix(case, 20)
        self.assertEqual(record["steps"], 21)
        self.assertEqual(record["step_limit"], 21)
        self.assertEqual(record["status"], "incomplete")
        self.assertFalse(record["whole_graph_matches_reference"])
        self.assertLess(record["steps"], self.bindings["budget"]["max_steps"])

    def test_equal_to_upper_static_witness_is_rejected(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        bound = ic_m11._lower_bound(case.initial_live_cells, case.reference_live_cells)
        witness = ic_m11._witness(self.replay, case, bound - 1, ic_m11.STATIC)
        with self.assertRaisesRegex(ValueError, "strictly exceed"):
            ic_m11._verify_witness(
                self.replay, self.candidate, self.prepared, self.inputs, bound, witness)

    def test_graph_digest_tampering_is_rejected(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        witness = ic_m11._witness(self.replay, case, 400, ic_m11.PREFIX)
        witness["initial_graph_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "graph digest"):
            ic_m11._verify_witness(self.replay, self.candidate, self.prepared, self.inputs, 400, witness)

    def test_prefix_budget_tampering_is_rejected(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        witness = ic_m11._witness(self.replay, case, 400, ic_m11.PREFIX)
        witness["budget"]["max_steps"] -= 1
        with self.assertRaisesRegex(ValueError, "differs from replay"):
            ic_m11._verify_witness(self.replay, self.candidate, self.prepared, self.inputs, 400, witness)

    def test_step_tampering_is_rejected(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        witness = ic_m11._witness(self.replay, case, 400, ic_m11.PREFIX)
        witness["steps"] += 1
        with self.assertRaisesRegex(ValueError, "differs from replay"):
            ic_m11._verify_witness(
                self.replay, self.candidate, self.prepared, self.inputs, 400, witness)

    def test_early_frozen_budget_cutoff_is_not_a_prefix_witness(self):
        budget = {**self.bindings["budget"], "max_steps": 300}
        replay = runtime.Replay("star4", budget, engine="python")
        case = replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        record = replay.full(case)
        self.assertEqual((record["status"], record["steps"]), ("incomplete", 300))
        with self.assertRaisesRegex(ValueError, "frozen budget cutoff"):
            ic_m11._witness(replay, case, 299, ic_m11.PREFIX)

    def test_cell_budget_cutoff_before_prefix_target_is_rejected(self):
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        budget = {**self.bindings["budget"], "max_cells": case.initial_live_cells - 1}
        replay = runtime.Replay("star4", budget, engine="python")
        record = replay.prefix(case, 400)
        self.assertEqual((record["status"], record["steps"]), ("resource-exhausted", 0))
        with self.assertRaisesRegex(ValueError, "must reach exactly"):
            ic_m11._witness(replay, case, 400, ic_m11.PREFIX)

    def test_cutoff_marked_passed_fails_complete_replay(self):
        budget = {**self.bindings["budget"], "max_steps": 20}
        replay = runtime.Replay("star4", budget, engine="python")
        case = self.replay.build(self.candidate, self.prepared, self.inputs[0], 0)
        tampered = replay.full(case)
        self.assertEqual((tampered["status"], tampered["steps"]), ("incomplete", 20))
        tampered.update(status="passed", whole_graph_matches_reference=True)
        with self.assertRaisesRegex(ValueError, "did not reach a correct complete terminal"):
            list(ic_m11._replay_records(
                replay, self.candidate, self.prepared, self.inputs[:1], [tampered]))


def ic_m10_search_evaluate(candidate, prepared, bits):
    """Call the M10 full-run primitive without mutating shared module state."""
    import ic_m10_search
    return ic_m10_search.evaluate_input(
        candidate, prepared, bits, 0, ic_m10.BUDGET, engine="python")


if __name__ == "__main__":
    unittest.main()
