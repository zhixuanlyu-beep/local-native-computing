"""Measure and independently replay the four M19 single-stage comparisons."""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from time import monotonic
import traceback

from ic_coherent_feedback import read_json, spec_digest
from ic_m15 import BUDGET, cases
from ic_m15_evidence import LIBRARY, SOURCES as M15_SOURCES
from ic_m16 import (
    BatchedInteractionDigest,
    HOST_SOURCES,
    HOST_REPORT as M16_HOST_REPORT,
    TRACE_ARCHIVE as M16_TRACE,
    validate_interaction_digest,
)
from ic_m18 import (
    DeadlineReached,
    MAX_SECONDS,
    REPORT as M18_REPORT,
    TRACE as M18_TRACE,
    atomic_json,
    file_digest,
    require,
)


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "results/m19_single_stage_cost.json.gz"
TRACE = ROOT / "results/m19_replay_trace.json.gz"
FAILURES = ROOT / "results/m19_failures.json"
SMOKE_REPORT = ROOT / "results/m19_smoke.json.gz"
SMOKE_TRACE = ROOT / "results/m19_smoke_trace.json.gz"
SMOKE_FAILURES = ROOT / "results/m19_smoke_failures.json"
VERIFY_FAILURES = ROOT / "results/m19_verify_failures.json"
CHECKPOINT = ROOT / "results/m19_checkpoint"
FORMAT = "M19-SINGLE-STAGE-COST-v1"
VARIANTS = ("A", "B", "C", "D")
MATRIX = tuple(case for case in cases() if case["length"] == 1)
SMOKES = tuple(case for case in MATRIX
               if case["strategy"] == "fifo" and case["numbers"][0] in (0, 2, 9))
SOURCES = set(M15_SOURCES) | set(HOST_SOURCES) | {
    "ic_m18.py", "ic_m18_runtime.py", "ic_m19.py", "ic_m19_runtime.py", "ic_m19_evidence.py",
}
INPUTS = (LIBRARY, ROOT / "lafont_15_rules_phi_psi_split.json",
          M16_HOST_REPORT, M16_TRACE, M18_REPORT, M18_TRACE)


def identity(seconds):
    return {
        "source": {name: file_digest(ROOT / name) for name in sorted(SOURCES)},
        "inputs": {path.name: file_digest(path) for path in INPUTS},
        "budget": {**BUDGET, "phase_seconds": float(seconds)},
        "matrix": list(MATRIX),
        "smoke": list(SMOKES),
        "variants": list(VARIANTS),
        "format": FORMAT,
    }


class CampaignTrace(BatchedInteractionDigest):
    """Record deterministic batches and check the replay as it progresses."""

    def __init__(self, deadline, expected):
        super().__init__()
        self.deadline = deadline
        self.expected = expected

    def check_deadline(self):
        if monotonic() >= self.deadline:
            raise DeadlineReached(f"phase deadline reached after {self.steps} interactions")

    def record(self, pair):
        if self.steps % 1024 == 0:
            self.check_deadline()
        super().record(pair)

    def _close_batch(self):
        super()._close_batch()
        if self.expected is not None:
            index = len(self.batches) - 1
            expected_batches = self.expected["batches"]
            require(index < len(expected_batches) and self.batches[index] == expected_batches[index],
                    f"replay interaction batch differs at step {self.steps}")

    def snapshot(self):
        self.expected = None
        return super().finish()

    def finish(self):
        self.check_deadline()
        trace = super().finish()
        require(self.expected is None or trace == self.expected,
                "replay pair stream differs from execution")
        return trace


def _job_path(directory, binding, phase, case, variant):
    return Path(directory) / binding / phase / variant / f"{case['name']}.json.gz"


def _stable_record(record):
    return {key: value for key, value in record.items()
            if key not in {"initial_graph", "construction_seconds", "host_seconds"}}


def _proof(record):
    trace = record["trace"]
    return {"status": "passed", "record_sha256": spec_digest(record),
            "steps": trace["steps"], "pair_stream_sha256": trace["record_stream_sha256"]}


def _write_job(path, header, result):
    atomic_json(path, {"header": header, "result_sha256": spec_digest(result), "result": result})


def _failure_path(path):
    return path.with_name(path.name.replace(".json.gz", ".failure.json.gz"))


def _worker(task):
    from ic_m19_runtime import run_case

    case, variant, path, header, deadline, fresh, original = task
    if not fresh and path.is_file():
        try:
            saved = read_json(path)
            result = saved["result"]
            if (saved["header"] == header and result["status"] == "passed"
                    and saved["result_sha256"] == spec_digest(result)):
                return result
        except (KeyError, OSError, TypeError, ValueError):
            pass

    trace = CampaignTrace(deadline, original["trace"] if original is not None else None)
    record = None
    try:
        trace.check_deadline()
        record = run_case(case, variant, trace=trace, budget=BUDGET)
        trace.check_deadline()
        if record["status"] != "passed":
            result = {"status": record["status"], "record": record}
        else:
            compact = _stable_record(record)
            validate_interaction_digest(compact["trace"], steps=compact["resources"]["primitive_interactions"])
            if original is None:
                result = {"status": "passed", "record": compact}
            else:
                require(compact == original, "replay graph, resources, or result differs from execution")
                result = _proof(original)
    except Exception as error:
        result = {"status": "deadline" if isinstance(error, DeadlineReached) else "failed",
                  "error": str(error), "traceback": traceback.format_exc()}
        if record is not None:
            result["record"] = record
        result["steps_observed"] = trace.steps
        result["partial_trace"] = trace.snapshot()

    target = path if result["status"] == "passed" else _failure_path(path)
    _write_job(target, header, result)
    return result


