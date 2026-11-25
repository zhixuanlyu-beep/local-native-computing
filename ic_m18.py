"""Run and independently replay the M18 native cost experiments."""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from hashlib import file_digest as hash_file, sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
import traceback

from ic_coherent_feedback import read_json, spec_digest, write_json
from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m15 import BUDGET, cases, schedule_for
from ic_m15_evidence import LIBRARY, REPORT as M15_REPORT, SOURCES as M15_SOURCES
from ic_m15_runtime import PAIR
from ic_m16 import (
    REPORT as M16_REPORT,
    _native_terminal_reference,
    _validate_native_events,
    expected_observables,
    validate_native_trace,
)
from ic_primitive_port_verifier import RULES
from ic_research_artifacts import GraphSpec
from ic_result_controlled_library import load_control_library
from source_ic_coherent_compiler import CoherentICCompiler


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "results/m18_cost_experiments.json.gz"
TRACE = ROOT / "results/m18_replay_trace.json.gz"
FAILURES = ROOT / "results/m18_failures.json"
CHECKPOINT = ROOT / "results/m18_checkpoint"
FORMAT = "M18-NATIVE-COST-v1"
VARIANTS = ("direct-first", "prewired-code")
SMOKES = ("native-0-len1-fifo", "native-0-len3-fifo",
          "native-2-len3-fifo", "native-9-len3-fifo")
MAX_SECONDS = 8 * 60 * 60
METRICS = ("primitive_interactions", "total_symbolic_cells_allocated", "peak_live_cells")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def file_digest(path):
    with Path(path).open("rb") as stream:
        return hash_file(stream, "sha256").hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        write_json(temporary, value)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def identity():
    names = set(M15_SOURCES) | {"ic_m16.py", "ic_m18.py", "ic_m18_runtime.py"}
    return {"format": FORMAT, "matrix_sha256": spec_digest(cases()), "budget": BUDGET,
            "source": {name: file_digest(ROOT / name) for name in sorted(names)},
            "inputs": {path.name: file_digest(path) for path in (LIBRARY, M15_REPORT, M16_REPORT)}}


class DeadlineReached(Exception):
    pass


class ReplayTrace:
    """Check selected primitive pairs against archived batches as they execute."""

    def __init__(self, deadline, expected=None):
        self.deadline = deadline
        self.expected = expected
        self.steps = self.batch = 0
        self.digest = sha256()
        self.complete_digest = sha256()

    def record(self, pair):
        if self.steps % 1024 == 0 and monotonic() >= self.deadline:
            raise DeadlineReached(f"deadline reached after {self.steps} interactions")
        self.steps += 1
        if self.expected is None:
            return
        require(self.batch < len(self.expected), "replay exceeded the archived interaction count")
        data = PAIR.pack(*(int(cell[1:]) for cell in pair))
        self.digest.update(data)
        self.complete_digest.update(data)
        batch = self.expected[self.batch]
        if self.steps == batch["stop"]:
            require(self.digest.hexdigest() == batch["sha256"],
                    f"replay interaction batch differs at step {self.steps}")
            self.batch += 1
            self.digest = sha256()

    def finish(self):
        require(self.expected is not None and self.batch == len(self.expected),
                "replay did not exhaust the archived batches")
        return {"steps": self.steps, "pair_stream_sha256": self.complete_digest.hexdigest()}


