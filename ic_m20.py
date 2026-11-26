"""Measure and independently replay the M20 compiled-first candidate."""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from time import monotonic
import traceback

from ic_coherent_feedback import read_json, spec_digest
from ic_m15 import BUDGET, cases, schedule_for
from ic_m15_evidence import LIBRARY
from ic_m15_runtime import TRACE_BATCH
from ic_m16 import validate_interaction_digest
from ic_m18 import DeadlineReached, MAX_SECONDS, atomic_json, file_digest, require
from ic_m18_runtime import run_dataflow
from ic_m19 import CampaignTrace, INPUTS as M19_INPUTS, SOURCES as M19_SOURCES
from ic_m20_evidence import (
    FORMAT,
    SMOKES,
    THRESHOLDS,
    VARIANT,
    load_baseline,
    summarize,
    validate_record,
)
from ic_result_controlled_library import load_control_library
from source_ic_coherent_compiler import CoherentICCompiler


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "results/m20_compiled_first.json.gz"
TRACE = ROOT / "results/m20_replay_trace.json.gz"
FAILURES = ROOT / "results/m20_failures.json"
SMOKE_REPORT = ROOT / "results/m20_smoke.json.gz"
SMOKE_TRACE = ROOT / "results/m20_smoke_trace.json.gz"
SMOKE_FAILURES = ROOT / "results/m20_smoke_failures.json"
CHECKPOINT = ROOT / "results/m20_checkpoint"
MATRIX = tuple(cases())
SMOKE_CASES = tuple(next(case for case in MATRIX if case["name"] == name) for name in SMOKES)
SOURCES = set(M19_SOURCES) | {"ic_m20.py", "ic_m20_runtime.py", "ic_m20_evidence.py"}
FAILED_STATES = {"deadline", "failed", "resource-cutoff", "wrong-normal-form"}


def identity(seconds):
    return {
        "format": FORMAT,
        "variant": VARIANT,
        "sources": {name: file_digest(ROOT / name) for name in sorted(SOURCES)},
        "inputs": {path.name: file_digest(path) for path in M19_INPUTS},
        "matrix": list(MATRIX),
        "smoke": list(SMOKE_CASES),
        "budget": {**BUDGET, "phase_seconds": float(seconds)},
        "thresholds": THRESHOLDS,
    }


def _proof(record):
    trace = record["campaign_trace"]
    return {
        "status": "passed",
        "record_sha256": spec_digest(record),
        "steps": trace["steps"],
        "pair_stream_sha256": trace["record_stream_sha256"],
    }


def _validate_execution(case, record, compiler):
    validate_record(case, record, compiler)
    trace = record["campaign_trace"]
    validate_interaction_digest(trace, steps=record["resources"]["primitive_interactions"])
    batches = [{key: batch[key] for key in ("start", "stop", "sha256")} for batch in trace["batches"]]
    require(trace["batch_steps"] == TRACE_BATCH and batches == record["trace"]["batches"],
            "campaign trace differs from the native interaction batches")


def _job_path(directory, header):
    return (Path(directory) / header["binding_sha256"] / header["phase"]
            / f"{header['case']['name']}.json.gz")


def _write_job(path, header, result):
    if result["status"] != "passed":
        path = path.with_name(path.name.replace(".json.gz", ".failure.json.gz"))
    atomic_json(path, {"header": header, "result_sha256": spec_digest(result), "result": result})


def _worker(case, path, header, deadline, fresh, original):
    from ic_m20_runtime import build_dataflow

    compiler = CoherentICCompiler()
    if not fresh and path.is_file():
        try:
            saved = read_json(path)
            result = saved["result"]
            require(saved["header"] == header and result["status"] == "passed"
                    and saved["result_sha256"] == spec_digest(result), "invalid checkpoint")
            if original is None:
                _validate_execution(case, result["record"], compiler)
            else:
                require(result == _proof(original), "checkpoint replay differs from execution")
            return result
        except (KeyError, OSError, TypeError, ValueError):
            pass

    trace = CampaignTrace(deadline, original["campaign_trace"] if original is not None else None)
    trace.batch_steps = TRACE_BATCH
    record = None
    try:
        trace.check_deadline()
        library = load_control_library(LIBRARY)
        built = build_dataflow(case["numbers"][0], case["length"], compiler=compiler, library=library)
        trace.check_deadline()
        record = run_dataflow(built, schedule_for(case), compiler=compiler, budget=BUDGET, trace=trace)
        if record["status"] != "passed":
            result = {"status": record["status"], "record": record, "partial_trace": trace.snapshot()}
        else:
            record.pop("host_seconds")
            record.update(case=case["name"], matrix_case_sha256=spec_digest(case),
                          campaign_trace=trace.finish())
            _validate_execution(case, record, compiler)
            if original is None:
                result = {"status": "passed", "record": record}
            else:
                require(record == original, "replay graph, protocol, or resource ledger differs")
                result = _proof(original)
            trace.check_deadline()
    except Exception as error:
        result = {
            "status": "deadline" if isinstance(error, DeadlineReached) else "failed",
            "error": str(error),
            "traceback": traceback.format_exc(),
            "steps_observed": trace.steps,
            "partial_trace": trace.snapshot(),
        }
        if record is not None:
            result["record"] = record
    _write_job(path, header, result)
    return result


