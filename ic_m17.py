"""Run the attributed M17 profile over the frozen M15 native matrix."""

from __future__ import annotations

import argparse
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from copy import deepcopy
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
from time import monotonic, perf_counter
import traceback

from ic_coherent_feedback import read_json, spec_digest
from ic_m15 import BUDGET, cases, schedule_for
from ic_m15_evidence import LIBRARY, REPORT as M15_REPORT, SOURCES as M15_SOURCES, validate_case_record
from ic_m17_attribution import ACTIVATION, CLEANUP, CROSS, ORIGINS, PROGRAM, READOUT, profile_case
import ic_m15_runtime as runtime
from ic_result_controlled_library import load_control_library
from source_ic_coherent_compiler import CoherentICCompiler


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "results/m17_profile.json.gz"
TRACE = ROOT / "results/m17_profile_trace.json.gz"
FAILURES = ROOT / "results/m17_failures.json.gz"
CHECKPOINT = ROOT / "results/m17_profile_checkpoint"
HOST_REPORT = ROOT / "results/m16_end_to_end.json.gz"

FORMAT = "M17-NATIVE-COST-PROFILE-v1"
CASE_FORMAT = "M17-PROFILE-CASE-v1"
CHECKPOINT_FORMAT = "M17-PROFILE-CASE-v1"
TRACE_FORMAT = "M17-PROFILE-TRACE-v1"
FAILURES_FORMAT = "M17-PROFILE-FAILURES-v1"
MAX_SECONDS = 8 * 60 * 60
SOURCES = tuple(dict.fromkeys((
    "ic_m17.py", "ic_m17_attribution.py", "ic_m16.py", *M15_SOURCES,
)))
CATEGORY_SCOPE = {
    PROGRAM: "the literal compiler program source and its native code copies",
    ACTIVATION: "stage grant, suspension, decoder, and program fan-in",
    READOUT: "bounded result reader, result constructors, progress, and mirror",
    CLEANUP: "continuation packets, skip/menu path, stage advance, and finalization",
    CROSS: "primitive pairs whose two agents have different construction origins",
}
NATIVE_FIELDS = (
    "status", "observables", "same_complete_terminal",
    "initial_graph_sha256", "final_graph_sha256", "final_graph",
    "initial_graph", "terminal_reference_sha256", "native_events",
    "stage_boundaries", "handoffs", "initial_categories", "resources", "trace",
)
GROUPS = ("single_stage", "actual_sq_handoff", "br_cleanup")
GROUP_DEFINITIONS = {
    "single_stage": "case length equals 1",
    "actual_sq_handoff": "the native record has at least one actual handoff",
    "br_cleanup": "at least one stage has a skipped None result",
}
EXPECTED_GROUPS = {
    "all": {"cases": 54, "native": 34_635_123, "host": 27_681_252},
    "single_stage": {"cases": 18, "native": 8_413_347, "host": 6_839_562},
    "actual_sq_handoff": {"cases": 24, "native": 19_435_752, "host": 15_364_446},
    "br_cleanup": {"cases": 18, "native": 14_426_985, "host": 11_755_032},
}
EXPECTED_SQ_BR_OVERLAP = 6


def _require(value, message):
    if not value:
        raise ValueError(message)


def _file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    try:
        payload = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
        temporary.write_bytes(
            gzip.compress(payload, mtime=0) if path.suffix == ".gz" else payload)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def source_binding():
    rows = [{"path": name, "sha256": _file_sha256(ROOT / name)}
            for name in sorted(SOURCES)]
    return {"files": rows, "sha256": spec_digest(rows)}


def _normalized_library(library):
    provenance = deepcopy(library.provenance)
    provenance.pop("path", None)
    return provenance