def validate_record(case, record, compiler):
    """Check resource ledgers, native protocol, and independently built terminal."""
    require(record.get("status") == "passed" and record.get("same_complete_terminal") is True,
            f"native execution ended with {record.get('status')}")
    initial = record["initial_graph"]
    final = record["final_graph"]
    resources = record["resources"]
    for graph, key in ((initial, "initial_graph_sha256"), (final, "final_graph_sha256")):
        require(record[key] == spec_digest(graph), f"{key} differs from graph")
    interactions = resources["primitive_interactions"]
    rules = resources["rule_census"]
    widths = {"".join(pair): len(rule[0]) for pair, rule in RULES.items()}
    require(set(rules) == set(widths) and all(type(count) is int and count >= 0 for count in rules.values()),
            "invalid primitive rule census")
    allocated = sum(rules[rule] * width for rule, width in widths.items())
    initial_spec, final_spec = GraphSpec.from_dict(initial), GraphSpec.from_dict(final)
    start, end = resources["initial_cells"], resources["final_cells"]
    require(start == len(initial_spec.kinds) and end == len(final_spec.kinds)
            and sum(rules.values()) == interactions <= BUDGET["max_steps"]
            and allocated == resources["runtime_cells_allocated"]
            and start + allocated == resources["total_symbolic_cells_allocated"]
            and end == start + allocated - 2 * interactions
            and max(start, end) <= resources["peak_live_cells"] <= BUDGET["max_cells"]
            and resources["schedule"] == schedule_for(case).to_dict(),
            "resource evidence differs from the primitive graph, census, or budget")
    validate_native_trace(record["trace"], interactions)
    events = record["native_events"]
    expected = expected_observables(case)
    protocol = _validate_native_events(events, expected)
    require(events[-1]["step"] <= interactions and record["handoffs"] == protocol["handoffs"],
            "actual handoff values or order differ")
    advance = protocol["advanced"]
    require(set(record["stage_boundaries"]) == {str(index) for index in advance}
            and all(record["stage_boundaries"][str(index)]["step"] == event["step"]
                    for index, event in advance.items()), "stage advances differ from graph checkpoints")
    require(record["observables"] == {"results": expected,
            "termination_stage": next((index for index, result in enumerate(expected)
                                       if result and result[0] == "BR"), None)},
            "result sequence differs from independent recurrence")
    target = _native_terminal_reference(compiler, expected)
    terminal = final_spec.instantiate()
    require(resources["cyclic_wires"] == final_spec.cycles
            and record["terminal_reference_sha256"] == spec_digest(GraphSpec.from_net(target).to_dict())
            and port_graph_isomorphic(terminal, target),
            "complete terminal differs from independent result, library, cleanup, and completion graph")
    return [index for index, result in enumerate(expected) if result is None]


def _stable_record(record):
    omitted = {"host_seconds", "initial_graph", "final_graph"}
    return {key: value for key, value in record.items() if key not in omitted}


def _checkpoint_path(directory, phase, binding, case, variant):
    return Path(directory) / spec_digest(binding) / phase / variant / f"{case['name']}.json.gz"


def _worker(task):
    from ic_m18_runtime import build_dataflow, run_dataflow

    case, variant, phase, directory, binding, deadline, fresh, original = task
    path = _checkpoint_path(directory, phase, binding, case, variant)
    replay_sha = spec_digest(original) if original is not None else None
    header = {"case": case["name"], "variant": variant, "reference_sha256": replay_sha}
    if not fresh and path.is_file():
        saved = read_json(path)
        if saved.get("header") == header and saved.get("sha256") == spec_digest(saved.get("result")):
            return saved["result"]
    trace = ReplayTrace(deadline, original["trace"]["batches"] if original is not None else None)
    record = None
    try:
        if monotonic() >= deadline:
            raise DeadlineReached("deadline reached before graph construction")
        compiler = CoherentICCompiler()
        library = load_control_library(LIBRARY)
        built = build_dataflow(case["numbers"][0], case["length"], compiler=compiler,
                              library=library, variant=variant)
        if original is not None:
            require(spec_digest(GraphSpec.from_net(built.net).to_dict()) == original["initial_graph_sha256"],
                    "replay initial graph differs from the recorded graph")
        record = run_dataflow(built, schedule_for(case), compiler=compiler, budget=BUDGET, trace=trace)
        skipped = validate_record(case, record, compiler)
        if original is None:
            result = {"status": "passed", "record": _stable_record(record), "skipped_stages": skipped}
        else:
            stream = trace.finish()
            require(_stable_record(record) == original, "replay graph, protocol, or resource evidence differs")
            result = {"status": "passed", "replay": {**stream, "record_sha256": replay_sha,
                      "handoffs": record["handoffs"], "cleaned_stages": skipped}}
    except Exception as error:
        result = {"status": "deadline" if isinstance(error, DeadlineReached) else "failed",
                  "steps_observed": trace.steps, "error": str(error), "traceback": traceback.format_exc()}
        if record is not None:
            result["record"] = record
        atomic_json(path.with_name(path.name.replace(".json.gz", ".failure.json.gz")),
                    {"header": header, "sha256": spec_digest(result), "result": result})
        return result
    graphs = {} if original is not None else {
        key: record[key] for key in ("initial_graph", "final_graph")}
    atomic_json(path, {"header": header, "sha256": spec_digest(result), "result": result, "graphs": graphs})
    return result