def run_phase(phase, matrix, *, args, binding, originals=None):
    deadline = monotonic() + args.seconds
    binding_sha = spec_digest(binding)
    work = [case for case in matrix if originals is None or case["name"] in originals]
    if not work:
        return {}
    remaining = iter(work)
    results = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = {}

        def submit_next():
            if monotonic() >= deadline:
                return
            case = next(remaining, None)
            if case is None:
                return
            original = originals[case["name"]] if originals is not None else None
            header = {
                "binding_sha256": binding_sha,
                "phase": phase,
                "case": case,
                "reference_sha256": spec_digest(original) if original is not None else None,
            }
            path = _job_path(args.checkpoint, header)
            try:
                future = pool.submit(_worker, case, path, header, deadline, args.fresh, original)
            except RuntimeError as error:
                result = {"status": "failed", "error": f"worker pool stopped: {error}"}
                results[case["name"]] = result
                for skipped in remaining:
                    results[skipped["name"]] = result
                return
            pending[future] = (case, path, header)

        for _ in range(min(args.workers, len(work))):
            submit_next()
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                case, path, header = pending.pop(future)
                try:
                    result = future.result()
                except Exception as error:
                    result = {"status": "failed", "error": str(error), "traceback": traceback.format_exc()}
                    _write_job(path, header, result)
                results[case["name"]] = result
                steps = result.get("steps", result.get("record", {}).get("resources", {})
                                   .get("primitive_interactions", result.get("steps_observed", "")))
                print("M20", phase, case["name"], result["status"], steps, result.get("error", ""), flush=True)
                submit_next()
    for case in work:
        results.setdefault(case["name"], {"status": "deadline", "error": "case not started before deadline"})
    return results


def _rows(matrix, executions, replays):
    return [
        {"case": case, "execution": executions.get(case["name"], {"status": "pending"}),
         "replay": replays.get(case["name"], {"status": "pending"})}
        for case in matrix
    ]


def _originals(rows):
    return {row["case"]["name"]: row["execution"]["record"]
            for row in rows if row["execution"]["status"] == "passed"}


def _all_passed(rows):
    return all(row["execution"]["status"] == row["replay"]["status"] == "passed" for row in rows)


def _status(mode, smoke, rows, summary):
    if not _all_passed(smoke) or (mode == "matrix" and not _all_passed(rows)):
        return "incomplete"
    if mode == "smoke":
        return "passed"
    return "rejected" if summary["exceeded"] else "recommended"


def _trace(report):
    def digest_rows(rows):
        keys = ("initial_graph_sha256", "final_graph_sha256", "trace", "campaign_trace")
        return [
            {"case": row["case"]["name"], "replay": row["replay"],
             **{key: row["execution"]["record"][key] for key in keys}}
            for row in rows if row["execution"]["status"] == "passed"
        ]

    return {
        "format": FORMAT + "-TRACE",
        "report_sha256": spec_digest({key: value for key, value in report.items() if key != "trace_sha256"}),
        "smoke": digest_rows(report["smoke"]),
        "cases": digest_rows(report["cases"]),
    }


def _failures(report):
    return {
        "format": FORMAT + "-FAILURES",
        "status": report["status"],
        "binding_sha256": spec_digest(report["bindings"]),
        "failures": [
            {"phase": phase, "case": row["case"]["name"], "evidence": row[key]}
            for rows, execution, replay in (
                (report["smoke"], "smoke", "smoke-replay"), (report["cases"], "matrix", "replay"))
            for key, phase in (("execution", execution), ("replay", replay))
            for row in rows if row[key]["status"] != "passed"
        ],
    }


def verify_report(report, archive, failures, binding, baseline):
    mode = report["mode"]
    require(report["format"] == FORMAT and report["bindings"] == binding and mode in ("smoke", "matrix"),
            "report source, evidence, or campaign configuration differs")
    smoke, rows = report["smoke"], report["cases"]
    require([row["case"] for row in smoke] == list(SMOKE_CASES)
            and [row["case"] for row in rows] == (list(MATRIX) if mode == "matrix" else []),
            "report case coverage differs")
    compiler = CoherentICCompiler()
    for row in smoke + rows:
        execution, replay = row["execution"], row["replay"]
        require(execution["status"] in FAILED_STATES | {"passed", "pending"}
                and replay["status"] in FAILED_STATES | {"passed", "pending"}, "invalid case status")
        if execution["status"] == "passed":
            _validate_execution(row["case"], execution["record"], compiler)
            if replay["status"] == "passed":
                require(replay == _proof(execution["record"]), "reported replay differs from execution")
        else:
            require(replay["status"] == "pending", "replay has no accepted execution")
    if not _all_passed(smoke):
        require(all(row["execution"]["status"] == row["replay"]["status"] == "pending" for row in rows),
                "matrix was started before smoke acceptance")
    measured = rows if mode == "matrix" else smoke
    summary = summarize(measured, baseline)
    require(report["status"] == _status(mode, smoke, rows, summary),
            "report conclusion differs from acceptance gates")
    require(report["summary"] == summary, "reported comparisons or totals differ")
    require(archive == _trace(report) and report["trace_sha256"] == spec_digest(archive),
            "compact archive binding differs")
    require(failures == _failures(report), "failure ledger differs from report")


