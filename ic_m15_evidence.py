"""Durable M15 native matrix evidence and independent replay verification."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import gzip
import json
import os
import secrets
import time
from pathlib import Path

from ic_coherent_feedback import read_json, spec_digest, write_json
from ic_coherent_output_decoder import port_graph_isomorphic
from ic_m15 import (
    BUDGET,
    FORMAT,
    build_case,
    cases,
    expected_sequence,
    run_case,
    schedule_for,
)
from ic_m15_runtime import audit_events, terminal_reference
from ic_primitive_port_verifier import RULES
from ic_research_artifacts import GraphSpec
from ic_result_controlled_library import load_control_library
from ic_result_controlled_trace import M6Trace
from source_ic_coherent_compiler import CoherentICCompiler


ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "results/m15_native_dataflow.json.gz"
TRACE = ROOT / "results/m15_native_dataflow.ictrace.gz"
CHECKPOINT = ROOT / "results/m15_native_checkpoint"
CHECKPOINT_FORMAT = "M15-NATIVE-CASE-CHECKPOINT-v1"
LIBRARY = ROOT / "results/structure_library.json.gz"
SOURCES = (
    "ic_m15_evidence.py",
    "ic_m15.py",
    "ic_m15_runtime.py",
    "ic_native_result_reader.py",
    "ic_native_control_packets.py",
    "ic_program_suspension.py",
    "ic_result_controlled_execution.py",
    "ic_result_controlled_library.py",
    "ic_result_controlled_trace.py",
    "ic_observation_contracts.py",
    "ic_package_codec.py",
    "ic_structure_capsules.py",
    "ic_program_code_bridge.py",
    "ic_bounded_synthesis.py",
    "ic_bounded_execution.py",
    "ic_signed_branch_pruning.py",
    "ic_coherent_feedback.py",
    "ic_evidence_json.py",
    "ic_primitive_port_verifier.py",
    "ic_fast_reducer.py",
    "ic_safe_program_activation.py",
    "ic_schedule_audit.py",
    "ic_coherent_output_decoder.py",
    "ic_research_artifacts.py",
    "lafont_ic_macro_builder.py",
    "source_ic_coherent_compiler.py",
    "source_feedback_audit.py",
)
ARCHIVE_LOCK = ROOT / "results/.m15_native_dataflow.lock"


def _digest_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def source_binding():
    rows = [{"path": name, "sha256": _digest_file(ROOT / name)} for name in SOURCES]
    return {"files": rows, "sha256": spec_digest(rows)}


def _archive_source_binding(report):
    """Hash the source snapshot that produced a report and its checkpoints."""
    value = report.get("bindings", {}).get("source")
    if (not isinstance(value, dict)
            or set(value) != {"files", "sha256"}
            or not isinstance(value["files"], list)
            or not value["files"]
            or spec_digest(value["files"]) != value["sha256"]):
        raise ValueError("M15 source snapshot binding differs")
    for row in value["files"]:
        if (not isinstance(row, dict)
                or set(row) != {"path", "sha256"}
                or row["path"] not in SOURCES
                or not isinstance(row["sha256"], str)
                or len(row["sha256"]) != 64):
            raise ValueError("M15 source snapshot row differs")
    if {row["path"] for row in value["files"]} != set(SOURCES):
        raise ValueError("M15 source snapshot does not bind every source")
    return value


def _library_provenance():
    return load_control_library(LIBRARY).provenance


def _library_identity():
    return spec_digest(_library_provenance())


def _library_gate_identity(library):
    return spec_digest(library.gate.to_dict())


def identity(library=None):
    library = library or load_control_library(LIBRARY)
    matrix = cases()
    return {
        "format": CHECKPOINT_FORMAT,
        "matrix_sha256": spec_digest(matrix),
        "source_sha256": source_binding()["sha256"],
        "budget": dict(BUDGET),
        "library_sha256": spec_digest(_normalized_provenance(library.provenance)),
        "library_gate_sha256": _library_gate_identity(library),
    }


def _path(directory, name):
    if not isinstance(name, str) or not name or any(
            character not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for character in name):
        raise ValueError("invalid M15 checkpoint name")
    return Path(directory) / (name + ".json")


def _atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    payload = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")
    Path(temporary).write_bytes(
        gzip.compress(payload, mtime=0) if Path(path).suffix == ".gz" else payload)
    os.replace(temporary, path)


@contextmanager
def _file_lock(path):
    """Serialize evidence publication without deleting a competing writer."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 120
    while True:
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"timed out waiting for evidence lock {path}")
            time.sleep(0.1)
    try:
        os.write(descriptor, f"{os.getpid()}\n".encode("ascii"))
        os.close(descriptor)
        yield
    finally:
        try:
            path.unlink()
        except FileNotFoundError:
            pass


def serializable_record(record):
    """Remove the in-memory Net while retaining its exact final_graph."""
    return {key: value for key, value in record.items() if key != "final"}