def _canonical_identity(canonical_report):
    binding = canonical_report.get("trace_bindings")
    _require(isinstance(binding, dict), "M15 trace binding is absent")
    trace_path = ROOT / "results" / binding.get("path", "")
    _require(trace_path.is_file(), "M15 canonical trace is absent")
    return {
        "report": M15_REPORT.name,
        "sha256": _file_sha256(M15_REPORT),
        "trace": trace_path.name,
        "trace_sha256": _file_sha256(trace_path),
        "trace_metadata": binding.get("metadata"),
        "trace_summary": binding.get("summary"),
    }


def _host_identity():
    return {"report": HOST_REPORT.name, "sha256": _file_sha256(HOST_REPORT)}


def _bindings(library, canonical_report, host_report):
    matrix = cases()
    _require(canonical_report.get("bindings", {}).get("matrix") == matrix,
             "M15 canonical matrix differs")
    _require(host_report.get("bindings", {}).get("matrix") == matrix,
             "M16 host matrix differs")
    return {
        "matrix": matrix,
        "matrix_sha256": spec_digest(matrix),
        "source": source_binding(),
        "canonical": _canonical_identity(canonical_report),
        "host": _host_identity(),
        "library": _normalized_library(library),
        "budget": dict(BUDGET),
    }


class DeadlineReached(Exception):
    pass


class CanonicalTrace:
    """Check the live pair stream against the ordered M15 batch evidence."""

    def __init__(self, deadline, expected, summary):
        self.deadline = deadline
        self.expected = expected
        self.summary = summary
        self.steps = 0
        self.batch = 0
        self.digest = hashlib.sha256()
        self.complete_digest = hashlib.sha256()

    def record(self, pair):
        if self.steps % 1024 == 0 and monotonic() >= self.deadline:
            raise DeadlineReached(f"deadline reached after {self.steps} interactions")
        _require(self.steps < self.expected["interactions"],
                 "profile execution exceeded the canonical interaction count")
        raw = runtime.PAIR.pack(*(int(cell[1:]) for cell in pair))
        self.digest.update(raw)
        self.complete_digest.update(raw)
        self.steps += 1
        if self.batch < len(self.expected["batches"]):
            entry = self.expected["batches"][self.batch]
            if self.steps == entry["stop"]:
                _require(self.digest.hexdigest() == entry["sha256"],
                         f"profile pair batch differs at step {self.steps}")
                self.batch += 1
                self.digest = hashlib.sha256()

    def finish(self):
        _require(self.batch == len(self.expected["batches"]),
                 "profile did not exhaust the canonical pair batches")
        _require(self.steps == self.expected["interactions"],
                 "profile interaction count differs from the canonical trace")
        digest = self.complete_digest.hexdigest()
        _require(isinstance(self.summary, dict)
                 and self.summary.get("steps") == self.steps
                 and self.summary.get("sha256_of_pair_records") == digest,
                 "profile whole pair stream differs from the canonical trace")
        return digest


def _case_classes(case, native_record):
    return {
        "single_stage": case["length"] == 1,
        "actual_sq_handoff": bool(native_record.get("handoffs")),
        "br_cleanup": any(stage.get("expected_result") is None
                          for stage in native_record["stages"]),
    }


