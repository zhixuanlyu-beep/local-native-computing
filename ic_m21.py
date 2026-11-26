"""Run, verify, and independently replay the M21 internal-observer experiment."""

from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from ic_coherent_feedback import read_json, spec_digest, write_json
from ic_m21_evidence import summarize, validate_execution
from ic_m21_execution import run_case
from ic_m21_model import BUDGET, MATRIX_CASES, RULES, SMOKE_CASES, STRATEGY_SPECS, validate_budget
from ic_m21_runtime import completion_gate
from ic_native_control_packets import control_packet
from ic_primitive_port_verifier import RULES as PRIMITIVE_RULES
from ic_schedule_audit import Schedule


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "results/m21_observer_rules.json.gz"
SMOKE_REPORT = ROOT / "results/m21_smoke.json.gz"
FORMAT = "M21-INTERNAL-OBSERVER-v1"
SOURCES = (
    "ic_m21.py", "ic_m21_model.py", "ic_m21_runtime.py", "ic_m21_execution.py",
    "ic_m21_evidence.py", "ic_primitive_port_verifier.py", "ic_fast_reducer.py",
    "ic_schedule_audit.py", "ic_coherent_feedback.py", "ic_coherent_output_decoder.py",
    "ic_evidence_json.py", "ic_research_artifacts.py", "ic_native_control_packets.py",
    "ic_program_suspension.py", "ic_safe_program_activation.py", "ic_result_controlled_library.py",
    "ic_program_code_bridge.py", "ic_package_codec.py", "lafont_ic_macro_builder.py",
)
GATE_INPUTS = ("results/structure_library.json.gz", "results/structure_reuse.json.gz",
               "results/program_code_bridge.json.gz")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def artifact_paths(path):
    require(path.name.endswith(".json.gz"), "report filename must end in .json.gz")
    stem = path.name.removesuffix(".json.gz")
    return path, path.with_name(stem + "_trace.json.gz"), path.with_name(stem + "_failures.json")


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        write_json(temporary, value)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def identity(budget):
    return {
        "sources": {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES},
        "reused_components": {
            "control_packets": [spec_digest(control_packet(bit).to_dict()) for bit in (False, True)],
            "completion_gate": spec_digest(completion_gate().to_dict()),
            "completion_gate_inputs": {name: sha256((ROOT / name).read_bytes()).hexdigest()
                                       for name in GATE_INPUTS},
        },
        "primitive_rules": spec_digest([["".join(pair), *rule] for pair, rule in PRIMITIVE_RULES.items()]),
        "rule_table": {name: list(bits) for name, bits in RULES.items()},
        "strategies": STRATEGY_SPECS,
        "schedules": [Schedule("fifo").to_dict(), Schedule("lifo").to_dict(),
                      Schedule("seeded", 17).to_dict()],
        "budget": validate_budget(budget),
        "smoke_cases": list(SMOKE_CASES),
        "matrix_cases_sha256": spec_digest(MATRIX_CASES),
    }


def _verdict(case, budget, record, trace):
    try:
        observation = validate_execution(case, budget, record, trace)
    except (AssertionError, KeyError, ValueError, TypeError, IndexError) as error:
        return {"status": "incomplete", "reason": str(error)}
    return {"status": "passed", "observation": observation}


def _attempt(case, budget, *, reverse_branch=False):
    try:
        record, trace = run_case(case, budget, reverse_branch=reverse_branch)
    except Exception as error:
        return {
            "record": None, "trace_sha256": spec_digest([]), "status": "incomplete",
            "error_type": type(error).__name__, "reason": str(error),
        }, []
    return {"record": record, "trace_sha256": spec_digest(trace),
            **_verdict(case, budget, record, trace)}, trace


def _proof(attempt, trace):
    return {"status": "passed", "record_sha256": spec_digest(attempt["record"]),
            "trace_sha256": spec_digest(trace), "steps": len(trace)}


def _same_attempt(left, right, left_trace, right_trace):
    return spec_digest(left) == spec_digest(right) and spec_digest(left_trace) == spec_digest(right_trace)