def run_phase(phase, matrix, *, args, binding, references, originals=None):
    from ic_m19_evidence import validate_record

    deadline = monotonic() + args.seconds
    work = [(case, variant) for case in matrix for variant in VARIANTS
            if originals is None or (case["name"], variant) in originals]
    binding_sha = spec_digest(binding)
    results = {}
    tasks = iter(work)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = {}

        def submit_next():
            if monotonic() >= deadline:
                return
            task = next(tasks, None)
            if task is None:
                return
            case, variant = task
            key = (case["name"], variant)
            original = originals[key] if originals is not None else None
            header = {"binding_sha256": binding_sha, "phase": phase, "case": case, "variant": variant,
                      "reference_sha256": spec_digest(original) if original is not None else None}
            path = _job_path(args.checkpoint, binding_sha, phase, case, variant)
            try:
                future = pool.submit(_worker, (case, variant, path, header, deadline, args.fresh, original))
            except BrokenProcessPool as error:
                failures = {"status": "failed", "error": f"worker pool stopped before case start: {error}"}
                results[key] = failures
                for skipped_case, skipped_variant in tasks:
                    results[(skipped_case["name"], skipped_variant)] = failures
                return
            pending[future] = (case, variant, path, header)

        for _ in range(min(args.workers, len(work))):
            submit_next()
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                case, variant, path, header = pending.pop(future)
                key = (case["name"], variant)
                result = None
                try:
                    result = future.result()
                    if result["status"] == "passed":
                        if originals is None:
                            validate_record(case, variant, result["record"], references)
                        else:
                            require(result == _proof(originals[key]), "checkpoint replay proof differs")
                except Exception as error:
                    result = {"status": "failed", "error": str(error), "traceback": traceback.format_exc(),
                              "execution_evidence": result}
                    _write_job(_failure_path(path), header, result)
                results[key] = result
                steps = result.get("record", {}).get("resources", {}).get("primitive_interactions",
                                                                        result.get("steps", ""))
                print("M19", phase, *key, result["status"], steps, result.get("error", ""), flush=True)
                submit_next()
    for case, variant in work:
        results.setdefault((case["name"], variant), {"status": "deadline", "error": "case not started"})
    return results


def _rows(matrix, runs, replays):
    return [{"case": case, "variant": variant,
             "execution": runs.get((case["name"], variant), {"status": "pending"}),
             "replay": replays.get((case["name"], variant), {"status": "pending"})}
            for case in matrix for variant in VARIANTS]


def _originals(rows):
    return {(row["case"]["name"], row["variant"]): row["execution"]["record"]
            for row in rows if row["execution"]["status"] == "passed"}


def _all_passed(results):
    return all(result["status"] == "passed" for result in results.values())


def _complete(mode, smoke, rows):
    return (all(row["execution"]["status"] == "passed" for row in smoke)
            and (mode == "smoke" or all(row["execution"]["status"] == row["replay"]["status"] == "passed"
                                       for row in rows)))


def _trace(report):
    rows = report["smoke"] if report["mode"] == "smoke" else report["cases"]
    keys = ("initial_graph_sha256", "final_graph_sha256", "trace")
    return {"format": FORMAT + "-TRACE",
            "report_sha256": spec_digest({key: value for key, value in report.items() if key != "trace_sha256"}),
            "cases": [{"case": row["case"]["name"], "variant": row["variant"],
                       **{key: row["execution"]["record"][key] for key in keys}, "replay": row["replay"]}
                      for row in rows if row["execution"]["status"] == "passed"]}


def _failures(report):
    failures = []
    phases = [("smoke", "execution", report["smoke"])]
    if report["mode"] == "matrix":
        phases += [("matrix", "execution", report["cases"]), ("replay", "replay", report["cases"])]
    for phase, key, rows in phases:
        for row in rows:
            result = row[key]
            if result["status"] != "passed":
                failures.append({"phase": phase, "case": row["case"]["name"], "variant": row["variant"],
                                 "evidence": result})
    return {"format": FORMAT + "-FAILURES", "status": report["status"],
            "bindings_sha256": spec_digest(report["bindings"]), "failures": failures}


def _case_keys(rows):
    return [(row["case"], row["variant"]) for row in rows]