def _validate_profile(profile, resources):
    _require(isinstance(profile, dict)
             and set(profile) == {"categories", "cross_pairs"},
             "profile ledger fields differ")
    categories = profile["categories"]
    _require(set(categories) == set(ORIGINS) | {CROSS},
             "profile category set differs")
    fields = ("initial_cells", "final_cells", "primitive_interactions",
              "runtime_cells_allocated", "total_symbolic_cells_allocated")
    for origin, row in categories.items():
        _require(set(row) == set(fields), f"profile row fields differ for {origin}")
        _require(all(type(row[field]) is int and row[field] >= 0 for field in fields),
                 f"profile row has an invalid count for {origin}")
        _require(row["total_symbolic_cells_allocated"]
                 == row["initial_cells"] + row["runtime_cells_allocated"],
                 f"profile symbolic total differs for {origin}")
    for field in fields:
        _require(sum(row[field] for row in categories.values()) == resources[field],
                 f"profile categories do not partition {field}")
    pairs = profile["cross_pairs"]
    _require(isinstance(pairs, list), "profile cross-component pairs are absent")
    interactions = allocations = 0
    for pair in pairs:
        _require(isinstance(pair, dict)
                 and set(pair) == {"origins", "primitive_interactions",
                                   "runtime_cells_allocated"}
                 and isinstance(pair["origins"], list)
                 and len(pair["origins"]) == 2
                 and pair["origins"] == sorted(pair["origins"])
                 and set(pair["origins"]) <= set(ORIGINS)
                 and pair["origins"][0] != pair["origins"][1]
                 and type(pair["primitive_interactions"]) is int
                 and pair["primitive_interactions"] > 0
                 and type(pair["runtime_cells_allocated"]) is int
                 and pair["runtime_cells_allocated"] >= 0,
                 "profile cross-component pair is invalid")
        interactions += pair["primitive_interactions"]
        allocations += pair["runtime_cells_allocated"]
    cross = categories[CROSS]
    _require(interactions == cross["primitive_interactions"]
             and allocations == cross["runtime_cells_allocated"],
             "profile cross-component pairs do not partition the cross ledger")
    return True


def _validate_native_run(case, record, canonical, compiler, trace):
    expected = canonical["record"]
    validate_case_record(case, expected, compiler)
    _require(set(record) == set(NATIVE_FIELDS) | {"host_seconds", "profile"},
             f"profile native record fields differ for {case['name']}")
    # profile_case returns the primitive runtime record. Its wrapper-only
    # fields are retained from the independently validated M15 case record.
    for field in NATIVE_FIELDS:
        if field in ("final_graph", "initial_graph"):
            continue
        _require(record.get(field) == expected.get(field),
                 f"profile {field} differs from M15 for {case['name']}")
    _require(record.get("initial_graph") == expected.get("initial_graph")
             and record.get("final_graph") == expected.get("final_graph"),
             f"profile graphs differ from M15 for {case['name']}")
    _require(trace.finish() == expected["trace_summary"]["sha256_of_pair_records"],
             f"profile pair stream summary differs for {case['name']}")
    _validate_profile(record["profile"], record["resources"])
    return True


def _compact_case(case, record, canonical, profile, pair_stream_sha256, classes):
    reference = canonical["record"]
    return {
        "format": CASE_FORMAT,
        "case": case["name"],
        "matrix_case_sha256": spec_digest(case),
        "schedule": reference["resources"]["schedule"],
        "classes": classes,
        "status": "passed",
        "canonical_matches": {field: True for field in NATIVE_FIELDS},
        "graphs": {
            "initial_sha256": record["initial_graph_sha256"],
            "final_sha256": record["final_graph_sha256"],
            "terminal_reference_sha256": record["terminal_reference_sha256"],
        },
        "resources": deepcopy(record["resources"]),
        "trace": deepcopy(record["trace"]),
        "trace_summary": deepcopy(reference["trace_summary"]),
        "pair_stream_sha256": pair_stream_sha256,
        "native_events": deepcopy(record["native_events"]),
        "handoffs": deepcopy(record["handoffs"]),
        "stage_boundaries": deepcopy(record["stage_boundaries"]),
        "stages": deepcopy(reference["stages"]),
        "observables": deepcopy(reference["observables"]),
        "decoded_results": deepcopy(reference["decoded_results"]),
        "expected_results": deepcopy(reference["expected_results"]),
        "initial_categories": deepcopy(record["initial_categories"]),
        "budget": deepcopy(reference["budget"]),
        "terminal": reference["terminal"],
        "retained_reference": {
            "record_sha256": spec_digest(reference),
            "fields": ["schedule", "trace_summary", "stages", "observables",
                       "decoded_results", "expected_results", "initial_categories",
                       "budget", "terminal"],
        },
        "profile": deepcopy(profile),
    }