def _phase(cases, budget, traces, phase):
    rows = []
    for case in cases:
        key = f"{phase}/{case['name']}"
        attempt, trace = _attempt(case, budget)
        traces[key] = trace
        replay = {"status": "pending"}
        if attempt["status"] == "passed":
            fresh, fresh_trace = _attempt(case, budget)
            if _same_attempt(attempt, fresh, trace, fresh_trace):
                replay = _proof(fresh, fresh_trace)
            else:
                replay = {"status": "incomplete", "reason": "fresh replay differs from execution",
                          "attempt": fresh}
                traces[key + "/replay"] = fresh_trace
        rows.append({"case": case, "execution": attempt, "replay": replay})
    return rows


def _all_passed(rows):
    return all(row["execution"]["status"] == row["replay"]["status"] == "passed" for row in rows)


def _negative_inputs():
    adaptive = next(case for case in SMOKE_CASES if case["rule"] == "H01" and case["strategy"] == "adaptive")
    return {
        "reversed_branch": (adaptive, BUDGET, True),
        "low_budget": (adaptive, {**BUDGET, "primitive_interactions": 1}, False),
    }


def _alter_trace(trace):
    return [trace[0], trace[0], *trace[2:]]


def _negatives(traces, smoke):
    checks = {}
    for name, (case, budget, reverse_branch) in _negative_inputs().items():
        attempt, trace = _attempt(case, budget, reverse_branch=reverse_branch)
        traces[f"negative/{name}"] = trace
        checks[name] = attempt

    case, budget, _ = _negative_inputs()["reversed_branch"]
    original = next(row["execution"] for row in smoke if row["case"] == case)
    altered = _alter_trace(traces[f"smoke/{case['name']}"])
    traces["negative/tampered_trace"] = altered
    checks["tampered_trace"] = {
        "original_case": case["name"], "trace_sha256": spec_digest(altered),
        **_tamper_verdict(case, budget, original, altered),
    }
    return checks


def _tamper_verdict(case, budget, original, altered):
    # Give the altered trace a fresh digest and run the usual acceptance check.
    return _verdict(case, budget, original["record"], altered)


def _failures(report):
    return {
        "format": FORMAT + "-FAILURES",
        "status": report["status"],
        "report_sha256": spec_digest(report),
        "failures": [
            {"phase": phase, "case": row["case"], "attempt": kind, "evidence": row[kind]}
            for phase in ("smoke", "matrix") for row in report[phase] for kind in ("execution", "replay")
            if row[kind]["status"] != "passed"
        ],
        "negative_controls": [
            {"name": name, "status": result["status"], "reason": result.get("reason"),
             "trace_sha256": result["trace_sha256"]}
            for name, result in sorted(report["negative_controls"].items())
        ],
    }


def _status(smoke, matrix, negatives, summary, mode):
    if not _all_passed(smoke):
        return "incomplete"
    if mode == "smoke":
        return "passed"
    if _all_passed(matrix) and summary["accepted"] and _negative_checks_pass(negatives):
        return "passed"
    return "incomplete"


def _negative_checks_pass(negatives):
    if set(negatives) != {"reversed_branch", "low_budget", "tampered_trace"}:
        return False
    if any(attempt["status"] != "incomplete" for attempt in negatives.values()):
        return False
    reversed_branch = negatives["reversed_branch"]["record"]
    low_budget = negatives["low_budget"]["record"]
    return (
        reversed_branch is not None and reversed_branch["terminal_record"] == [[0, 0], [2, 0]]
        and reversed_branch["request_sequence"] == [0, 2]
        and low_budget is not None and low_budget["status"] == "resource-cutoff"
        and low_budget["resources"]["primitive_interactions"] == 1
        and negatives["tampered_trace"]["reason"] == "archived primitive pair is not active at step 2"
    )