def run_phase(phase, matrix, variants, *, args, binding, originals=None):
    deadline = monotonic() + args.seconds
    work = [(case, variant) for case in matrix for variant in variants
            if originals is None or (variant, case["name"]) in originals]
    results = {}
    tasks = iter(work)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        pending = {}

        def submit_next():
            task = next(tasks, None)
            if task is None:
                return
            case, variant = task
            key = (variant, case["name"])
            original = originals.get(key) if originals is not None else None
            future = pool.submit(_worker, (case, variant, phase, args.checkpoint, binding,
                                           deadline, args.fresh, original))
            pending[future] = key

        for _ in range(min(args.workers, len(work))):
            submit_next()
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                key = pending.pop(future)
                try:
                    result = future.result()
                except Exception as error:
                    result = {"status": "failed", "error": str(error), "traceback": traceback.format_exc()}
                results[key] = result
                print("M18", phase, *key, result["status"],
                      result.get("record", {}).get("resources", {}).get("primitive_interactions", ""),
                      result.get("error", ""), flush=True)
                if monotonic() < deadline:
                    submit_next()
    for case, variant in work:
        results.setdefault((variant, case["name"]), {"status": "deadline", "error": "case not started"})
    return results


def _baseline_row(row, *, native):
    resources = row["resources"] if "resources" in row else row
    return {**{metric: resources[metric] for metric in METRICS},
            "results": row["observables"]["results"] if "observables" in row else row["observed_results"],
            **({"terminal_reference_sha256": row["terminal_reference_sha256"],
                "handoff_values": [entry["value"] for entry in row["handoffs"]]} if native else {})}


def baselines():
    matrix = cases()
    frozen = read_json(M15_REPORT)
    require(frozen["status"] == "passed" and frozen["bindings"]["matrix"] == matrix,
            "M15 report does not bind the accepted matrix")
    native = {row["case"]["name"]: _baseline_row(row["record"], native=True) for row in frozen["cases"]}
    del frozen
    frozen = read_json(M16_REPORT)
    require(frozen["status"] == "passed" and frozen["bindings"]["matrix"] == matrix,
            "M16 report does not bind the accepted matrix")
    require({row["case"]: _baseline_row(row, native=True) for row in frozen["native"]} == native,
            "M15 and M16 do not agree on the accepted native baseline")
    host = {row["case"]: _baseline_row(row, native=False) for row in frozen["host"]}
    require(set(host) == set(native) == {case["name"] for case in matrix}, "baseline coverage differs")
    require(all(native[name]["results"] == row["results"] for name, row in host.items()),
            "native and host baseline results differ")
    return {"M15_native": native, "M16_host": host}


def _costs(rows):
    return {"primitive_interactions": sum(row["primitive_interactions"] for row in rows),
            "total_symbolic_cells_allocated": sum(row["total_symbolic_cells_allocated"] for row in rows),
            "peak_live_cells": max((row["peak_live_cells"] for row in rows), default=0)}


def _delta(actual, base):
    return {metric: actual[metric] - base[metric] for metric in METRICS}