def _validate_compact(case, row, canonical, compiler):
    expected = canonical["record"]
    validate_case_record(case, expected, compiler)
    _require(row.get("format") == CASE_FORMAT
             and row.get("case") == case["name"]
             and row.get("matrix_case_sha256") == spec_digest(case)
             and row.get("schedule") == schedule_for(case).to_dict()
             and row.get("status") == "passed",
             f"profile checkpoint identity differs for {case['name']}")
    _require(row.get("canonical_matches")
             == {field: True for field in NATIVE_FIELDS},
             f"profile canonical match ledger differs for {case['name']}")
    _require(row.get("graphs") == {
        "initial_sha256": expected["initial_graph_sha256"],
        "final_sha256": expected["final_graph_sha256"],
        "terminal_reference_sha256": expected["terminal_reference_sha256"],
    }, f"profile graph digests differ for {case['name']}")
    for field in ("resources", "trace", "trace_summary", "native_events",
                  "handoffs", "stage_boundaries", "stages", "observables",
                  "decoded_results", "expected_results", "initial_categories",
                  "budget"):
        _require(row.get(field) == expected.get(field),
                 f"profile compact {field} differs for {case['name']}")
    _require(row.get("terminal") is True
             and row.get("pair_stream_sha256")
             == expected["trace_summary"]["sha256_of_pair_records"],
             f"profile terminal or pair stream differs for {case['name']}")
    _require(row.get("classes") == _case_classes(case, expected),
             f"profile case classes differ for {case['name']}")
    _require(row.get("retained_reference") == {
        "record_sha256": spec_digest(expected),
        "fields": ["schedule", "trace_summary", "stages", "observables",
                   "decoded_results", "expected_results", "initial_categories",
                   "budget", "terminal"],
    }, f"profile retained-reference binding differs for {case['name']}")
    _validate_profile(row.get("profile"), row["resources"])
    return True


def _checkpoint_path(directory, identity_sha256, case):
    return Path(directory) / identity_sha256 / (case["name"] + ".json.gz")


def _failure_path(checkpoint_path):
    checkpoint_path = Path(checkpoint_path)
    return checkpoint_path.with_name(checkpoint_path.name.replace(
        ".json.gz", ".failure.json.gz"))


def _worker(task):
    case, canonical, path, header, deadline, fresh = task
    path = Path(path)
    compiler = CoherentICCompiler()
    if not fresh and path.is_file():
        entry = read_json(path)
        _require(entry.get("format") == CHECKPOINT_FORMAT,
                 f"profile checkpoint format differs for {case['name']}")
        _require(entry.get("header") == header,
                 f"profile checkpoint header differs for {case['name']}")
        result = entry.get("result")
        _require(isinstance(result, dict)
                 and entry.get("result_sha256") == spec_digest(result),
                 f"profile checkpoint digest differs for {case['name']}")
        _validate_compact(case, result, canonical, compiler)
        return result, True
    trace = CanonicalTrace(deadline, canonical["record"]["trace"],
                           canonical["record"].get("trace_summary"))
    started = perf_counter()
    try:
        if monotonic() >= deadline:
            raise DeadlineReached("deadline reached before graph construction")
        library = load_control_library(LIBRARY)
        record, profile = profile_case(
            case["numbers"][0], case["length"], schedule_for(case),
            compiler=compiler, library=library, budget=BUDGET, trace=trace)
        record["profile"] = profile
        _validate_native_run(case, record, canonical, compiler, trace)
        classes = _case_classes(case, canonical["record"])
        result = _compact_case(case, record, canonical, profile,
                               trace.complete_digest.hexdigest(), classes)
        result["wall_seconds"] = perf_counter() - started
        _validate_compact(case, result, canonical, compiler)
        _atomic(path, {
            "format": CHECKPOINT_FORMAT,
            "header": header,
            "result_sha256": spec_digest(result),
            "result": result,
        })
        _failure_path(path).unlink(missing_ok=True)
        return result, False
    except DeadlineReached as error:
        result = {
            "case": case["name"], "status": "deadline",
            "steps_observed": trace.steps, "error": str(error),
            "wall_seconds": perf_counter() - started,
        }
        _atomic(_failure_path(path), {
            "format": CHECKPOINT_FORMAT, "header": header,
            "result_sha256": spec_digest(result), "result": result,
        })
        return result, False
    except Exception as error:
        result = {
            "case": case["name"], "status": "failed",
            "steps_observed": trace.steps, "error": str(error),
            "traceback": traceback.format_exc(),
            "wall_seconds": perf_counter() - started,
        }
        _atomic(_failure_path(path), {
            "format": CHECKPOINT_FORMAT, "header": header,
            "result_sha256": spec_digest(result), "result": result,
        })
        return result, False