def campaign(mode, budget):
    bindings = identity(budget)
    traces = {}
    smoke = _phase(SMOKE_CASES, budget, traces, "smoke")
    matrix, negatives = [], {}
    if mode == "matrix" and _all_passed(smoke):
        matrix = _phase(MATRIX_CASES, budget, traces, "matrix")
        negatives = _negatives(traces, smoke)
    summary = summarize(smoke, matrix)
    archive = {"format": FORMAT + "-TRACE", "bindings_sha256": spec_digest(bindings), "traces": traces}
    report = {
        "format": FORMAT, "mode": mode, "bindings": bindings, "smoke": smoke, "matrix": matrix,
        "negative_controls": negatives, "summary": summary,
        "trace_sha256": spec_digest(archive), "status": _status(smoke, matrix, negatives, summary, mode),
    }
    return report, archive, _failures(report)


def _verify_attempt(case, budget, attempt, trace):
    if attempt["record"] is None:
        require(set(attempt) == {"record", "trace_sha256", "status", "error_type", "reason"}
                and attempt["status"] == "incomplete" and trace == []
                and attempt["trace_sha256"] == spec_digest(trace)
                and isinstance(attempt["error_type"], str) and isinstance(attempt["reason"], str),
                "invalid construction failure evidence")
        return
    require(attempt == {"record": attempt["record"], "trace_sha256": spec_digest(trace),
                        **_verdict(case, budget, attempt["record"], trace)},
            "case outcome or ordered trace differs")


def _verify_phase(rows, cases, budget, traces, expected_keys, phase):
    require([row["case"] for row in rows] == list(cases), f"{phase} case coverage differs")
    for row in rows:
        case = row["case"]
        key = f"{phase}/{case['name']}"
        expected_keys.add(key)
        trace, attempt, replay = traces[key], row["execution"], row["replay"]
        _verify_attempt(case, budget, attempt, trace)
        if attempt["status"] != "passed":
            require(replay == {"status": "pending"}, "replay has no accepted execution")
        elif replay["status"] == "passed":
            require(replay == _proof(attempt, trace), "archived replay differs from accepted execution")
        else:
            replay_key = key + "/replay"
            expected_keys.add(replay_key)
            fresh_trace, fresh = traces[replay_key], replay["attempt"]
            _verify_attempt(case, budget, fresh, fresh_trace)
            require(replay["status"] == "incomplete" and replay["reason"] == "fresh replay differs from execution"
                    and not _same_attempt(attempt, fresh, trace, fresh_trace),
                    "inconsistent failed replay")


def _verify_negatives(negatives, smoke, traces, expected_keys):
    inputs = _negative_inputs()
    require(set(negatives) == {*inputs, "tampered_trace"}, "negative control coverage differs")
    for name, (case, budget, _) in inputs.items():
        key = f"negative/{name}"
        expected_keys.add(key)
        _verify_attempt(case, budget, negatives[name], traces[key])

    key = "negative/tampered_trace"
    expected_keys.add(key)
    case, budget, _ = inputs["reversed_branch"]
    original = next(row["execution"] for row in smoke if row["case"] == case)
    original_trace, altered = traces[f"smoke/{case['name']}"], traces[key]
    require(original["status"] == "passed" and len(original_trace) >= 2
            and altered == _alter_trace(original_trace)
            and negatives["tampered_trace"] == {"original_case": case["name"], "trace_sha256": spec_digest(altered),
                                                 **_tamper_verdict(case, budget, original, altered)},
            "tampered trace fixture differs")