def comparable_record(record):
    """Remove per-run wall-clock observations before replay equality."""
    result = deepcopy(serializable_record(record))
    result.pop("host_seconds", None)
    result.pop("trace_summary", None)
    result.pop("construction_seconds", None)
    return result


def _case_record(record):
    """Retain exact case evidence while excluding unbound per-run timing."""
    result = serializable_record(record)
    result.pop("host_seconds", None)
    for stage in result.get("stages", ()):
        for key in ("mirror_out", "sq_argument"):
            value = stage.get(key)
            if isinstance(value, tuple):
                stage[key] = list(value)
    return result


def _normalized_provenance(provenance):
    """Drop a source path without weakening the structural library identity."""
    result = deepcopy(provenance)
    result.pop("path", None)
    return result


def _kind_census(graph):
    census = {kind: 0 for kind in ("d", "e", "g")}
    for kind in graph["kinds"]:
        census[kind] += 1
    return census


def _allocation_profile(rule_census):
    profile = {kind: 0 for kind in ("d", "e", "g")}
    for kinds, (right, _) in RULES.items():
        count = rule_census["".join(kinds)]
        for kind in right.values():
            profile[kind] += count
    return profile


def _check_resource_ledger(record, initial, final):
    if not isinstance(initial, dict) or not isinstance(final, dict):
        raise ValueError("M15 graph evidence is absent")
    if record.get("initial_graph_sha256") != spec_digest(initial):
        raise ValueError("M15 initial graph digest differs")
    initial_spec = GraphSpec.from_dict(initial)
    if len(initial_spec.kinds) != record.get("initial_cells"):
        raise ValueError("M15 initial graph cell count differs")
    resources = record.get("resources")
    if not isinstance(resources, dict):
        raise ValueError("M15 resources are absent")
    required = {
        "schedule", "initial_cells", "primitive_interactions",
        "peak_live_cells", "final_cells", "cyclic_wires", "rule_census",
        "runtime_cells_allocated", "total_symbolic_cells_allocated",
        "census_predicted_final_cells", "positive_delta_peak_bound",
        "components", "sum_projected_peaks_bound", "scope",
    }
    if set(resources) != required:
        raise ValueError("M15 resource ledger fields differ")
    census = resources["rule_census"]
    if (not isinstance(census, dict)
            or set(census) != {"".join(kinds) for kinds in RULES}
            or any(type(value) is not int or value < 0 for value in census.values())):
        raise ValueError("M15 primitive rule census differs")
    initial_census, final_census = _kind_census(initial), _kind_census(final)
    allocated = _allocation_profile(census)
    predicted = dict(initial_census)
    for kinds, (right, _) in RULES.items():
        count = census["".join(kinds)]
        for kind in kinds:
            predicted[kind] -= count
        for kind in right.values():
            predicted[kind] += count
    if predicted != final_census:
        raise ValueError("M15 resource rule census does not reach the final graph")
    allocated_total = sum(allocated.values())
    final_growth = sum(final_census.values()) - sum(initial_census.values())
    if resources["initial_cells"] != len(initial["kinds"]):
        raise ValueError("M15 resource initial cell count differs")
    if resources["final_cells"] != len(final["kinds"]):
        raise ValueError("M15 resource final cell count differs")
    if resources["cyclic_wires"] != final.get("cycles", 0):
        raise ValueError("M15 resource cycle count differs")
    if resources["runtime_cells_allocated"] != allocated_total:
        raise ValueError("M15 runtime allocation count differs")
    if resources["total_symbolic_cells_allocated"] != resources["initial_cells"] + allocated_total:
        raise ValueError("M15 symbolic allocation total differs")
    if resources["census_predicted_final_cells"] != resources["initial_cells"] + final_growth:
        raise ValueError("M15 census final-cell equation differs")
    if resources["positive_delta_peak_bound"] != resources["initial_cells"] + 2 * census["gd"]:
        raise ValueError("M15 positive delta peak bound differs")
    if resources["primitive_interactions"] != sum(census.values()):
        raise ValueError("M15 primitive census total differs")
    peak = resources["peak_live_cells"]
    if type(peak) is not int or not 0 <= peak <= resources["positive_delta_peak_bound"]:
        raise ValueError("M15 peak-live-cell bound differs")
    components = resources["components"]
    if not isinstance(components, dict) or not components:
        raise ValueError("M15 component resource projection is absent")
    total_peak = total_steps = 0
    for name, row in components.items():
        if (not isinstance(name, str) or not isinstance(row, dict)
                or set(row) != {"initial_cells", "final_cells", "projected_peak",
                                "primitive_interactions"}
                or any(type(value) is not int or value < 0 for value in row.values())):
            raise ValueError("M15 component resource projection differs")
        total_peak += row["projected_peak"]
        total_steps += row["primitive_interactions"]
    if sum(row["initial_cells"] for row in components.values()) != resources["initial_cells"]:
        raise ValueError("M15 component initial-cell sum differs")
    if sum(row["final_cells"] for row in components.values()) != resources["final_cells"]:
        raise ValueError("M15 component final-cell sum differs")
    if resources["sum_projected_peaks_bound"] != total_peak or peak > total_peak:
        raise ValueError("M15 component peak bound differs")
    if total_steps != resources["primitive_interactions"]:
        raise ValueError("M15 component interaction sum differs")
    if record.get("primitive_interactions") != resources["primitive_interactions"]:
        raise ValueError("M15 trace count differs")
    if record.get("initial_cells") != resources["initial_cells"]:
        raise ValueError("M15 initial cell count differs")
    categories = record.get("initial_categories")
    if (not isinstance(categories, dict)
            or set(categories) != {"literal_program_cells", "stage_cells",
                                   "continuation_cells"}
            or any(type(value) is not int or value < 0
                   for value in categories.values())
            or sum(categories.values()) != resources["initial_cells"]):
        raise ValueError("M15 initial category partition differs")
    return resources