def _run_phase(matrix, canonical_by_name, *, checkpoint, identity_sha256,
               deadline, workers, fresh):
    results, counts = {}, {"resumed": 0, "new": 0}
    tasks = iter(matrix)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        pending = {}

        def submit_next():
            case = next(tasks, None)
            if case is None:
                return
            canonical = canonical_by_name[case["name"]]
            path = _checkpoint_path(checkpoint, identity_sha256, case)
            header = {
                "case": case["name"],
                "matrix_case_sha256": spec_digest(case),
                "canonical_record_sha256": spec_digest(canonical["record"]),
                "identity_sha256": identity_sha256,
            }
            pending[pool.submit(_worker, (
                case, canonical, path, header, deadline, fresh))] = case["name"]

        for _ in range(min(workers, len(matrix))):
            submit_next()
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                name = pending.pop(future)
                try:
                    result, reused = future.result()
                except Exception as error:
                    result, reused = {
                        "case": name, "status": "failed",
                        "error": str(error), "traceback": traceback.format_exc(),
                    }, False
                results[name] = result
                counts["resumed" if reused else "new"] += 1
                print("M17", name, result["status"],
                      result.get("resources", {}).get("primitive_interactions", ""),
                      "resumed" if reused else "new",
                      result.get("error", ""), flush=True)
                if monotonic() < deadline:
                    submit_next()
    for case in matrix:
        results.setdefault(case["name"], {
            "case": case["name"], "status": "deadline",
            "error": "case not started before the phase deadline",
        })
    return results, counts


def _empty_category_totals():
    return {origin: {
        "initial_cells": 0, "final_cells": 0,
        "primitive_interactions": 0, "runtime_cells_allocated": 0,
        "total_symbolic_cells_allocated": 0,
    } for origin in (*ORIGINS, CROSS)}


def _aggregate(rows):
    categories = _empty_category_totals()
    cross = {}
    resources = {
        "initial_cells": 0, "final_cells": 0,
        "primitive_interactions": 0, "runtime_cells_allocated": 0,
        "total_symbolic_cells_allocated": 0, "peak_live_cells": 0,
    }
    handoffs = activated = skipped = 0
    for row in rows:
        for origin, values in row["profile"]["categories"].items():
            for field, value in values.items():
                categories[origin][field] += value
        for pair in row["profile"]["cross_pairs"]:
            key = tuple(pair["origins"])
            total = cross.setdefault(key, {
                "primitive_interactions": 0, "runtime_cells_allocated": 0,
            })
            total["primitive_interactions"] += pair["primitive_interactions"]
            total["runtime_cells_allocated"] += pair["runtime_cells_allocated"]
        case_resources = row["resources"]
        for field in ("initial_cells", "final_cells", "primitive_interactions",
                      "runtime_cells_allocated", "total_symbolic_cells_allocated"):
            resources[field] += case_resources[field]
        resources["peak_live_cells"] = max(
            resources["peak_live_cells"], case_resources["peak_live_cells"])
        handoffs += len(row["handoffs"])
        activated += sum(stage["activation_step"] is not None
                         for stage in row["stages"])
        skipped += sum(stage["status"] == "skipped" for stage in row["stages"])
    return {
        "cases": len(rows), "resources": resources, "categories": categories,
        "cross_pairs": [
            {"origins": list(origins), **values}
            for origins, values in sorted(cross.items())
        ],
        "handoffs": handoffs, "activated_stages": activated,
        "skipped_stages": skipped,
    }