def verify_report(report, archive, failures, *, rerun=False):
    require(set(report) == {"format", "mode", "bindings", "smoke", "matrix", "negative_controls",
                            "summary", "trace_sha256", "status"}
            and set(archive) == {"format", "bindings_sha256", "traces"}, "report or trace schema differs")
    mode, bindings = report["mode"], report["bindings"]
    budget = bindings["budget"]
    require(report["format"] == FORMAT and mode in {"smoke", "matrix"}
            and spec_digest(bindings) == spec_digest(identity(budget)), "report bindings differ")
    require(archive["format"] == FORMAT + "-TRACE"
            and archive["bindings_sha256"] == spec_digest(bindings)
            and report["trace_sha256"] == spec_digest(archive), "trace archive binding differs")
    smoke, matrix, negatives = report["smoke"], report["matrix"], report["negative_controls"]
    traces = archive["traces"]
    expected_keys = set()
    _verify_phase(smoke, SMOKE_CASES, budget, traces, expected_keys, "smoke")
    if mode == "matrix" and _all_passed(smoke):
        _verify_phase(matrix, MATRIX_CASES, budget, traces, expected_keys, "matrix")
        _verify_negatives(negatives, smoke, traces, expected_keys)
    else:
        require(not matrix and not negatives, "matrix evidence requires a passed smoke phase")
    summary = summarize(smoke, matrix)
    require(set(traces) == expected_keys and summary == report["summary"]
            and report["status"] == _status(smoke, matrix, negatives, summary, mode)
            and failures == _failures(report), "trace coverage, conclusion, or failure ledger differs")
    if rerun:
        _rerun_report(report, traces, budget)


def _rerun_report(report, traces, budget):
    for phase in ("smoke", "matrix"):
        for row in report[phase]:
            case = row["case"]
            key = f"{phase}/{case['name']}"
            fresh, fresh_trace = _attempt(case, budget)
            require(_same_attempt(row["execution"], fresh, traces[key], fresh_trace),
                    f"{key}: fresh replay differs in graph, events, ledger, or ordered trace")
    if report["negative_controls"]:
        case, _, _ = _negative_inputs()["reversed_branch"]
        key = f"smoke/{case['name']}"
        fresh_traces = {key: traces[key]}
        require(_negatives(fresh_traces, report["smoke"]) == report["negative_controls"]
                and all(traces[key] == trace for key, trace in fresh_traces.items()),
                "fresh negative controls differ")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true", help="run and independently replay four FIFO smoke cases")
    mode.add_argument("--matrix", action="store_true", help="run smoke, then execute and replay the full matrix")
    mode.add_argument("--verify-report", nargs="?", const=REPORT, type=Path, help="verify the report and sidecars")
    parser.add_argument("--rerun", action="store_true", help="rebuild the graphs and rerun every archived execution")
    parser.add_argument("--report", type=Path, help="write the report and its sidecars at a custom path")
    parser.add_argument("--max-interactions", type=int, help="lower the per-case primitive interaction limit")
    parser.add_argument("--max-live-cells", type=int, help="lower the per-case live-cell limit")
    args = parser.parse_args()
    if args.rerun and args.verify_report is None:
        parser.error("--rerun requires --verify-report")
    custom_budget = {"primitive_interactions": args.max_interactions, "live_cells": args.max_live_cells}
    if args.verify_report is not None and (args.report or any(value is not None for value in custom_budget.values())):
        parser.error("verification uses the saved path and budget")
    if any(value is not None and value < 0 for value in custom_budget.values()):
        parser.error("budgets must be nonnegative")
    try:
        if args.verify_report is not None:
            artifacts = tuple(read_json(path) for path in artifact_paths(args.verify_report))
            verify_report(*artifacts, rerun=args.rerun)
            report = artifacts[0]
            print(f"M21 report verified ({report['status']})")
        else:
            paths = artifact_paths(args.report or (SMOKE_REPORT if args.smoke else REPORT))
            budget = {**BUDGET, **{key: value for key, value in custom_budget.items() if value is not None}}
            report, archive, failures = campaign("smoke" if args.smoke else "matrix", budget)
            try:
                verify_report(report, archive, failures)
            except (AssertionError, KeyError, ValueError, TypeError, IndexError) as error:
                report["status"] = "incomplete"
                failures = {**_failures(report), "verification_error": str(error)}
            for path, artifact in zip((paths[1], paths[2], paths[0]), (archive, failures, report)):
                atomic_json(path, artifact)
            print(f"M21 {report['mode']} {report['status']}. Evidence written to {paths[0]}")
    except (OSError, KeyError, ValueError, TypeError, IndexError) as error:
        parser.exit(1, f"M21 evidence error: {error}\n")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
