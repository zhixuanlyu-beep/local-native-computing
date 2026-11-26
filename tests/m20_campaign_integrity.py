"""Focused regressions for M20 acceptance gates and first-stage construction."""

import unittest

from ic_m15 import cases
from ic_m20 import MATRIX, SMOKE_CASES, _status, _trace
from ic_m20_evidence import METRICS, THRESHOLDS, summarize
from ic_m20_runtime import build_dataflow
from ic_m15_evidence import LIBRARY
from ic_result_controlled_library import load_control_library
from source_ic_coherent_compiler import CoherentICCompiler
from source_feedback_audit import make_sim


def _row(case, costs, *, replayed=True):
    return {
        "case": case,
        "execution": {
            "status": "passed",
            "record": {"resources": dict(zip(METRICS, costs))},
        },
        "replay": {"status": "passed" if replayed else "pending"},
    }


def _baseline():
    return {
        "cases": {case["name"]: dict(zip(METRICS, (1, 1, 1))) for case in cases()},
        "costs": dict(zip(METRICS, (len(MATRIX), len(MATRIX), 1))),
    }


def _at_cost(cost, value):
    rows = [_row(case, (0, 0, 0)) for case in MATRIX]
    rows[0]["execution"]["record"]["resources"][cost] = value
    return rows


def _passed_smoke():
    return [_row(case, (0, 0, 0)) for case in SMOKE_CASES]


class SmokeGate(unittest.TestCase):
    def test_five_smoke_cases_require_execution_and_replay(self):
        self.assertEqual(
            [case["name"] for case in SMOKE_CASES],
            [
                "native-0-len1-fifo",
                "native-0-len3-fifo",
                "native-2-len3-fifo",
                "native-9-len3-fifo",
                "native-9-len3-lifo",
            ],
        )
        smoke = _passed_smoke()
        matrix = [_row(case, (0, 0, 0)) for case in MATRIX]
        self.assertEqual(_status("smoke", smoke, [], {"exceeded": []}), "passed")
        smoke[4]["replay"] = {"status": "failed"}
        self.assertEqual(_status("smoke", smoke, [], {"exceeded": []}), "incomplete")
        self.assertEqual(
            _status("matrix", smoke, matrix, {"exceeded": []}), "incomplete"
        )

    def test_matrix_requires_every_case_replay(self):
        rows = [_row(case, (0, 0, 0)) for case in MATRIX]
        rows[-1]["replay"] = {"status": "pending"}
        self.assertEqual(
            _status("matrix", _passed_smoke(), rows, {"exceeded": []}),
            "incomplete",
        )


class CostGate(unittest.TestCase):
    def test_interaction_threshold_is_strict(self):
        threshold = THRESHOLDS["primitive_interactions"]
        summary = summarize(
            _at_cost("primitive_interactions", threshold), _baseline()
        )
        self.assertEqual(summary["exceeded"], ["primitive_interactions"])
        self.assertEqual(
            _status("matrix", _passed_smoke(), _at_cost("primitive_interactions", threshold), summary),
            "rejected",
        )
        below = summarize(
            _at_cost("primitive_interactions", threshold - 1), _baseline()
        )
        self.assertEqual(below["exceeded"], [])

    def test_allocation_and_peak_limits_are_inclusive(self):
        allocated = summarize(
            _at_cost("total_symbolic_cells_allocated",
                     THRESHOLDS["total_symbolic_cells_allocated"]),
            _baseline(),
        )
        peak = summarize(
            _at_cost("peak_live_cells", THRESHOLDS["peak_live_cells"]),
            _baseline(),
        )
        self.assertEqual(allocated["exceeded"], [])
        self.assertEqual(peak["exceeded"], [])
        over_allocated = summarize(
            _at_cost("total_symbolic_cells_allocated",
                     THRESHOLDS["total_symbolic_cells_allocated"] + 1),
            _baseline(),
        )
        over_peak = summarize(
            _at_cost("peak_live_cells", THRESHOLDS["peak_live_cells"] + 1),
            _baseline(),
        )
        self.assertEqual(over_allocated["exceeded"], ["total_symbolic_cells_allocated"])
        self.assertEqual(over_peak["exceeded"], ["peak_live_cells"])


class Construction(unittest.TestCase):
    def test_compiled_first_has_one_retained_continuation_copy(self):
        compiler = CoherentICCompiler()
        built = build_dataflow(
            0,
            1,
            compiler=compiler,
            library=load_control_library(LIBRARY),
        )
        built.net.check()
        stage = built.stages[0]
        self.assertTrue(stage["compiled_program"])
        self.assertEqual(stage["program_source"], "F")
        self.assertEqual(
            len(stage["compiled_cells"]),
            len(compiler.compile(*make_sim(0)).nodes),
        )
        self.assertEqual(
            built.initial_categories["compiled_first_cells"],
            len(stage["compiled_cells"]),
        )
        self.assertEqual(built.code_leaves, [("F", "LIBRARY")])
        self.assertFalse(any(key.startswith("program_fan") for key in stage))


class PublishedEvidence(unittest.TestCase):
    def test_trace_binds_replay_and_campaign_trace(self):
        report = {
            "format": "M20-COMPILED-FIRST-v1",
            "mode": "smoke",
            "status": "incomplete",
            "bindings": {"format": "M20-COMPILED-FIRST-v1"},
            "smoke": _passed_smoke(),
            "cases": [],
        }
        for row in report["smoke"]:
            row["execution"]["record"].update(
                initial_graph_sha256="initial",
                final_graph_sha256="final",
                trace={"steps": 1},
                campaign_trace={"steps": 1},
            )
            row["replay"] = {
                "status": "passed",
                "record_sha256": "record",
                "steps": 1,
                "pair_stream_sha256": "stream",
            }
        archive = _trace(report)
        self.assertEqual(archive["smoke"][0]["replay"], report["smoke"][0]["replay"])
        self.assertEqual(
            archive["smoke"][0]["campaign_trace"],
            report["smoke"][0]["execution"]["record"]["campaign_trace"],
        )
        report["smoke"][0]["replay"]["pair_stream_sha256"] = "different"
        self.assertNotEqual(_trace(report), archive)


if __name__ == "__main__":
    unittest.main()