def _shape_expected(case, compiler):
    return expected_sequence(
        compiler, [case["numbers"][0], *([0] * (case["length"] - 1))])


def validate_case_record(case, record, compiler):
    """Check one native record without trusting its generating process."""
    if not isinstance(record, dict) or record.get("status") != "passed":
        raise ValueError(f"M15 case failed: {case['name']}")
    expected = _shape_expected(case, compiler)
    if record.get("case") != case["name"]:
        raise ValueError(f"M15 case name differs: {case['name']}")
    if record.get("expected_results") != expected:
        raise ValueError(f"M15 expected sequence differs: {case['name']}")
    if record.get("decoded_results") != expected:
        raise ValueError(f"M15 native decoded sequence differs: {case['name']}")
    if record.get("terminal") is not True or record.get("same_complete_terminal") is not True:
        raise ValueError(f"M15 terminal is not complete: {case['name']}")
    schedule = schedule_for(case)
    if record.get("schedule") != schedule.to_dict():
        raise ValueError(f"M15 schedule differs: {case['name']}")
    initial = record.get("initial_graph")
    final = record.get("final_graph")
    if not isinstance(initial, dict) or not isinstance(final, dict):
        raise ValueError("M15 initial or final graph evidence is absent")
    resources = _check_resource_ledger(record, initial, final)
    if resources.get("schedule") != schedule.to_dict():
        raise ValueError("M15 resource schedule differs")
    if record.get("trace_start") != 0:
        raise ValueError("M15 stage trace does not start at zero")
    if record.get("trace_stop") != resources["primitive_interactions"]:
        raise ValueError("M15 stage trace does not cover all interactions")
    if record.get("budget") != BUDGET:
        raise ValueError("M15 record budget differs")
    trace = record.get("trace")
    batches = trace.get("batches") if isinstance(trace, dict) else None
    if (not isinstance(batches, list)
            or trace.get("format") != "ordered-u32-le-active-pair-batches-v1"
            or trace.get("interactions") != record["primitive_interactions"]
            or not isinstance(trace.get("peak_live_cells_per_batch"), list)
            or len(trace["peak_live_cells_per_batch"]) != len(batches)
            or any(type(value) is not int or value < 0
                   for value in trace["peak_live_cells_per_batch"])):
        raise ValueError("M15 trace evidence is absent")
    start = 0
    widths = []
    for entry in batches:
        if (not isinstance(entry, dict)
                or set(entry) != {"start", "stop", "sha256"}
                or entry.get("start") != start
                or type(entry.get("stop")) is not int
                or entry["stop"] <= start
                or not isinstance(entry.get("sha256"), str)
                or len(entry["sha256"]) != 64):
            raise ValueError("M15 trace batches are not contiguous")
        widths.append(entry["stop"] - start)
        start = entry["stop"]
    if start != record["primitive_interactions"]:
        raise ValueError("M15 trace does not cover all interactions")
    if any(width != 16_384 for width in widths[:-1]) or (widths and widths[-1] > 16_384):
        raise ValueError("M15 trace batch size differs")
    measured_peaks = trace["peak_live_cells_per_batch"]
    if (not measured_peaks or max(measured_peaks) != resources["peak_live_cells"]
            or any(peaks > resources["positive_delta_peak_bound"]
                   for peaks in measured_peaks)):
        raise ValueError("M15 measured peak-cell ledger differs")
    events = record.get("native_events")
    if not isinstance(events, list) or not events or events != record.get("events"):
        raise ValueError("M15 native events are absent or inconsistent")
    if events != sorted(events, key=lambda event: event["step"]):
        raise ValueError("M15 native events are out of order")
    try:
        handoffs = audit_events(events, expected)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"M15 native event audit failed: {error}") from error
    if handoffs != record.get("handoffs"):
        raise ValueError("M15 handoff evidence differs")
    boundaries = record.get("stage_boundaries")
    if not isinstance(boundaries, dict) or set(boundaries) != {
            str(index) for index in range(case["length"])}:
        raise ValueError("M15 stage-boundary evidence differs")
    advances = {str(event["stage"]): event["step"]
                for event in events if event["kind"] == "advance"}
    for index in range(case["length"]):
        boundary = boundaries[str(index)]
        if (not isinstance(boundary, dict)
                or set(boundary) != {"step", "graph_sha256", "cells", "cycles"}
                or boundary["step"] != advances[str(index)]
                or type(boundary["cells"]) is not int
                or boundary["cells"] < 0
                or type(boundary["cycles"]) is not int
                or boundary["cycles"] < 0
                or not isinstance(boundary["graph_sha256"], str)
                or len(boundary["graph_sha256"]) != 64):
            raise ValueError("M15 stage-boundary digest is invalid")
    graph = GraphSpec.from_dict(final)
    target = terminal_reference(compiler, expected)
    if not port_graph_isomorphic(graph.instantiate(), target):
        raise ValueError(f"M15 final graph differs: {case['name']}")
    target_digest = spec_digest(GraphSpec.from_net(target).to_dict())
    if record.get("final_graph_sha256") != spec_digest(final):
        raise ValueError("M15 final graph digest differs")
    if record.get("terminal_reference_sha256") != target_digest:
        raise ValueError("M15 terminal reference digest differs")
    if len(record.get("stages", ())) != case["length"]:
        raise ValueError("M15 stage metadata count differs")
    if (sum(row.get("stage_cells_count", 0) for row in record["stages"])
            != record["initial_categories"]["stage_cells"]):
        raise ValueError("M15 stage-cell partition differs")
    for index, row in enumerate(record["stages"]):
        if row.get("expected_result") is not None:
            if (row.get("status") != "passed"
                    or row.get("result") != expected[index]
                    or row.get("activation_step") is None
                    or row.get("completion_step") is None):
                raise ValueError("M15 stage readout differs")
        elif (row.get("status") != "skipped" or row.get("result") is not None
              or row.get("activation_step") is not None
              or row.get("completion_step") is not None):
            raise ValueError("M15 skipped-stage cleanup evidence differs")
        if row.get("advance_step") is None:
            raise ValueError("M15 stage cleanup is incomplete")
        if row.get("stage_cells_count") is None or type(row["stage_cells_count"]) is not int:
            raise ValueError("M15 stage-cell count differs")
        if row.get("trace_start") != (0 if index == 0 else
                                      record["stages"][index - 1]["trace_stop"]):
            raise ValueError("M15 stage trace start differs")
        if row.get("trace_stop") != row.get("advance_step"):
            raise ValueError("M15 stage trace stop differs")
        if row.get("stage_boundaries") != boundaries[str(index)]:
            raise ValueError("M15 stage-boundary association differs")
    return True