def verify_report(report, archive, binding, references):
    from ic_m19_evidence import comparisons, summarize, validate_record

    mode = report["mode"]
    require(report["format"] == FORMAT and report["bindings"] == binding and mode in ("smoke", "matrix"),
            "report source, inputs, or experiment configuration differs")
    smoke, rows = report["smoke"], report["cases"]
    require(_case_keys(smoke) == _case_keys(_rows(SMOKES, {}, {}))
            and _case_keys(rows) == _case_keys(_rows(MATRIX if mode == "matrix" else (), {}, {})),
            "report case or variant coverage differs")
    for row in smoke + rows:
        execution, replay = row["execution"], row["replay"]
        if execution["status"] == "passed":
            record = execution["record"]
            validate_interaction_digest(record["trace"], steps=record["resources"]["primitive_interactions"])
            validate_record(row["case"], row["variant"], record, references)
        if replay["status"] == "passed":
            require(execution["status"] == "passed" and replay == _proof(execution["record"]),
                    "published replay proof differs from execution")
    require(all(row["replay"]["status"] == "pending" for row in smoke), "unexpected smoke replay evidence")
    require(report["status"] == ("passed" if _complete(mode, smoke, rows) else "incomplete"),
            "campaign status differs from verification coverage")
    measured = rows if mode == "matrix" else smoke
    require(report["comparisons"] == comparisons(measured, references)
            and report["summary"] == summarize(measured, references), "reported differences or totals differ")
    require(archive == _trace(report) and report["trace_sha256"] == spec_digest(archive),
            "compact trace binding differs")


def _campaign(args, binding, references):
    from ic_m19_evidence import comparisons, summarize

    mode = "smoke" if args.smoke else "matrix"
    smoke = run_phase("smoke", SMOKES, args=args, binding=binding, references=references)
    runs, replays = {}, {}
    if mode == "matrix" and _all_passed(smoke):
        runs = run_phase("matrix", MATRIX, args=args, binding=binding, references=references)
        replays = run_phase("replay", MATRIX, args=args, binding=binding, references=references,
                            originals=_originals(_rows(MATRIX, runs, {})))
    smoke_rows = _rows(SMOKES, smoke, {})
    rows = _rows(MATRIX, runs, replays) if mode == "matrix" else []
    measured = rows if mode == "matrix" else smoke_rows
    status = "passed" if _complete(mode, smoke_rows, rows) else "incomplete"
    report = {"format": FORMAT, "mode": mode, "status": status, "bindings": binding,
              "smoke": smoke_rows, "cases": rows, "comparisons": comparisons(measured, references),
              "summary": summarize(measured, references)}
    trace = _trace(report)
    report["trace_sha256"] = spec_digest(trace)
    atomic_json(args.failures, _failures(report))
    verify_report(report, trace, binding, references)
    atomic_json(args.trace, trace)
    atomic_json(args.report, report)
    print(f"M19 {mode} {status}. Evidence written to {args.report}", flush=True)
    return status == "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true", help="run the three FIFO smoke cases for all four groups")
    mode.add_argument("--matrix", action="store_true", help="run smoke, frozen matrix, and independent replay (default)")
    mode.add_argument("--verify-report", nargs="?", const=REPORT, type=Path,
                      help="verify a saved report and trace (default: the matrix report)")
    parser.add_argument("--rerun", action="store_true", help="rebuild and replay the report's executions")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seconds", type=float, default=MAX_SECONDS, help="wall-clock cap per phase, at most eight hours")
    parser.add_argument("--fresh", action="store_true", help="ignore successful checkpoints")
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--failures", type=Path)
    args = parser.parse_args()
    if args.workers < 1 or not 0 < args.seconds <= MAX_SECONDS:
        parser.error("workers must be positive and seconds must be in (0, 28800]")
    if args.rerun and args.verify_report is None:
        parser.error("--rerun requires --verify-report")

    from ic_m19_evidence import load_references

    references = load_references()
    if args.verify_report is None:
        args.report = args.report or (SMOKE_REPORT if args.smoke else REPORT)
        args.trace = args.trace or (SMOKE_TRACE if args.smoke else TRACE)
        args.failures = args.failures or (SMOKE_FAILURES if args.smoke else FAILURES)
        return 0 if _campaign(args, identity(args.seconds), references) else 1

    report = read_json(args.verify_report)
    seconds = report["bindings"]["budget"]["phase_seconds"]
    require(type(seconds) in (int, float) and 0 < seconds <= MAX_SECONDS, "invalid archived phase budget")
    binding = identity(seconds)
    smoke = report["mode"] == "smoke"
    verify_report(report, read_json(args.trace or (SMOKE_TRACE if smoke else TRACE)), binding, references)
    if args.rerun:
        args.fresh = True
        args.seconds = min(args.seconds, seconds)
        results = run_phase("verify", SMOKES if smoke else MATRIX, args=args, binding=binding,
                            references=references, originals=_originals(report["smoke"] if smoke else report["cases"]))
        if not _all_passed(results):
            atomic_json(args.failures or VERIFY_FAILURES, {
                "format": FORMAT + "-FAILURES", "status": "incomplete",
                "bindings_sha256": spec_digest(binding),
                "failures": [{"phase": "verify", "case": key[0], "variant": key[1], "evidence": result}
                             for key, result in results.items() if result["status"] != "passed"],
            })
            return 1
    print(f"M19 report and trace verified ({report['status']})", flush=True)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