def summarize(rows, references, variants):
    reference_totals = {name: _costs(list(data.values())) for name, data in references.items()}
    summaries = {}
    for variant in variants:
        selected = [row for row in rows if row["variant"] == variant]
        executed = [row for row in selected if row["execution"]["status"] == "passed"]
        verified = [row for row in executed if row.get("replay", {}).get("status") == "passed"]
        costs = _costs([row["execution"]["record"]["resources"] for row in executed])
        full = len(verified) == len(executed) == len(selected) == len(cases())
        deltas = {key: _delta(costs, total) for key, total in reference_totals.items()} if full else {}
        comparison = deltas.get("M15_native")
        eligible = (full and comparison["primitive_interactions"] < 0
                    and all(comparison[metric] <= 0 for metric in METRICS[1:]))
        summaries[variant] = {"executed": len(executed), "independently_replayed": len(verified),
                              "costs": costs, "deltas": deltas, "eligible": eligible}
    candidates = [variant for variant in variants if summaries[variant]["eligible"]]
    recommendation = min(candidates, key=lambda name: tuple(summaries[name]["costs"][key]
                                                           for key in METRICS), default=None)
    return {"baseline_costs": reference_totals, "variants": summaries, "recommendation": recommendation}


def _passed(results):
    return all(result["status"] == "passed" for result in results.values())


def _originals(results):
    return {key: value["record"] for key, value in results.items() if value["status"] == "passed"}


def _case_comparisons(case, record, references):
    return {name: _delta(record["resources"], rows[case["name"]])
            for name, rows in references.items()}


def _rows(matrix, variants, runs, replays, references):
    rows = []
    for case in matrix:
        for variant in variants:
            key = (variant, case["name"])
            execution = runs.get(key, {"status": "pending"})
            rows.append({"case": case, "variant": variant, "execution": execution,
                         "replay": replays.get(key, {"status": "pending"}),
                         "deltas": (_case_comparisons(case, execution["record"], references)
                                    if execution["status"] == "passed" else {})})
    return rows


def _trace(report):
    keys = ("initial_graph_sha256", "final_graph_sha256", "trace", "native_events", "handoffs", "stage_boundaries")
    return {"format": FORMAT + "-TRACE", "bindings_sha256": spec_digest(report["bindings"]),
            "report_sha256": spec_digest({key: value for key, value in report.items() if key != "trace_sha256"}),
            "cases": [{"case": row["case"]["name"], "variant": row["variant"],
                       **{key: row["execution"]["record"][key] for key in keys}, "replay": row["replay"]}
                      for row in report["cases"] if row["execution"]["status"] == "passed"]}


def _failures(smoke, runs, replays):
    return [{"phase": phase, "variant": key[0], "case": key[1], "evidence": result}
            for phase, rows in (("smoke", smoke), ("matrix", runs), ("replay", replays))
            for key, result in sorted(rows.items()) if result["status"] != "passed"]


def _validate_published_case(row, references):
    case, execution = row["case"], row["execution"]
    if execution["status"] != "passed":
        require(row["replay"]["status"] != "passed" and not row["deltas"],
                "an incomplete execution has accepted replay or comparisons")
        return
    reference = references["M15_native"][case["name"]]
    record = execution["record"]
    got = _baseline_row(record, native=True)
    for key in ("results", "terminal_reference_sha256", "handoff_values"):
        require(got[key] == reference[key], f"variant differs from M15 {key} for {case['name']}")
    events = _validate_native_events(record["native_events"], reference["results"])
    require(record["handoffs"] == events["handoffs"], "published handoffs differ from native events")
    steps = record["resources"]["primitive_interactions"]
    validate_native_trace(record["trace"], steps)
    require(record["native_events"][-1]["step"] <= steps, "published events outlast the primitive trace")
    skipped = [index for index, result in enumerate(reference["results"]) if result is None]
    require(execution["skipped_stages"] == skipped
            and row["deltas"] == _case_comparisons(case, record, references),
            "published skipped stage cleanup or costs differ")
    if row["replay"]["status"] == "passed":
        replay = row["replay"]["replay"]
        require(replay["record_sha256"] == spec_digest(record) and replay["steps"] == steps
                and replay["handoffs"] == record["handoffs"] and replay["cleaned_stages"] == skipped,
                "published replay differs from execution")