def _run_and_store(case, *, library, compiler, directory, resume,
                   trace_path=None, trace_metadata=None):
    identity_value = identity(library)
    path = _path(directory, case["name"])
    if resume and path.exists():
        saved = read_json(path)
        if saved.get("identity") == identity_value:
            if saved.get("format") != CHECKPOINT_FORMAT:
                raise ValueError("M15 checkpoint format differs")
            if saved.get("case_sha256") != spec_digest(case):
                raise ValueError("M15 checkpoint case digest differs")
            if (not isinstance(saved.get("record"), dict)
                    or saved.get("record_sha256") != spec_digest(saved["record"])):
                raise ValueError("M15 checkpoint record digest differs")
            validate_case_record(case, saved["record"], compiler)
            summary = saved.get("trace_summary")
            record = saved["record"]
            if trace_path is None and isinstance(summary, dict):
                record = {**_case_record(record), "trace_summary": summary}
            if trace_path is None:
                return record, True, summary
            chunk = Path(trace_path)
            if not isinstance(summary, dict) or not chunk.exists():
                pass
            elif summary.get("steps") != saved["record"]["primitive_interactions"]:
                raise ValueError("M15 checkpoint trace count differs")
            else:
                if _scan_trace(chunk, trace_metadata, summary["steps"]) != summary:
                    raise ValueError("M15 checkpoint trace digest differs")
                _validate_batch_records(chunk, saved["record"]["trace"]["batches"],
                                        saved["record"]["primitive_interactions"])
                return _case_record(saved["record"]), True, summary
    built = build_case(case, library, compiler=compiler)
    chunk = None if trace_path is None else Path(trace_path)
    temporary_chunk = (chunk.with_name(
        f".{chunk.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
        if chunk is not None else None)
    trace = (M6Trace(temporary_chunk, trace_metadata)
             if temporary_chunk is not None else None)
    try:
        record = run_case(built, schedule_for(case), trace, budget=BUDGET,
                          expected_sequence=_shape_expected(case, compiler))
        validate_case_record(case, record, compiler)
        stored = serializable_record(record)
        summary = trace.close() if trace is not None else None
        if summary is not None:
            if _scan_trace(temporary_chunk, trace_metadata,
                           stored["primitive_interactions"]) != summary:
                raise ValueError("M15 archived trace digest differs")
            if (not isinstance(trace_metadata, dict)
                    or trace_metadata.get("library_sha256") != spec_digest(
                        _normalized_provenance(library.provenance))):
                raise ValueError("M15 trace library binding differs")
            _validate_batch_records(temporary_chunk, stored["trace"]["batches"],
                                    stored["primitive_interactions"])
    except BaseException:
        if trace is not None:
            trace.abort()
        if temporary_chunk is not None:
            temporary_chunk.unlink(missing_ok=True)
        raise
    if summary is not None and summary.get("steps") != stored["primitive_interactions"]:
        raise ValueError("M15 archived trace count differs")
    checkpoint = {
        "format": CHECKPOINT_FORMAT,
        "identity": identity_value,
        "case_sha256": spec_digest(case),
        "record_sha256": spec_digest(_case_record(stored)),
        "record": _case_record(stored),
        **(({"trace_summary": summary}) if summary is not None else {}),
    }
    if temporary_chunk is not None:
        os.replace(temporary_chunk, chunk)
    _atomic(path, checkpoint)
    record = _case_record(stored)
    return ({**record, "trace_summary": summary}
            if summary is not None else record), False, summary


def run_case_durable(case, *, library, compiler, directory=CHECKPOINT,
                     resume=True, trace=None):
    """Execute or reuse one case and return its normalized stored record."""
    trace_metadata = _trace_metadata() if trace is not None else None
    with _file_lock(Path(directory) / (case["name"] + ".lock")):
        record, reused, _ = _run_and_store(
            case, library=library, compiler=compiler, directory=directory,
            resume=resume, trace_path=trace, trace_metadata=trace_metadata)
    return record, reused


def _worker(task):
    case, directory, resume, trace_path = task
    library = load_control_library(LIBRARY)
    compiler = CoherentICCompiler()
    lock = Path(directory) / (case["name"] + ".lock")
    with _file_lock(lock):
        trace_metadata = _trace_metadata() if trace_path is not None else None
        record, reused, _ = _run_and_store(
            case, library=library, compiler=compiler, directory=directory,
            resume=resume, trace_path=trace_path,
            trace_metadata=trace_metadata)
    return case["name"], record, reused


def run_matrix(*, checkpoint=CHECKPOINT, resume=True, workers=4, trace=None,
               matrix=None, include_negative_probes=True):
    """Run the frozen matrix with durable per-case commits."""
    if type(workers) is not int or workers <= 0:
        raise ValueError("M15 worker count must be positive")
    library, compiler = load_control_library(LIBRARY), CoherentICCompiler()
    directory = Path(checkpoint)
    directory.mkdir(parents=True, exist_ok=True)
    matrix = cases() if matrix is None else matrix
    if len({case["name"] for case in matrix}) != len(matrix):
        raise ValueError("M15 matrix names must be unique")
    rows, by_name, resumed = [], {}, 0
    trace_directory = (Path(trace).with_suffix("") if trace is not None else None)
    if trace is None:
        tasks = [(case, str(directory), resume, None) for case in matrix]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_worker, task): task[0] for task in tasks}
            for future in as_completed(futures):
                case = futures[future]
                name, record, reused = future.result()
                validate_case_record(case, record, compiler)
                by_name[name] = record
                resumed += reused
                print("M15", name, record["status"],
                      record["primitive_interactions"],
                      "resumed" if reused else "new", flush=True)
    else:
        trace_directory.mkdir(parents=True, exist_ok=True)
        tasks = [(case, str(directory), resume,
                  str(trace_directory / (case["name"] + ".gz")))
                 for case in matrix]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_worker, task): task[0] for task in tasks}
            for future in as_completed(futures):
                case = futures[future]
                name, record, reused = future.result()
                validate_case_record(case, record, compiler)
                by_name[name] = record
                resumed += reused
                print("M15", name, record["status"],
                      record["primitive_interactions"],
                      "resumed" if reused else "new", flush=True)
    for case in matrix:
        record = by_name.get(case["name"])
        if record is None:
            raise ValueError("M15 worker result omitted a case")
        rows.append({"case": case, "case_sha256": spec_digest(case),
                     "record": _case_record(record)})
    return {
        "format": FORMAT,
        "bindings": {
            "matrix": matrix,
            "matrix_sha256": spec_digest(matrix),
            "source": source_binding(),
            "budget": BUDGET,
            "library": _normalized_provenance(library.provenance),
        },
        "cases": rows,
        "counts": {"cases": len(rows), "resumed": resumed, "new": len(rows) - resumed,
                   "passed": sum(row["record"]["status"] == "passed" for row in rows)},
        **({"negative_probes": negative_probes(library=library, compiler=compiler)}
           if include_negative_probes else {}),
        "status": ("passed" if all(row["record"]["status"] == "passed" for row in rows)
                   else "not-accepted"),
    }