def _aggregates(rows):
    result = {"all": _aggregate(rows)}
    for group in GROUPS:
        result[group] = _aggregate([row for row in rows if row["classes"][group]])
    return result


def _host_costs(rows):
    return {
        "primitive_interactions": sum(row["primitive_interactions"] for row in rows),
        "total_symbolic_cells_allocated": sum(
            row["total_symbolic_cells_allocated"] for row in rows),
        "peak_live_cells": max((row["peak_live_cells"] for row in rows), default=0),
    }


def _host_comparison(rows, host_by_name):
    groups = {}
    for group in (*GROUPS, "all"):
        selected = ([row for row in rows if row["classes"][group]]
                    if group != "all" else rows)
        native = _aggregate(selected)["resources"]
        host = _host_costs([host_by_name[row["case"]] for row in selected])
        groups[group] = {
            "cases": len(selected),
            "m15_native": {
                "primitive_interactions": native["primitive_interactions"],
                "total_symbolic_cells_allocated":
                    native["total_symbolic_cells_allocated"],
                "peak_live_cells": native["peak_live_cells"],
            },
            "m16_host": host,
            "native_excess": {
                "primitive_interactions": native["primitive_interactions"]
                                          - host["primitive_interactions"],
                "total_symbolic_cells_allocated":
                    native["total_symbolic_cells_allocated"]
                    - host["total_symbolic_cells_allocated"],
                "peak_live_cells": native["peak_live_cells"]
                                   - host["peak_live_cells"],
            },
        }
    overlap = sum(row["classes"]["actual_sq_handoff"]
                  and row["classes"]["br_cleanup"] for row in rows)
    _require(overlap == EXPECTED_SQ_BR_OVERLAP,
             "M17 SQ/BR overlap differs from the frozen baseline")
    for group, expected in EXPECTED_GROUPS.items():
        _require(groups[group]["cases"] == expected["cases"],
                 f"M17 {group} case count differs")
        _require(groups[group]["m15_native"]["primitive_interactions"]
                 == expected["native"], f"M17 {group} native interactions differ")
        _require(groups[group]["m16_host"]["primitive_interactions"]
                 == expected["host"], f"M17 {group} host interactions differ")
    return {
        "definitions": GROUP_DEFINITIONS,
        "groups": groups,
        "actual_sq_handoff_and_br_cleanup_overlap": overlap,
    }


def _baseline_maps(canonical_report, host_report):
    matrix = cases()
    _require(canonical_report.get("format") == "M15-NATIVE-DATAFLOW-v1"
             and canonical_report.get("status") == "passed",
             "M15 canonical report is not accepted")
    _require(host_report.get("status") == "passed",
             "M16 host report is not accepted")
    canonical_by_name = {
        row["case"]["name"]: row for row in canonical_report.get("cases", [])}
    host_by_name = {row["case"]: row for row in host_report.get("host", [])}
    native_by_name = {row["case"]: row for row in host_report.get("native", [])}
    names = {case["name"] for case in matrix}
    _require(set(canonical_by_name) == set(host_by_name) == set(native_by_name) == names,
             "M15 or M16 baseline coverage differs")
    for case in matrix:
        canonical = canonical_by_name[case["name"]]["record"]
        native = native_by_name[case["name"]]
        for field in ("primitive_interactions", "initial_cells",
                      "runtime_cells_allocated", "total_symbolic_cells_allocated",
                      "peak_live_cells"):
            _require(native[field] == canonical["resources"][field],
                     f"M15 and M16 native {field} differ for {case['name']}")
        _require(native.get("observed_results") == canonical["observables"]["results"]
                 and host_by_name[case["name"]].get("observed_results")
                 == canonical["observables"]["results"],
                 f"M15, M16 native, and M16 host results differ for {case['name']}")
    return canonical_by_name, host_by_name