def verify_report(report, archive, binding, references):
    require(report["format"] == FORMAT and report["bindings"] == binding, "report bindings differ")
    variants = tuple(report["variants"])
    require(variants and all(variant in VARIANTS for variant in variants)
            and len(set(variants)) == len(variants), "invalid variant list")
    rows = report["cases"]
    require([(row["case"], row["variant"]) for row in rows] ==
            [(case, variant) for case in cases() for variant in variants], "report matrix coverage differs")
    for row in rows:
        _validate_published_case(row, references)
    require(report["summary"] == summarize(rows, references, variants), "reported totals or recommendation differ")
    require(archive == _trace(report) and report["trace_sha256"] == spec_digest(archive), "trace archive binding differs")


def _campaign(args, binding, variants):
    matrix = cases()
    smoke_cases = [next(case for case in matrix if case["name"] == name) for name in SMOKES]
    smoke = run_phase("smoke", smoke_cases, variants, args=args, binding=binding)
    if args.smoke:
        atomic_json(args.failures, {"format": FORMAT, "failures": _failures(smoke, {}, {})})
        return _passed(smoke)
    runs, replays = {}, {}
    accepted = tuple(variant for variant in variants
                     if all(smoke[(variant, name)]["status"] == "passed" for name in SMOKES))
    if accepted:
        runs = run_phase("matrix", matrix, accepted, args=args, binding=binding)
        originals = _originals(runs)
        replays = run_phase("replay", matrix, accepted, args=args, binding=binding, originals=originals)
    refs = baselines()
    rows = _rows(matrix, variants, runs, replays, refs)
    report = {"format": FORMAT, "bindings": binding, "variants": list(variants), "cases": rows,
              "fifo_smoke": [{"variant": key[0], "case": key[1], "status": result["status"]}
                             for key, result in sorted(smoke.items())],
              "summary": summarize(rows, refs, variants)}
    archive = _trace(report)
    report["trace_sha256"] = spec_digest(archive)
    failures = _failures(smoke, runs, replays)
    atomic_json(args.failures, {"format": FORMAT, "failures": failures})
    verify_report(report, archive, binding, refs)
    atomic_json(args.trace, archive)
    atomic_json(args.report, report)
    print(report["summary"], flush=True)
    return len(replays) == len(matrix) * len(variants) and not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true", help="run the four FIFO cases per variant")
    mode.add_argument("--matrix", action="store_true", help="run smoke, frozen matrix, and independent replay (default)")
    mode.add_argument("--verify-report", type=Path, help="validate a saved report and its trace archive")
    parser.add_argument("--rerun", action="store_true", help="rerun successful archived cases during verification")
    parser.add_argument("--variant", choices=VARIANTS, action="append")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seconds", type=float, default=MAX_SECONDS, help="wall-clock cap per phase, at most eight hours")
    parser.add_argument("--fresh", action="store_true", help="ignore successful checkpoints")
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--trace", type=Path, default=TRACE)
    parser.add_argument("--failures", type=Path, default=FAILURES)
    args = parser.parse_args()
    if args.workers < 1 or not 0 < args.seconds <= MAX_SECONDS:
        parser.error("workers must be positive and seconds must be in (0, 28800]")
    if args.rerun and args.verify_report is None:
        parser.error("--rerun requires --verify-report")
    binding = identity()
    if args.verify_report is None:
        return 0 if _campaign(args, binding, tuple(dict.fromkeys(args.variant or VARIANTS))) else 1
    report = read_json(args.verify_report)
    verify_report(report, read_json(args.trace), binding, baselines())
    if args.rerun:
        args.fresh = True
        originals = {(row["variant"], row["case"]["name"]): row["execution"]["record"]
                     for row in report["cases"] if row["execution"]["status"] == "passed"}
        results = run_phase("verify", cases(), report["variants"], args=args, binding=binding, originals=originals)
        if not _passed(results):
            return 1
    print("M18 report and trace verified", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