def _trace_metadata():
    library = load_control_library(LIBRARY)
    return {
        "scope": "M15 native result dataflow, complete frozen 54-case matrix",
        "matrix_sha256": spec_digest(cases()),
        "source_sha256": source_binding()["sha256"],
        "library_sha256": spec_digest(_normalized_provenance(library.provenance)),
        "library_gate_sha256": _library_gate_identity(library),
        "budget": BUDGET,
        "library": _normalized_provenance(library.provenance),
        "ordering": "matrix order, then primitive active-pair order within each case",
    }


def _validate_batch_records(path, batches, steps, start=0, stop_at_case=True):
    """Recompute each compact digest directly from the archived pair records."""
    if not isinstance(batches, list):
        raise ValueError("M15 trace batch evidence is absent")
    index, count = 0, 0
    with gzip.open(path, "rb") as stream:
        stream.readline()
        remaining = start
        while remaining:
            block = stream.read(min(remaining * 8, 1024 * 1024))
            if not block:
                raise ValueError("M15 trace is truncated before a case")
            if len(block) % 8:
                raise ValueError("M15 trace case offset is misaligned")
            remaining -= len(block) // 8
        while count < steps:
            width = min(16_384, steps - count)
            raw = stream.read(width * 8)
            if len(raw) != width * 8:
                raise ValueError("M15 trace batch is truncated")
            if index >= len(batches):
                raise ValueError("M15 trace omits a batch digest")
            entry = batches[index]
            if (not isinstance(entry, dict)
                    or entry.get("start") != count
                    or entry.get("stop") != count + width
                    or entry.get("sha256") != hashlib.sha256(raw).hexdigest()):
                raise ValueError("M15 trace batch digest differs")
            count += width
            index += 1
        if stop_at_case and stream.read(1):
            raise ValueError("M15 trace has unaccounted pair records")
    if index != len(batches):
        raise ValueError("M15 trace has unaccounted batch digests")