def _report_core(report):
    return {key: value for key, value in report.items() if key != "trace_bindings"}


def _profile_trace(report):
    _require(report.get("format") == FORMAT and report.get("status") == "passed",
             "profile trace requires an accepted M17 report")
    return {
        "format": TRACE_FORMAT,
        "bindings_sha256": spec_digest(report["bindings"]),
        "report_sha256": spec_digest(_report_core(report)),
        "cases": [{
            "case": row["case"],
            "matrix_case_sha256": row["matrix_case_sha256"],
            "schedule": row["schedule"], "classes": row["classes"],
            "graphs": row["graphs"], "resources": row["resources"],
            "trace": row["trace"], "trace_summary": row["trace_summary"],
            "pair_stream_sha256": row["pair_stream_sha256"],
            "native_events": row["native_events"], "handoffs": row["handoffs"],
            "stage_boundaries": row["stage_boundaries"], "stages": row["stages"],
            "observables": row["observables"],
            "decoded_results": row["decoded_results"],
            "expected_results": row["expected_results"], "profile": row["profile"],
        } for row in report["cases"]],
        "scope": ("ordered M15 pair batches checked during execution, full resource "
                  "and native-event equality, and attributed component ledgers"),
    }


def _build_report(bindings, results, host_by_name, counts):
    rows = [results[case["name"]] for case in bindings["matrix"]]
    return {
        "format": FORMAT, "bindings": bindings,
        "categories": [{"name": name, "scope": CATEGORY_SCOPE[name]}
                       for name in (*ORIGINS, CROSS)],
        "cases": rows, "counts": counts, "aggregates": _aggregates(rows),
        "baseline_comparison": _host_comparison(rows, host_by_name),
        "scope": ("complete frozen M15 54-case matrix on its original schedules; "
                  "initial construction origins and inherited runtime cell lineages"),
        "status": "passed",
    }


def _failures(results):
    return [{"case": name, "evidence": result}
            for name, result in sorted(results.items())
            if result.get("status") != "passed"]


def build_archive(*, workers=4, seconds=MAX_SECONDS, checkpoint=CHECKPOINT,
                  report_path=REPORT, trace_path=TRACE, failures_path=FAILURES,
                  fresh=False):
    library = load_control_library(LIBRARY)
    canonical_report = read_json(M15_REPORT)
    host_report = read_json(HOST_REPORT)
    canonical_by_name, host_by_name = _baseline_maps(canonical_report, host_report)
    bindings = _bindings(library, canonical_report, host_report)
    identity_sha256 = spec_digest({"format": CHECKPOINT_FORMAT, "bindings": bindings})
    deadline = monotonic() + seconds
    results, run_counts = _run_phase(
        bindings["matrix"], canonical_by_name, checkpoint=checkpoint,
        identity_sha256=identity_sha256, deadline=deadline,
        workers=workers, fresh=fresh)
    failures = _failures(results)
    if failures:
        _atomic(failures_path, {
            "format": FAILURES_FORMAT,
            "bindings_sha256": spec_digest(bindings), "failures": failures,
        })
        return None, results, failures
    counts = {
        "cases": len(results), "resumed": run_counts["resumed"],
        "new": run_counts["new"],
        "passed": sum(result["status"] == "passed" for result in results.values()),
    }
    report = _build_report(bindings, results, host_by_name, counts)
    trace = _profile_trace(report)
    report["trace_bindings"] = {
        "path": Path(trace_path).name, "sha256": spec_digest(trace),
    }
    verify_report(report, trace)
    _atomic(trace_path, trace)
    _atomic(report_path, report)
    _atomic(failures_path, {
        "format": FAILURES_FORMAT,
        "bindings_sha256": spec_digest(bindings), "failures": [],
    })
    return report, results, []