def _campaign(args, binding, baseline, mode):
    smoke_runs = run_phase("smoke", SMOKE_CASES, args=args, binding=binding)
    smoke_replays = run_phase("smoke-replay", SMOKE_CASES, args=args, binding=binding,
                              originals=_originals(_rows(SMOKE_CASES, smoke_runs, {})))
    smoke = _rows(SMOKE_CASES, smoke_runs, smoke_replays)
    runs, replays = {}, {}
    if mode == "matrix" and _all_passed(smoke):
        runs = run_phase("matrix", MATRIX, args=args, binding=binding)
        replays = run_phase("replay", MATRIX, args=args, binding=binding,
                            originals=_originals(_rows(MATRIX, runs, {})))
    rows = _rows(MATRIX, runs, replays) if mode == "matrix" else []
    measured = rows if mode == "matrix" else smoke
    summary = summarize(measured, baseline)
    report = {
        "format": FORMAT,
        "mode": mode,
        "status": _status(mode, smoke, rows, summary),
        "bindings": binding,
        "smoke": smoke,
        "cases": rows,
        "summary": summary,
    }
    archive = _trace(report)
    report["trace_sha256"] = spec_digest(archive)
    failures = _failures(report)
    atomic_json(args.failures, failures)
    verify_report(report, archive, failures, binding, baseline)
    atomic_json(args.trace, archive)
    atomic_json(args.report, report)
    print(f"M20 {mode} {report['status']}. Evidence written to {args.report}", flush=True)
    return 1 if report["status"] == "incomplete" else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true", help="execute and independently replay the five smoke cases")
    mode.add_argument("--matrix", action="store_true", help="run smoke, the full matrix, and independent replays")
    mode.add_argument("--verify-report", nargs="?", const=REPORT, type=Path, help="verify a saved report and artifacts")
    parser.add_argument("--rerun", action="store_true", help="independently rerun archived executions during verification")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seconds", type=float, default=MAX_SECONDS, help="cap per phase in seconds, up to eight hours")
    parser.add_argument("--fresh", action="store_true", help="ignore successful campaign checkpoints")
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--failures", type=Path)
    args = parser.parse_args()
    if args.workers < 1 or not 0 < args.seconds <= MAX_SECONDS:
        parser.error("workers must be positive and seconds must be in (0, 28800]")
    if args.rerun and args.verify_report is None:
        parser.error("--rerun requires --verify-report")

    baseline = load_baseline()
    if args.verify_report is None:
        args.report = args.report or (SMOKE_REPORT if args.smoke else REPORT)
        args.trace = args.trace or args.report.with_name((SMOKE_TRACE if args.smoke else TRACE).name)
        args.failures = args.failures or args.report.with_name((SMOKE_FAILURES if args.smoke else FAILURES).name)
        require(len({path.resolve() for path in (args.report, args.trace, args.failures)}) == 3,
                "report, trace, and failure ledger must be separate files")
        return _campaign(args, identity(args.seconds), baseline, "smoke" if args.smoke else "matrix")

    report = read_json(args.verify_report)
    seconds = report["bindings"]["budget"]["phase_seconds"]
    require(type(seconds) in (int, float) and 0 < seconds <= MAX_SECONDS, "invalid archived phase budget")
    binding = identity(seconds)
    smoke = report["mode"] == "smoke"
    trace_path = args.trace or args.verify_report.with_name((SMOKE_TRACE if smoke else TRACE).name)
    failures_path = args.failures or args.verify_report.with_name((SMOKE_FAILURES if smoke else FAILURES).name)
    verify_report(report, read_json(trace_path), read_json(failures_path), binding, baseline)
    if args.rerun:
        args.fresh = True
        args.seconds = min(args.seconds, seconds)
        failures = []
        for phase, matrix, rows in (("verify-smoke", SMOKE_CASES, report["smoke"]),
                                    ("verify-matrix", MATRIX, report["cases"])):
            results = run_phase(phase, matrix, args=args, binding=binding, originals=_originals(rows))
            failures.extend({"phase": phase, "case": case, "evidence": result}
                            for case, result in results.items() if result["status"] != "passed")
        atomic_json(args.verify_report.with_name(args.verify_report.stem + ".rerun_failures.json"), {
            "format": FORMAT + "-FAILURES",
            "status": "incomplete" if failures else report["status"],
            "binding_sha256": spec_digest(binding),
            "failures": failures,
        })
        if failures:
            return 1
    print(f"M20 report, traces, and failure ledger verified ({report['status']})", flush=True)
    return 1 if report["status"] == "incomplete" else 0


if __name__ == "__main__":
    raise SystemExit(main())