def _merge_trace_chunks(destination, chunks, metadata, expected):
    """Merge worker pair streams only after every chunk is independently read."""
    destination = Path(destination)
    temporary = destination.with_name(
        f".{destination.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    digest, count = hashlib.sha256(), 0
    with gzip.open(temporary, "wb", compresslevel=6) as output:
        output.write((json.dumps({"format": "IC-PAIR-U32LE-1", **metadata},
                                 sort_keys=True) + "\n").encode())
        if len(chunks) != len(expected):
            raise ValueError("M15 trace chunk count differs from the matrix")
        for path, record in zip(chunks, expected):
            path = Path(path)
            with gzip.open(path, "rb") as stream:
                header = json.loads(stream.readline())
                if header != {"format": "IC-PAIR-U32LE-1", **metadata}:
                    raise ValueError("M15 trace chunk header differs")
                chunk_count = 0
                while block := stream.read(1024 * 1024):
                    if len(block) % 8:
                        raise ValueError("M15 trace chunk is truncated")
                    digest.update(block)
                    output.write(block)
                    chunk_count += len(block) // 8
            if chunk_count != record["primitive_interactions"]:
                raise ValueError("M15 trace chunk count differs")
            _validate_batch_records(path, record["trace"]["batches"], chunk_count)
            count += chunk_count
    os.replace(temporary, destination)
    return {"format": "IC-PAIR-U32LE-1", "steps": count,
            "sha256_of_pair_records": digest.hexdigest()}


def _rejection(label, record, edit, validator):
    candidate = deepcopy(record)
    edit(candidate)
    try:
        validator(candidate)
    except (KeyError, TypeError, ValueError) as error:
        return {"status": "rejected", "mutation": label,
                "reason": str(error), "certificate": candidate,
                "certificate_sha256": spec_digest(candidate)}
    raise AssertionError(f"M15 falsifier was not rejected: {label}")


def _probe_validator(case, compiler):
    def validate(record):
        validate_case_record(case, record, compiler)
    return validate


def _validate_falsifier(label, probe, case, compiler, record):
    if (not isinstance(probe, dict)
            or set(probe) != {"status", "mutation", "reason", "certificate",
                              "certificate_sha256"}
            or probe.get("status") != "rejected"
            or not isinstance(probe.get("reason"), str) or not probe["reason"]
            or probe.get("certificate_sha256") != spec_digest(probe.get("certificate"))):
        raise ValueError("M15 falsifier certificate binding differs")
    mutation, edit = _falsifier_edits()[label]
    if probe.get("mutation") != mutation:
        raise ValueError("M15 falsifier mutation name differs")
    expected = deepcopy(_case_record(record))
    edit(expected)
    for stage in expected.get("stages", ()):
        for key in ("mirror_out", "sq_argument"):
            value = stage.get(key)
            if isinstance(value, tuple):
                stage[key] = list(value)
    if spec_digest(probe["certificate"]) != spec_digest(expected):
        raise ValueError("M15 falsifier certificate differs from the declared mutation")
    try:
        validate_case_record(case, probe["certificate"], compiler)
    except (KeyError, TypeError, ValueError):
        pass
    else:
        raise ValueError("M15 falsifier certificate unexpectedly conforms")


def _falsifier_edits():
    def reorder(candidate):
        candidate["native_events"].reverse()
        candidate["events"] = deepcopy(candidate["native_events"])

    def wrong_mirror(candidate):
        event = next(event for event in candidate["native_events"]
                     if event["kind"] == "mirror-constructor")
        event["symbol"] = "Z" if event["symbol"] == "S" else "S"
        candidate["events"] = deepcopy(candidate["native_events"])

    def cleanup_residue(candidate):
        candidate["native_events"] = [
            event for event in candidate["native_events"]
            if not (event["stage"] == 2 and event["kind"] == "advance")]
        candidate["events"] = deepcopy(candidate["native_events"])

    def graph_cycle(candidate):
        candidate["final_graph"]["cycles"] += 1

    return {
        "premature_handoff": ("event-reordered", reorder),
        "wrong_mirrored_constructor": ("mirrored-constructor-changed", wrong_mirror),
        "cleanup_residue": ("skipped-stage-cleanup-omitted", cleanup_residue),
        "final_cycle_mutation": ("final-graph-cycle-mutated", graph_cycle),
    }


def negative_probes(*, library, compiler):
    """Run real mutations that make otherwise valid conformance evidence fail."""
    case = next(row for row in cases() if row["name"] == "native-9-len3-fifo")
    built = build_case(case, library, compiler=compiler)
    record = _case_record(run_case(
        built, schedule_for(case), None, budget=BUDGET,
        expected_sequence=_shape_expected(case, compiler)))
    validate_case_record(case, record, compiler)
    validate = _probe_validator(case, compiler)
    probes = {}
    for label, (mutation, edit) in _falsifier_edits().items():
        probes[label] = _rejection(mutation, record, edit, validate)
    return probes


def _replay_metadata(report):
    metadata = report.get("trace_bindings", {}).get("metadata")
    if not isinstance(metadata, dict) or metadata != _trace_metadata():
        raise ValueError("M15 trace metadata differs")
    return metadata


def _replay_cases(report, trace_path):
    library = load_control_library(LIBRARY)
    compiler = CoherentICCompiler()
    metadata = _replay_metadata(report)
    trace = M6Trace(trace_path, metadata, replay=True)
    rows = []
    try:
        for case in cases():
            built = build_case(case, library, compiler=compiler)
            record = run_case(built, schedule_for(case), trace, budget=BUDGET,
                              expected_sequence=_shape_expected(case, compiler))
            stored = _case_record(record)
            validate_case_record(case, stored, compiler)
            index = len(rows)
            archived = report["cases"][index]["record"]
            if stored["stage_boundaries"] != archived["stage_boundaries"]:
                raise ValueError("M15 replayed stage-boundary digests differ")
            rows.append({"case": case, "case_sha256": spec_digest(case),
                         "record": stored})
            print("M15 replay", case["name"], stored["status"],
                  stored["primitive_interactions"], flush=True)
    except BaseException:
        trace.abort()
        raise
    summary = trace.close()
    return rows, summary


def verify_report(report, *, trace=None, replay=False):
    if report.get("format") != FORMAT:
        raise ValueError("unknown M15 report format")
    matrix = cases()
    if report.get("bindings", {}).get("matrix_sha256") != spec_digest(matrix):
        raise ValueError("M15 matrix binding differs")
    source = _archive_source_binding(report)
    current_source = source_binding()
    if not replay and source["sha256"] != current_source["sha256"]:
        raise ValueError("M15 source binding differs")
    if (report.get("bindings", {}).get("library")
            != _normalized_provenance(_library_provenance())):
        raise ValueError("M15 control-library binding differs")
    rows = report.get("cases")
    if not isinstance(rows, list) or len(rows) != len(matrix):
        raise ValueError("M15 report omits a case")
    compiler = CoherentICCompiler()
    for case, row in zip(matrix, rows):
        if row.get("case") != case or row.get("case_sha256") != spec_digest(case):
            raise ValueError("M15 case identity differs")
        validate_case_record(case, row.get("record"), compiler)
    trace_binding = report.get("trace_bindings")
    if not isinstance(trace_binding, dict) or set(trace_binding) != {
            "path", "metadata", "summary"}:
        raise ValueError("M15 trace binding differs")
    if trace_binding["metadata"] != _trace_metadata():
        raise ValueError("M15 trace metadata differs")
    summary = trace_binding["summary"]
    if (not isinstance(summary, dict)
            or summary.get("format") != "IC-PAIR-U32LE-1"
            or type(summary.get("steps")) is not int
            or not isinstance(summary.get("sha256_of_pair_records"), str)
            or len(summary["sha256_of_pair_records"]) != 64):
        raise ValueError("M15 trace summary differs")
    trace_path = ROOT / "results" / trace_binding["path"]
    if trace_path.name != trace_binding["path"] or not trace_path.is_file():
        raise ValueError("M15 archived trace is absent")
    if _scan_trace(trace_path, trace_binding["metadata"], summary["steps"]) != summary:
        raise ValueError("M15 archived trace summary differs")
    offset = 0
    for row in rows:
        record = row["record"]
        _validate_batch_records(
            trace_path, record["trace"]["batches"],
            record["primitive_interactions"], offset, stop_at_case=False)
        offset += record["primitive_interactions"]
    if offset != summary["steps"]:
        raise ValueError("M15 archived trace case total differs")
    probes = report.get("negative_probes")
    if not isinstance(probes, dict) or set(probes) != {
            "premature_handoff", "wrong_mirrored_constructor",
            "cleanup_residue", "final_cycle_mutation"}:
        raise ValueError("M15 negative-probe evidence differs")
    probe_case = next(case for case in matrix if case["name"] == "native-9-len3-fifo")
    probe_record = rows[next(index for index, row in enumerate(rows)
                              if row["case"]["name"] == probe_case["name"])]["record"]
    probe_record = deepcopy(probe_record)
    probe_record.pop("trace_summary", None)
    for label, probe in probes.items():
        _validate_falsifier(label, probe, probe_case, compiler, probe_record)
    if report.get("status") != "passed":
        raise ValueError("M15 report is not accepted")
    if replay:
        if trace is None:
            raise ValueError("M15 replay requires the archived primitive trace")
        if source["sha256"] != source_binding()["sha256"]:
            raise ValueError("M15 replay source differs from the archive snapshot")
        replayed, summary = _replay_cases(report, trace)
        if [comparable_record(row["record"]) for row in replayed] != [
                comparable_record(row["record"]) for row in rows]:
            raise ValueError("M15 report differs from primitive replay")
        if report["trace_bindings"]["summary"] != summary:
            raise ValueError("M15 trace summary differs")
    return len(rows)


def build_archive(*, report_path=REPORT, trace_path=TRACE, checkpoint=CHECKPOINT,
                  resume=True, workers=4):
    with _file_lock(ARCHIVE_LOCK):
        metadata = _trace_metadata()
        trace_path = Path(trace_path)
        chunk_directory = trace_path.with_suffix("")
        chunk_directory.mkdir(parents=True, exist_ok=True)
        report = run_matrix(checkpoint=checkpoint, resume=resume,
                            workers=workers, trace=trace_path)
        summary = _merge_trace_chunks(
            trace_path,
            [chunk_directory / (case["name"] + ".gz") for case in cases()],
            metadata,
            [row["record"] for row in report["cases"]],
        )
        checked = _scan_trace(trace_path, metadata, summary["steps"])
        if checked != summary:
            raise ValueError("M15 merged trace summary differs")
        offset = 0
        for row in report["cases"]:
            _validate_batch_records(
                trace_path, row["record"]["trace"]["batches"],
                row["record"]["primitive_interactions"], offset,
                stop_at_case=False,
            )
            offset += row["record"]["primitive_interactions"]
        report = {
            **report,
            "trace_bindings": {
                "path": Path(trace_path).name,
                "metadata": metadata,
                "summary": summary,
            },
        }
        _atomic(report_path, report)
        return report


def _scan_trace(path, metadata, steps):
    """Read every archived pair byte and check the exact stream summary."""
    digest, count = hashlib.sha256(), 0
    try:
        with gzip.open(path, "rb") as stream:
            if json.loads(stream.readline()) != {"format": "IC-PAIR-U32LE-1", **metadata}:
                raise ValueError("M15 merged trace header differs")
            while block := stream.read(1024 * 1024):
                if len(block) % 8:
                    raise ValueError("M15 merged trace is truncated")
                digest.update(block)
                count += len(block) // 8
    except (EOFError, OSError, gzip.BadGzipFile) as error:
        raise ValueError("M15 trace is corrupt or truncated") from error
    if count != steps:
        raise ValueError("M15 merged trace count differs")
    return {"format": "IC-PAIR-U32LE-1", "steps": count,
            "sha256_of_pair_records": digest.hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--trace", type=Path, default=TRACE)
    parser.add_argument("--checkpoint", type=Path, default=CHECKPOINT)
    parser.add_argument("--verify-report", type=Path)
    parser.add_argument("--replay-trace", type=Path)
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.verify_report:
        replay = args.replay_trace is not None
        count = verify_report(read_json(args.verify_report), trace=args.replay_trace,
                              replay=replay)
        print("PASS: M15", count, "native cases independently validated",
              "with primitive replay" if replay else "from serialized evidence")
        return
    report = build_archive(report_path=args.report, trace_path=args.trace,
                           checkpoint=args.checkpoint, resume=not args.fresh,
                           workers=args.workers)
    print(json.dumps(report["counts"], sort_keys=True))
    if report["status"] != "passed":
        raise SystemExit("NOT ACCEPTED: M15 native matrix failed")


if __name__ == "__main__":
    main()