def verify_report(report, trace=None):
    _require(report.get("format") == FORMAT
             and report.get("status") == "passed",
             "M17 report is not accepted")
    library = load_control_library(LIBRARY)
    canonical_report = read_json(M15_REPORT)
    host_report = read_json(HOST_REPORT)
    canonical_by_name, host_by_name = _baseline_maps(canonical_report, host_report)
    bindings = _bindings(library, canonical_report, host_report)
    _require(report.get("bindings") == bindings,
             "M17 report bindings differ from current inputs and sources")
    matrix = bindings["matrix"]
    rows = report.get("cases")
    _require(isinstance(rows, list) and len(rows) == len(matrix),
             "M17 report omits a frozen case")
    _require([row.get("case") for row in rows] == [case["name"] for case in matrix],
             "M17 report case order differs")
    compiler = CoherentICCompiler()
    for case, row in zip(matrix, rows):
        _validate_compact(case, row, canonical_by_name[case["name"]], compiler)
    _require(report.get("aggregates") == _aggregates(rows),
             "M17 native aggregates differ")
    _require(report.get("baseline_comparison")
             == _host_comparison(rows, host_by_name),
             "M17 host comparison differs")
    counts = report.get("counts")
    _require(isinstance(counts, dict)
             and counts.get("cases") == len(matrix)
             and counts.get("passed") == len(matrix)
             and type(counts.get("resumed")) is int
             and type(counts.get("new")) is int
             and counts["resumed"] >= 0 and counts["new"] >= 0
             and counts["resumed"] + counts["new"] == len(matrix),
             "M17 run counts differ")
    if trace is not None:
        _require(trace.get("format") == TRACE_FORMAT,
                 "unknown M17 profile trace format")
        _require(trace.get("bindings_sha256") == spec_digest(bindings),
                 "M17 profile trace bindings differ")
        _require(trace.get("report_sha256")
                 == spec_digest(_report_core(report)),
                 "M17 profile trace report digest differs")
        _require(trace.get("cases") == _profile_trace(report)["cases"],
                 "M17 profile trace cases differ")
        _require(report.get("trace_bindings", {}).get("sha256")
                 == spec_digest(trace),
                 "M17 report profile trace binding differs")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", action="store_true",
                        help="run the complete attributed M15 matrix")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seconds", type=float, default=MAX_SECONDS,
                        help="wall-clock cap for this phase, at most eight hours")
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--trace", type=Path, default=TRACE)
    parser.add_argument("--failures", type=Path, default=FAILURES)
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--verify-report", type=Path)
    parser.add_argument("--verify-trace", type=Path)
    args = parser.parse_args()
    if args.workers < 1 or not 0 < args.seconds <= MAX_SECONDS:
        parser.error("workers must be positive and seconds must be in (0, 28800]")
    if args.verify_trace is not None and args.verify_report is None:
        parser.error("--verify-trace requires --verify-report")
    if args.verify_report is not None:
        trace_path = args.verify_trace or args.trace
        count = verify_report(read_json(args.verify_report), read_json(trace_path))
        print("PASS: M17 attributed native matrix", count, "cases")
        return 0
    report, results, failures = build_archive(
        workers=args.workers, seconds=args.seconds, checkpoint=args.checkpoint,
        report_path=args.report, trace_path=args.trace,
        failures_path=args.failures, fresh=args.fresh)
    if failures:
        print(json.dumps({
            "status": "not-accepted",
            "passed": sum(result.get("status") == "passed"
                          for result in results.values()),
            "failed": len(failures), "failures": str(args.failures),
        }, sort_keys=True))
        return 1
    print(json.dumps({
        "status": report["status"], **report["counts"],
        "report": str(args.report), "trace": str(args.trace),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

