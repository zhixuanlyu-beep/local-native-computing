"""M16: independent host per-stage baseline and native comparison.

The host path performs no result-passing shortcut.  It compiles the ordinary
feedback program for the actual number at each stage, executes that program
under the case's frozen active-pair schedule, decodes the terminal graph, and
constructs the next stage from the decoded number.  M15 supplies the native
path and its full prewired graph.  Host construction, native construction,
execution, decoding, and cleanup are accounted separately.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from time import perf_counter

from ic_coherent_feedback import (
    graph_digest,
    read_json,
    source_result_graph,
    spec_digest,
    write_json,
)
from ic_coherent_output_decoder import decode_feedback, port_graph_isomorphic
from ic_primitive_port_verifier import Net
from ic_research_artifacts import GraphSpec
from ic_safe_program_activation import loop, reference_result
from ic_schedule_audit import Schedule, ScheduledNet
from source_feedback_audit import make_sim
from source_ic_coherent_compiler import CoherentICCompiler


ROOT = Path(__file__).resolve().parent
VERSION = "M16-v3"
REPORT = ROOT / "results/m16_end_to_end.json.gz"
HOST_REPORT = ROOT / "results/m16_host.json.gz"
NATIVE_REPORT = ROOT / "results/m16_native.json.gz"
TRACE_ARCHIVE = ROOT / "results/m16_replay_trace.json.gz"
CHECKPOINT = ROOT / "results/m16_host_checkpoint"
NATIVE_CHECKPOINT = ROOT / "results/m16_native_checkpoint"
CHECKPOINT_VERSION = "M16-HOST-CASE-1"
TRACE_FORMAT = "M16-HOST-BATCHED-1"
TRACE_BATCH_STEPS = 4096
LIBRARY = ROOT / "results/structure_library.json.gz"
BUDGET = {"max_steps": 2_000_000, "max_cells": 250_000}
POLICIES = (("fifo", None), ("lifo", None), ("seeded", 17))
HOST_SOURCES = (
    "ic_m16.py",
    "ic_m15.py",
    "ic_coherent_feedback.py",
    "ic_coherent_output_decoder.py",
    "ic_fast_reducer.py",
    "ic_primitive_port_verifier.py",
    "ic_research_artifacts.py",
    "ic_safe_program_activation.py",
    "ic_schedule_audit.py",
    "source_feedback_audit.py",
    "source_ic_coherent_compiler.py",
)
NATIVE_SOURCES = (
    "ic_m16.py",
    "ic_m15.py",
    "ic_m15_runtime.py",
    "ic_native_result_reader.py",
    "ic_native_control_packets.py",
    "ic_coherent_feedback.py",
    "ic_coherent_output_decoder.py",
    "ic_fast_reducer.py",
    "ic_primitive_port_verifier.py",
    "ic_research_artifacts.py",
    "ic_safe_program_activation.py",
    "ic_schedule_audit.py",
    "source_feedback_audit.py",
    "source_ic_coherent_compiler.py",
    "ic_observation_contracts.py",
    "ic_program_suspension.py",
    "ic_result_controlled_execution.py",
    "ic_result_controlled_library.py",
    "ic_program_code_bridge.py",
    "ic_structure_capsules.py",
    "ic_package_codec.py",
    "ic_bounded_execution.py",
    "ic_bounded_synthesis.py",
    "ic_signed_branch_pruning.py",
    "ic_evidence_json.py",
    "lafont_ic_macro_builder.py",
)
TRACE_ARCHIVE_CORE_KEYS = (
    "format", "matrix_sha256", "replay", "cases", "scope",
)


def _require(value, message):
    if not value:
        raise ValueError(message)


def _file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def host_source_binding():
    """Bind a checkpoint to every source module used by the host path."""
    rows = [{"path": name, "sha256": _file_sha256(ROOT / name)}
            for name in HOST_SOURCES]
    return {"files": rows, "sha256": spec_digest(rows)}


def _case_policy(case):
    strategy = case.get("strategy", case.get("policy"))
    if isinstance(strategy, dict):
        policy, seed = strategy.get("policy"), strategy.get("seed")
    elif isinstance(strategy, str):
        policy, seed = strategy, case.get("seed")
    else:
        raise ValueError("M15 case has no frozen schedule policy")
    if (policy, seed) not in POLICIES:
        raise ValueError("M15 case has an unknown schedule policy")
    return policy, seed


def _case_length(case):
    length = case.get("length")
    if type(length) is not int or not 1 <= length <= 3:
        raise ValueError("M15 case length must be one to three")
    return length


def _case_number(case):
    numbers = case.get("numbers")
    if not isinstance(numbers, list) or not numbers:
        raise ValueError("M15 case requires a nonempty numbers list")
    number = numbers[0]
    if type(number) is not int or number < 0:
        raise ValueError("M15 first input must be a natural number")
    return number


def matrix():
    """Return the exact frozen M15 matrix, including three schedules."""
    import ic_m15

    rows = ic_m15.cases()
    _require(isinstance(rows, list) and len(rows) == 54,
             "M16 requires the frozen 54-case M15 matrix")
    seen = set()
    identities = set()
    for row in rows:
        _require(isinstance(row, dict), "invalid M15 case")
        name = row.get("name")
        _require(isinstance(name, str) and name and name not in seen,
                 "M16 case names must be unique")
        seen.add(name)
        number, length = _case_number(row), _case_length(row)
        _require(number in (0, 1, 2, 3, 4, 9),
                 "M16 first input lies outside the frozen values")
        policy, seed = _case_policy(row)
        identity = (number, length, policy, seed)
        _require(identity not in identities, "M16 contains a duplicate case identity")
        identities.add(identity)
    expected = {(number, length, policy, seed)
                for number in (0, 1, 2, 3, 4, 9)
                for length in (1, 2, 3)
                for policy, seed in POLICIES}
    _require(identities == expected, "M16 matrix is not the frozen 6 x 3 x 3 product")
    return rows


def _schedule(case):
    return Schedule(*_case_policy(case))


def expected_observables(case):
    """Independent recurrence for every requested stage.

    The result list has exactly the declared chain length.  A BR result is
    retained and every later result is None.  The recurrence starts with the
    actual first input; declared later entries describe chain shape only.
    """
    length = _case_length(case)
    number = _case_number(case)
    rows, terminated = [], False
    for _ in range(length):
        if terminated:
            rows.append(None)
            continue
        result = reference_result(number)
        rows.append(list(result))
        if result[0] == "BR":
            terminated = True
        else:
            number = result[1]
    return rows


def _compile(number, compiler):
    source_types, source_adjacency = make_sim(number)
    return compiler.compile(source_types, source_adjacency, net_class=ScheduledNet)


def _construct(number, schedule, compiler):
    started = perf_counter()
    compiled = _compile(number, compiler)
    net = GraphSpec.from_net(compiled).instantiate(ScheduledNet(schedule))
    initial_cells = len(net.nodes)
    digest = graph_digest(net)
    elapsed = perf_counter() - started
    return net, initial_cells, digest, elapsed


class BatchedInteractionDigest:
    """Deterministic SHA-256 evidence for a primitive interaction stream."""

    def __init__(self, batch_steps=TRACE_BATCH_STEPS):
        if type(batch_steps) is not int or batch_steps <= 0:
            raise ValueError("trace batch size must be positive")
        self.batch_steps = batch_steps
        self.total = hashlib.sha256()
        self.batch = hashlib.sha256()
        self.batches = []
        self.batch_start = 0
        self.steps = 0

    def record(self, pair):
        raw = struct.pack("<II", *(int(cell[1:]) for cell in pair))
        self.total.update(raw)
        self.batch.update(raw)
        self.steps += 1
        if self.steps - self.batch_start == self.batch_steps:
            self._close_batch()

    def _close_batch(self):
        self.batches.append({
            "start": self.batch_start,
            "stop": self.steps,
            "steps": self.steps - self.batch_start,
            "sha256": self.batch.hexdigest(),
        })
        self.batch_start = self.steps
        self.batch = hashlib.sha256()

    def finish(self):
        if self.steps != self.batch_start:
            self._close_batch()
        return {
            "format": TRACE_FORMAT,
            "pair_encoding": "little-endian uint32 cell-number pairs",
            "batch_steps": self.batch_steps,
            "steps": self.steps,
            "sha256": _batch_envelope_digest(self.batches),
            "record_stream_sha256": self.total.hexdigest(),
            "batches": self.batches,
        }


def validate_interaction_digest(evidence, *, steps=None):
    """Validate the batched digest's coverage, order, and overall binding."""
    _require(isinstance(evidence, dict) and evidence.get("format") == TRACE_FORMAT,
             "unknown M16 host interaction digest")
    _require(evidence.get("pair_encoding") ==
             "little-endian uint32 cell-number pairs",
             "M16 host interaction encoding changed")
    total, start, batches = evidence.get("steps"), 0, evidence.get("batches")
    _require(type(total) is int and total >= 0 and isinstance(batches, list),
             "invalid M16 host interaction digest")
    _require(steps is None or total == steps,
             "M16 host interaction count differs from execution")
    batch_size = evidence.get("batch_steps")
    _require(type(batch_size) is int and batch_size > 0,
             "M16 host trace batch size is invalid")
    for entry in batches:
        _require(isinstance(entry, dict) and set(entry) ==
                 {"start", "stop", "steps", "sha256"},
                 "invalid M16 host trace batch fields")
        _require(entry["start"] == start and entry["stop"] > start
                 and entry["steps"] == entry["stop"] - start
                 and entry["steps"] <= batch_size,
                 "M16 host trace batches omit, overlap, or reorder steps")
        _require(isinstance(entry["sha256"], str) and len(entry["sha256"]) == 64,
                 "invalid M16 host trace batch digest")
        start = entry["stop"]
    _require(start == total, "M16 host trace batches do not cover the stream")
    if total:
        _require(batches and all(entry["steps"] == batch_size
                                 for entry in batches[:-1]),
                 "M16 host trace omits an interior batch")
    _require(isinstance(evidence.get("sha256"), str)
             and len(evidence["sha256"]) == 64,
             "invalid whole M16 host trace digest")
    _require(isinstance(evidence.get("record_stream_sha256"), str)
             and len(evidence["record_stream_sha256"]) == 64,
             "invalid M16 host pair-stream digest")
    _require(_batch_envelope_digest(batches) == evidence["sha256"],
             "M16 host trace batch digests differ from the whole digest")
    return True


def _batch_envelope_digest(batches):
    return hashlib.sha256(json.dumps(
        batches, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _decode_and_verify(net, number, compiler):
    started = perf_counter()
    result = decode_feedback(net, compiler)
    expected = reference_result(number)
    if tuple(result) != expected:
        raise ValueError("host decoded result differs from the integer reference")
    independent = compiler.compile(*source_result_graph(result))
    if not port_graph_isomorphic(net, independent):
        raise ValueError("host terminal graph differs from its decoded result")
    return result, perf_counter() - started


def _execute(net, budget):
    _require(isinstance(net, ScheduledNet), "host execution requires ScheduledNet")
    initial_cells = len(net.nodes)
    _require(initial_cells <= budget["max_cells"], "host initial graph exceeds cell budget")
    net.begin_audit()
    trace = BatchedInteractionDigest()
    started = perf_counter()
    status, peak = "passed", initial_cells
    while net.active():
        if trace.steps >= budget["max_steps"]:
            status = "incomplete"
            break
        if len(net.nodes) > budget["max_cells"]:
            status = "resource-violation"
            break
        pair = net.next_active()
        if pair is None:
            raise AssertionError("host active index contains no schedulable pair")
        trace.record(pair)
        net.reduce(*pair)
        peak = max(peak, len(net.nodes))
    if status == "passed" and len(net.nodes) > budget["max_cells"]:
        status = "resource-violation"
    elapsed = perf_counter() - started
    if status != "passed":
        net.final_check()
        return {
            "status": status,
            "initial_cells": initial_cells,
            "peak_live_cells": peak,
            "primitive_interactions": trace.steps,
            "runtime_cells_allocated": net.statistics()["runtime_cells_allocated"],
            "total_symbolic_cells_allocated":
                net.statistics()["total_symbolic_cells_allocated"],
            "trace": trace.finish(),
            "execution_seconds": elapsed,
        }
    net.final_check()
    statistics = net.statistics()
    if statistics["primitive_interactions"] != trace.steps:
        raise AssertionError("host execution and audit interaction counts differ")
    if statistics["initial_cells"] != initial_cells:
        raise AssertionError("host initial cell count changed during execution")
    if statistics["peak_live_cells"] != peak:
        raise AssertionError("host observed and audited peak live cells differ")
    return {
        "status": "passed",
        "initial_cells": initial_cells,
        "peak_live_cells": peak,
        "primitive_interactions": trace.steps,
        "runtime_cells_allocated": statistics["runtime_cells_allocated"],
        "total_symbolic_cells_allocated":
            statistics["total_symbolic_cells_allocated"],
        "trace": trace.finish(),
        "execution_seconds": elapsed,
    }


def run_host_case(case, *, compiler=None, budget=None):
    """Execute, decode, and rebuild every enabled host stage."""
    limits = dict(BUDGET if budget is None else budget)
    _require(set(limits) == set(BUDGET) and all(
        type(value) is int and value > 0 for value in limits.values()),
        "invalid host baseline budget")
    compiler = compiler or CoherentICCompiler()
    schedule = _schedule(case)
    expected = expected_observables(case)
    stages, decoded, terminated = [], [], False
    number = _case_number(case)
    started = perf_counter()
    for index, expected_result in enumerate(expected):
        stage_started = perf_counter()
        if terminated:
            stages.append({
                "index": index, "status": "skipped", "expected_result": None,
                "decoded_result": None, "construction_seconds": 0.0,
                "execution_seconds": 0.0, "decode_seconds": 0.0,
                "cleanup_seconds": 0.0,
            })
            continue
        net, initial_cells, initial_digest, construction_seconds = _construct(
            number, schedule, compiler)
        execution = _execute(net, limits)
        row = {
            "index": index,
            "executed_number": number,
            "status": execution["status"],
            "expected_result": expected_result,
            "initial_cells": execution["initial_cells"],
            "initial_graph_sha256": initial_digest,
            "construction_seconds": construction_seconds,
            "primitive_interactions": execution["primitive_interactions"],
            "peak_live_cells": execution["peak_live_cells"],
            "runtime_cells_allocated": execution["runtime_cells_allocated"],
            "total_symbolic_cells_allocated":
                execution["total_symbolic_cells_allocated"],
            "interaction_digest": execution["trace"],
            "execution_seconds": execution["execution_seconds"],
        }
        validate_interaction_digest(execution["trace"],
                                    steps=execution["primitive_interactions"])
        if execution["status"] != "passed":
            row["decoded_result"] = None
            row["decode_seconds"] = 0.0
            row["cleanup_seconds"] = 0.0
            row["stage_seconds"] = perf_counter() - stage_started
            stages.append(row)
            break
        result, decode_seconds = _decode_and_verify(net, number, compiler)
        terminal_digest = graph_digest(net)
        terminal_cells = len(net.nodes)
        cleanup_started = perf_counter()
        del net
        cleanup_seconds = perf_counter() - cleanup_started
        row.update({
            "decoded_result": list(result),
            "terminal_cells": terminal_cells,
            "terminal_graph_sha256": terminal_digest,
            "decode_seconds": decode_seconds,
            "cleanup_seconds": cleanup_seconds,
            "stage_seconds": perf_counter() - stage_started,
        })
        stages.append(row)
        decoded.append(list(result))
        if result[0] == "BR":
            terminated = True
        else:
            number = result[1]
    expected_prefix = [row for row in expected if row is not None]
    skipped = len(stages) < len(expected)
    if skipped:
        stages.extend({
            "index": index, "status": "skipped", "expected_result": None,
            "decoded_result": None, "construction_seconds": 0.0,
            "execution_seconds": 0.0, "decode_seconds": 0.0,
            "cleanup_seconds": 0.0,
        } for index in range(len(stages), len(expected)))
    trailing_clean = all(row["status"] == "skipped"
                         for row in stages[len(decoded):])
    complete = (len(stages) == len(expected) and decoded == expected_prefix
                and trailing_clean)
    passed = [row for row in stages if row["status"] == "passed"]
    return {
        "format": "M16-HOST-CASE-1",
        "case": case["name"],
        "matrix_case_sha256": spec_digest(case),
        "numbers": [_case_number(case)],
        "length": _case_length(case),
        "schedule": schedule.to_dict(),
        "status": "passed" if complete else "not-accepted",
        "expected_results": expected,
        "decoded_results": decoded,
        "observed_results": [*decoded, *([None] * (len(expected) - len(decoded)))],
        "completion_stages": len(decoded),
        "termination_stage": next((index for index, row in enumerate(expected)
                                   if row is not None and row[0] == "BR"), None),
        "trailing_clean": trailing_clean,
        "stages": stages,
        "initial_cells": stages[0]["initial_cells"] if passed else None,
        "primitive_interactions": sum(
            row["primitive_interactions"] for row in passed),
        "peak_live_cells": max((row["peak_live_cells"] for row in passed),
                               default=None),
        "runtime_cells_allocated": sum(
            row["runtime_cells_allocated"] for row in passed),
        "total_symbolic_cells_allocated": sum(
            row["total_symbolic_cells_allocated"] for row in passed),
        "host_seconds": perf_counter() - started,
        "budget": limits,
        "scope": ("host construction and primitive execution of every enabled "
                  "stage; decoded stage results, not native dataflow; each "
                  "executed graph is released after terminal evidence, while "
                  "decoded observations and resource counts are retained; "
                  "counts are logical IC cells, not transient host objects"),
    }


def _checkpoint_identity(cases, source):
    return {
        "version": CHECKPOINT_VERSION,
        "matrix_sha256": spec_digest(cases),
        "host_source_sha256": source["sha256"],
        "budget": BUDGET,
    }


def _checkpoint_path(directory, identity, name):
    _require(isinstance(name, str) and name and
             all(character.isalnum() or character in "-_" for character in name),
             "invalid checkpoint case name")
    return Path(directory) / f"{name}.json"


def _load_checkpoint(path, identity, case):
    if not path.exists():
        return None
    entry = read_json(path)
    _require(entry.get("format") == CHECKPOINT_VERSION,
             f"checkpoint format differs for {case['name']}")
    _require(entry.get("identity") == identity,
             f"checkpoint identity differs for {case['name']}")
    _require(entry.get("case_sha256") == spec_digest(case),
             f"checkpoint case binding differs for {case['name']}")
    result = entry.get("result")
    _require(isinstance(result, dict)
             and result.get("format") == "M16-HOST-CASE-1"
             and result.get("case") == case["name"]
             and result.get("status") == "passed",
             f"invalid checkpoint result for {case['name']}")
    _require(spec_digest(result) == entry.get("result_sha256"),
             f"checkpoint result digest differs for {case['name']}")
    _require(result.get("expected_results") == expected_observables(case),
             f"checkpoint expectations differ for {case['name']}")
    for stage in result["stages"]:
        if stage["status"] == "passed":
            validate_interaction_digest(
                stage["interaction_digest"],
                steps=stage["primitive_interactions"])
    return result


def _save_checkpoint(path, identity, case, result):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": CHECKPOINT_VERSION,
        "identity": identity,
        "case_sha256": spec_digest(case),
        "result_sha256": spec_digest(result),
        "result": result,
    }
    temporary = path.with_name(path.name + ".tmp")
    write_json(temporary, payload)
    os.replace(temporary, path)


def run_host_matrix(*, workers=1, checkpoint=CHECKPOINT, resume=True):
    """Run or resume the 54-case host-only matrix durably."""
    if type(workers) is not int or workers <= 0:
        raise ValueError("host worker count must be positive")
    cases = matrix()
    source = host_source_binding()
    identity = _checkpoint_identity(cases, source)
    directory = Path(checkpoint)
    directory.mkdir(parents=True, exist_ok=True)
    completed, missing, resumed = {}, [], 0
    stale = 0
    for case in cases:
        path = _checkpoint_path(directory, identity, case["name"])
        saved = None
        if resume and path.exists():
            try:
                saved = _load_checkpoint(path, identity, case)
            except ValueError:
                # Execution evidence remains bound to the exact source that
                # produced it.  A semantic revalidation cannot turn a result
                # from another source revision into a current execution.
                previous = read_json(path)
                if (previous.get("format") != CHECKPOINT_VERSION
                        or previous.get("case_sha256") != spec_digest(case)):
                    raise
        if saved is None:
            missing.append(case)
        else:
            completed[case["name"]] = saved
            resumed += 1
    if workers == 1:
        compiler = CoherentICCompiler()
        for case in missing:
            result = run_host_case(case, compiler=compiler)
            _save_checkpoint(_checkpoint_path(directory, identity, case["name"]),
                             identity, case, result)
            completed[case["name"]] = result
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_worker, case): case for case in missing}
            for future in as_completed(futures):
                case, result = future.result()
                _save_checkpoint(_checkpoint_path(directory, identity, case["name"]),
                                 identity, case, result)
                completed[case["name"]] = result
    rows = [completed[case["name"]] for case in cases]
    result = {
        "format": VERSION,
        "mode": "host-only",
        "bindings": {
            "matrix": cases,
            "matrix_sha256": spec_digest(cases),
            "host_source": source,
            "budget": BUDGET,
            "policies": [list(row) for row in POLICIES],
        },
        "host": rows,
        "counts": {
            "cases": len(rows),
            "passed": sum(row["status"] == "passed" for row in rows),
            "resumed": resumed,
            "stale_source_revalidated": stale,
            "new": len(missing),
        },
        "status": "passed" if all(row["status"] == "passed" for row in rows)
        else "not-accepted",
        "scope": ("complete frozen host matrix; native M15 comparison is recorded "
                  "separately when its runtime is available"),
    }
    return result


def _validate_saved_case(row, case):
    _require(isinstance(row, dict)
             and row.get("format") == "M16-HOST-CASE-1"
             and row.get("case") == case["name"]
             and row.get("matrix_case_sha256") == spec_digest(case)
             and row.get("schedule") == _schedule(case).to_dict()
             and row.get("status") == "passed"
             and row.get("expected_results") == expected_observables(case)
             and len(row.get("stages", ())) == _case_length(case),
             f"stale host checkpoint is not semantically valid for {case['name']}")
    expected = expected_observables(case)
    decoded = [result for result in expected if result is not None]
    _require(row.get("observed_results") == expected
             and row.get("decoded_results") == decoded,
             f"stale host checkpoint result differs for {case['name']}")
    for stage in row["stages"]:
        if stage["status"] == "passed":
            _require(stage.get("decoded_result") == stage.get("expected_result")
                     and isinstance(stage.get("initial_graph_sha256"), str)
                     and len(stage["initial_graph_sha256"]) == 64
                     and isinstance(stage.get("terminal_graph_sha256"), str)
                     and len(stage["terminal_graph_sha256"]) == 64,
                     f"stale host checkpoint graph evidence differs for {case['name']}")
            validate_interaction_digest(
                stage["interaction_digest"],
                steps=stage["primitive_interactions"])
        else:
            _require(stage["status"] == "skipped",
                     f"stale host checkpoint has a failed stage for {case['name']}")
    passed = [stage for stage in row["stages"] if stage["status"] == "passed"]
    _require(row.get("completion_stages") == len(decoded)
             and row.get("trailing_clean") is True
             and row.get("initial_cells") == passed[0].get("initial_cells")
             and row.get("primitive_interactions")
             == sum(stage["primitive_interactions"] for stage in passed)
             and row.get("peak_live_cells")
             == max(stage["peak_live_cells"] for stage in passed)
             and row.get("runtime_cells_allocated")
             == sum(stage["runtime_cells_allocated"] for stage in passed)
             and row.get("total_symbolic_cells_allocated")
             == sum(stage["total_symbolic_cells_allocated"]
                    for stage in passed),
             f"host resource totals differ for {case['name']}")
    for stage in passed:
        _require(stage.get("total_symbolic_cells_allocated")
                 == stage.get("initial_cells")
                 + stage.get("runtime_cells_allocated")
                 and stage.get("peak_live_cells") <= BUDGET["max_cells"],
                 f"host stage allocation evidence differs for {case['name']}")
    return True


def _worker(case):
    return case, run_host_case(case, compiler=CoherentICCompiler())


def _load_library():
    from ic_result_controlled_library import load_control_library

    return load_control_library(LIBRARY)


def _native_terminal_reference(compiler, expected):
    """Independently reconstruct the whole expected native terminal graph."""
    from ic_observation_contracts import value_spec

    terminal = Net()
    for index, result in enumerate(expected):
        graph = (value_spec("A", False) if result is None
                 else GraphSpec.from_net(
                     compiler.compile(*source_result_graph(tuple(result)))))
        graph.instantiate(terminal, {
            graph.boundaries[0]: terminal.boundary(f"TASK_{index}_OUT")})
    compiler.code_spec.instantiate(
        terminal, {"ROOT": terminal.boundary("LIBRARY")})
    value_spec("A", expected[-1] is not None and expected[-1][0] == "SQ").instantiate(
        terminal, {"ROOT": terminal.boundary("NEXT_ENABLE")})
    terminal.link(loop(terminal), terminal.boundary("DONE"))
    terminal.check()
    return terminal


def _native_built_reference(compiler, numbers, length):
    """Reconstruct the exact initial native chain without executing it."""
    from ic_m15_runtime import build_dataflow

    _require(isinstance(numbers, list) and len(numbers) == 1
             and type(numbers[0]) is int and numbers[0] >= 0,
             "saved native evidence has invalid installed numbers")
    _require(type(length) is int and 1 <= length <= 3,
             "saved native evidence has an invalid chain length")
    built = build_dataflow(numbers[0], length, compiler=compiler,
                           library=_load_library())
    _require(built.initial == numbers[0] and built.length == length
             and len(built.stages) == length
             and len(built.stage_cells) == length,
             "reconstructed native graph differs from the saved chain")
    return built


def validate_native_trace(evidence, interactions):
    """Validate contiguous native batch coverage without retaining pair bytes."""
    _require(isinstance(evidence, dict)
             and evidence.get("format") == "ordered-u32-le-active-pair-batches-v1",
             "unknown M15 native trace format")
    _require(evidence.get("interactions") == interactions,
             "M15 trace and resource interaction counts differ")
    batches, start = evidence.get("batches"), 0
    _require(isinstance(batches, list), "M15 native trace has no batch list")
    batch_size = None
    for index, entry in enumerate(batches):
        _require(isinstance(entry, dict)
                 and set(entry) == {"start", "stop", "sha256"},
                 "invalid M15 native trace batch fields")
        width = entry["stop"] - entry["start"]
        _require(entry["start"] == start and width > 0,
                 "M15 native trace batches omit, overlap, or reorder steps")
        if batch_size is None:
            batch_size = width
        _require(width == batch_size or index == len(batches) - 1 and width <= batch_size,
                 "M15 native trace batch size changed")
        _require(isinstance(entry["sha256"], str) and len(entry["sha256"]) == 64,
                 "invalid M15 native trace batch digest")
        start = entry["stop"]
    _require(start == interactions, "M15 native trace batches do not cover the stream")
    if interactions:
        _require(batches, "nonempty M15 native execution has no trace batches")
    return True


def _validate_native_resource_evidence(row, expected):
    """Check saved native stage, allocation, and terminal resource evidence."""
    _require(type(row.get("terminal_cells")) is int,
             f"saved native terminal cell count differs for {row.get('case')}")
    _require(type(row.get("initial_cells")) is int
             and type(row.get("peak_live_cells")) is int
             and type(row.get("runtime_cells_allocated")) is int
             and type(row.get("total_symbolic_cells_allocated")) is int
             and row.get("total_symbolic_cells_allocated")
             == row.get("initial_cells")
             + row.get("runtime_cells_allocated")
             and row.get("peak_live_cells") <= BUDGET["max_cells"],
             f"saved native allocation evidence differs for {row.get('case')}")
    stages = row.get("stages")
    _require(isinstance(stages, list)
             and len(stages) == len(expected),
             f"saved native stage evidence differs for {row.get('case')}")
    stage_cells = row.get("stage_cell_counts")
    _require(isinstance(stage_cells, list) and len(stage_cells) == len(stages)
             and all(type(value) is int and value > 0 for value in stage_cells),
             f"saved native stage construction evidence differs for {row.get('case')}")
    for index, (stage, result) in enumerate(zip(stages, expected)):
        _require(stage.get("index") == index
                 and stage.get("status")
                 == ("passed" if result is not None else "skipped")
                 and stage.get("expected_result") == result
                 and stage.get("decoded_result") == result
                 and stage.get("stage_cells") == stage_cells[index],
                 f"saved native stage evidence differs for {row.get('case')}")
        if result is None:
            _require(stage.get("activation_step") is None
                     and stage.get("completion_step") is None,
                     f"saved native skipped stage has activity for {row.get('case')}")
        else:
            _require(type(stage.get("activation_step")) is int
                     and type(stage.get("completion_step")) is int
                     and stage["activation_step"] < stage["completion_step"],
                     f"saved native enabled stage has no completion for {row.get('case')}")
    return True


def _validate_saved_native_events_and_stages(row, case):
    """Validate the saved event stream and its derived stage/handoff rows."""
    expected = expected_observables(case)
    audit = _validate_native_events(row.get("native_events"), expected)
    _require(row.get("handoffs") == audit["handoffs"],
             f"saved native handoffs differ for {case['name']}")
    _validate_native_resource_evidence(row, expected)
    for index, stage in enumerate(row["stages"]):
        _require(stage.get("activation_step")
                 == audit["activated"].get(index, {}).get("step")
                 and stage.get("completion_step")
                 == audit["completed"].get(index, {}).get("step")
                 and stage.get("advance_step")
                 == audit["advanced"].get(index, {}).get("step")
                 and stage.get("mirror_constructors")
                 == audit["mirrored"][index],
                 f"saved native stage events differ for {case['name']}")
    return True


def _validate_native_events(events, expected):
    """Validate the ordered native event semantics and return handoffs."""
    _require(isinstance(events, list), "M15 run record has no native events")
    completed, activated, advanced = {}, {}, {}
    mirrored = [[] for _ in expected]
    last_step = 0
    for event in events:
        _require(isinstance(event, dict)
                 and set(event) == {"stage", "kind", "symbol", "step"},
                 "invalid M15 native event")
        index, kind, step = event["stage"], event["kind"], event["step"]
        _require(type(index) is int and 0 <= index < len(expected)
                 and type(step) is int and step > last_step,
                 "M15 native events are out of order or outside the chain")
        last_step = step
        if kind == "activation":
            _require(index not in activated and expected[index] is not None,
                     "M15 activated a skipped stage or activated twice")
            _require((index == 0 or index - 1 in advanced)
                     and (index == 0 or completed[index - 1]["symbol"] == "SQ")
                     and (index == 0 or completed[index - 1]["step"] < step),
                     "M15 activation is not in sequential SQ handoff order")
            activated[index] = event
        elif kind == "mirror-constructor":
            _require(index in activated and index not in completed
                     and event["symbol"] in ("S", "Z"),
                     "M15 mirror constructor lies outside an active stage")
            mirrored[index].append(event["symbol"])
        elif kind == "completion":
            _require(index not in completed and index in activated
                     and expected[index][0] == event["symbol"],
                     "M15 result completion differs from the recurrence")
            completed[index] = event
        elif kind == "advance":
            _require(index not in advanced
                     and (index == 0 or index - 1 in advanced)
                     and (index in completed or expected[index] is None),
                     "M15 advanced an enabled stage before completing it")
            advanced[index] = event
        else:
            raise ValueError("unknown M15 native event kind")
    enabled = {index for index, result in enumerate(expected) if result is not None}
    _require(set(activated) == set(completed) == enabled,
             "M15 native events omit an enabled stage or include a skipped stage")
    _require(set(advanced) == set(range(len(expected))),
             "M15 native cleanup did not advance every prewired stage")
    _require([index for index, _ in sorted(
                 activated.items(), key=lambda item: item[1]["step"])]
             == sorted(activated)
             and [index for index, _ in sorted(
                 completed.items(), key=lambda item: item[1]["step"])]
             == sorted(completed)
             and [index for index, _ in sorted(
                 advanced.items(), key=lambda item: item[1]["step"])]
             == list(range(len(expected))),
             "M15 native events are not in stage order")
    for index, wanted in enumerate(expected):
        if wanted is None:
            _require(not mirrored[index],
                     "M15 mirrored a numeral after BR termination")
        elif index + 1 < len(expected) and wanted[0] == "SQ":
            _require(mirrored[index] == ["S"] * wanted[1] + ["Z"],
                     "M15 handoff constructors differ from the SQ result")
        else:
            _require(not mirrored[index],
                     "M15 mirrored a result without a following SQ handoff")
    handoffs = []
    for index, result in enumerate(expected[:-1]):
        if result is not None and result[0] == "SQ" and expected[index + 1] is not None:
            handoffs.append({
                "from": index,
                "to": index + 1,
                "value": result[1],
                "complete_step": completed[index]["step"],
                "activation_step": activated[index + 1]["step"],
            })
    return {"activated": activated, "completed": completed,
            "advanced": advanced, "mirrored": mirrored,
            "handoffs": handoffs}


def _native_stage_rows(built, events, expected):
    audit = _validate_native_events(events, expected)
    activated, completed = audit["activated"], audit["completed"]
    advanced, mirrored = audit["advanced"], audit["mirrored"]
    rows = []
    for index, wanted in enumerate(expected):
        metadata = built.stages[index]
        rows.append({
            "index": index,
            "status": "passed" if wanted is not None else "skipped",
            "expected_result": wanted,
            "decoded_result": wanted,
            "activation_step": activated.get(index, {}).get("step"),
            "completion_step": completed.get(index, {}).get("step"),
            "advance_step": advanced.get(index, {}).get("step"),
            "grant_gate": metadata.get("activation"),
            "advance_gate": metadata.get("advance"),
            "completion_gates": metadata.get("completion"),
            "mirror_constructors": mirrored[index],
            "stage_cells": len(built.stage_cells[index]),
        })
    return rows


def run_native_case(case, *, library=None, compiler=None):
    """Run one native M15 case and independently validate its evidence."""
    from ic_m15_runtime import build_dataflow, run_dataflow

    compiler = compiler or CoherentICCompiler()
    library = library or _load_library()
    schedule = _schedule(case)
    expected = expected_observables(case)
    number, length = _case_number(case), _case_length(case)
    started = perf_counter()
    built = build_dataflow(number, length, compiler=compiler, library=library)
    if built.initial != number or built.length != length:
        raise ValueError("M15 built dataflow differs from the frozen case")
    if len(built.stages) != length or len(built.stage_cells) != length:
        raise ValueError("M15 built graph omits a frozen stage")
    initial_cells = len(built.net.nodes)
    initial = GraphSpec.from_net(built.net)
    if sum(len(cells) for cells in built.stage_cells) == 0:
        raise ValueError("M15 stage_cells contain no construction evidence")
    _require(isinstance(built.initial_categories, dict) and built.initial_categories,
             "M15 initial_categories are empty")
    record = run_dataflow(built, schedule, compiler=compiler, budget=BUDGET)
    wall = perf_counter() - started
    _require(record.get("status") == "passed"
             and record.get("same_complete_terminal") is True,
             f"M15 native run failed for {case['name']}")
    observables = record.get("observables")
    _require(isinstance(observables, dict)
             and observables.get("results") == expected,
             "M15 observables differ from the independent recurrence")
    termination = next((index for index, row in enumerate(expected)
                        if row is not None and row[0] == "BR"), None)
    _require(observables.get("termination_stage") == termination,
             "M15 termination stage differs from the recurrence")
    resources = record.get("resources")
    _require(isinstance(resources, dict)
             and resources.get("initial_cells") == initial_cells
             and resources.get("schedule") == schedule.to_dict(),
             "M15 resource record differs from its built graph or schedule")
    if resources.get("runtime_cells_allocated") is None:
        raise ValueError("M15 did not expose cumulative native allocations")
    interactions = resources.get("primitive_interactions")
    validate_native_trace(record.get("trace"), interactions)
    target = _native_terminal_reference(compiler, expected)
    target_digest = spec_digest(GraphSpec.from_net(target).to_dict())
    final_spec = record.get("final_graph")
    _require(final_spec is not None,
             "M15 must expose its exact final graph for independent comparison")
    final_graph = (final_spec if isinstance(final_spec, GraphSpec)
                   else GraphSpec.from_dict(final_spec))
    final_payload = (GraphSpec.from_net(final_graph.instantiate()).to_dict()
                     if isinstance(final_spec, GraphSpec) else final_spec)
    _require(isinstance(final_graph, GraphSpec)
             and port_graph_isomorphic(final_graph.instantiate(), target),
             "M15 final graph differs from M16's independent terminal reference")
    _require(record.get("final_graph_sha256") == spec_digest(final_payload),
             "M15 final graph digest differs from the exposed graph")
    _require(record.get("terminal_reference_sha256") == target_digest,
             "M15 terminal reference digest differs from M16's reference")
    _require(record.get("initial_graph_sha256") == spec_digest(initial.to_dict()),
             "M15 initial graph digest differs from its built graph")
    stages = _native_stage_rows(built, record.get("native_events"), expected)
    handoffs = record.get("handoffs")
    _require(isinstance(handoffs, list), "M15 run record has no handoff evidence")
    _require(len(handoffs) == sum(row is not None and row[0] == "SQ"
                                  for row in expected[:-1]),
             "M15 handoff count differs from the expected SQ chain")
    _require(handoffs == _validate_native_events(
        record.get("native_events"), expected)["handoffs"],
        "M15 handoff evidence differs from its native events")
    return {
        "format": "M16-NATIVE-CASE-1",
        "case": case["name"],
        "matrix_case_sha256": spec_digest(case),
        "numbers": [number],
        "length": length,
        "schedule": schedule.to_dict(),
        "status": "passed",
        "expected_results": expected,
        "decoded_results": observables["results"][
            :sum(row is not None for row in expected)],
        "observed_results": observables["results"],
        "completion_stages": sum(row is not None for row in expected),
        "termination_stage": termination,
        "stages": stages,
        "initial_cells": initial_cells,
        "initial_graph": initial.to_dict(),
        "initial_graph_sha256": record["initial_graph_sha256"],
        "terminal_cells": resources["final_cells"],
        "terminal_graph_sha256": record["final_graph_sha256"],
        "terminal_reference_sha256": target_digest,
        "same_complete_terminal": True,
        "final_graph": record["final_graph"],
        "primitive_interactions": interactions,
        "peak_live_cells": resources["peak_live_cells"],
        "runtime_cells_allocated": resources["runtime_cells_allocated"],
        "total_symbolic_cells_allocated":
            resources.get("total_symbolic_cells_allocated"),
        "native_events": record["native_events"],
        "handoffs": handoffs,
        "stage_cell_counts": [len(cells) for cells in built.stage_cells],
        "construction_seconds": built.construction_seconds,
        "host_seconds": record.get("host_seconds"),
        "wall_seconds": wall,
        "trace": record["trace"],
    }


def _native_source_binding():
    rows = [{"path": name, "sha256": _file_sha256(ROOT / name)}
            for name in NATIVE_SOURCES]
    return {"files": rows, "sha256": spec_digest(rows)}


def _native_library_binding():
    """Bind the actual native gate artifact used to build every case."""
    return {"path": LIBRARY.name, "sha256": _file_sha256(LIBRARY)}


def run_native_matrix(*, workers=1, checkpoint=NATIVE_CHECKPOINT, resume=True):
    """Run or resume all native cases without retaining full pair streams."""
    cases = matrix()
    source = _native_source_binding()
    identity = {
        "version": "M16-NATIVE-CHECKPOINT-1",
        "matrix_sha256": spec_digest(cases),
        "native_source_sha256": source["sha256"],
        "budget": BUDGET,
    }
    directory = Path(checkpoint)
    directory.mkdir(parents=True, exist_ok=True)
    if type(workers) is not int or workers <= 0:
        raise ValueError("native worker count must be positive")
    library, compiler = _load_library(), CoherentICCompiler()
    rows, missing, resumed, new = {}, [], 0, 0
    for case in cases:
        path = _checkpoint_path(directory, identity, case["name"])
        saved = read_json(path) if resume and path.exists() else None
        if saved is not None:
            row = saved.get("result")
            normalized = False
            if (isinstance(row, dict)
                    and row.get("decoded_results") is not None
                    and len(row.get("decoded_results", ())) != row.get("completion_stages")):
                row["decoded_results"] = row["decoded_results"][
                    :row["completion_stages"]]
                normalized = True
            valid_identity = (saved.get("identity") == identity
                    and saved.get("case_sha256") == spec_digest(case)
                    and saved.get("result_sha256") == spec_digest(row)
                    and isinstance(row, dict)
                    and row.get("status") == "passed"
                    and row.get("matrix_case_sha256") == spec_digest(case)
                    and row.get("expected_results") == expected_observables(case))
            if valid_identity:
                _validate_saved_native(row, case, compiler)
                resumed += 1
                if normalized:
                    saved["result_sha256"] = spec_digest(row)
                    temporary = path.with_name(path.name + ".tmp")
                    write_json(temporary, saved)
                    os.replace(temporary, path)
            else:
                # A source edit invalidates execution evidence even when the
                # old result still satisfies the current semantic checks.
                # Native checkpoints must be produced by the exact bound
                # source, so a stale identity is always rerun.
                missing.append(case)
        else:
            missing.append(case)
            continue
        rows[case["name"]] = row
    if workers == 1:
        for case in missing:
            row = run_native_case(case, library=library, compiler=compiler)
            path = _checkpoint_path(directory, identity, case["name"])
            payload = {
                "format": "M16-NATIVE-CHECKPOINT-1",
                "identity": identity,
                "case_sha256": spec_digest(case),
                "result_sha256": spec_digest(row),
                "result": row,
            }
            temporary = path.with_name(path.name + ".tmp")
            write_json(temporary, payload)
            os.replace(temporary, path)
            new += 1
            rows[case["name"]] = row
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_native_worker, case): case
                       for case in missing}
            for future in as_completed(futures):
                case, row = future.result()
                path = _checkpoint_path(directory, identity, case["name"])
                payload = {
                    "format": "M16-NATIVE-CHECKPOINT-1",
                    "identity": identity,
                    "case_sha256": spec_digest(case),
                    "result_sha256": spec_digest(row),
                    "result": row,
                }
                temporary = path.with_name(path.name + ".tmp")
                write_json(temporary, payload)
                os.replace(temporary, path)
                rows[case["name"]] = row
                new += 1
    return {
        "bindings": {
            "matrix": cases,
            "matrix_sha256": spec_digest(cases),
            "native_source": source,
            "budget": BUDGET,
        },
        "native": [rows[case["name"]] for case in cases],
        "counts": {"cases": len(rows), "resumed": resumed, "new": new},
        "status": ("passed" if all(row["status"] == "passed"
                                   for row in rows.values()) else "not-accepted"),
    }


def _native_worker(case):
    return case, run_native_case(
        case, library=_load_library(), compiler=CoherentICCompiler())


def _validate_saved_native(row, case, compiler):
    expected = expected_observables(case)
    completion_stages = sum(result is not None for result in expected)
    completed_prefix = expected[:completion_stages]
    _require(isinstance(row, dict)
             and row.get("format") == "M16-NATIVE-CASE-1"
             and row.get("case") == case["name"]
             and row.get("matrix_case_sha256") == spec_digest(case)
             and row.get("schedule") == _schedule(case).to_dict()
             and row.get("status") == "passed"
             and row.get("expected_results") == expected
             and row.get("decoded_results") == completed_prefix
             and row.get("observed_results") == expected
             and row.get("completion_stages") == completion_stages
             and row.get("termination_stage")
             == next((index for index, result in enumerate(expected)
                      if result is not None and result[0] == "BR"), None)
             and row.get("same_complete_terminal") is True,
             f"saved native evidence differs for {case['name']}")
    validate_native_trace(row.get("trace"), row.get("primitive_interactions"))
    _validate_saved_native_events_and_stages(row, case)
    final = row.get("final_graph")
    _require(isinstance(final, dict)
             and row.get("terminal_graph_sha256") == spec_digest(final),
             f"saved native final graph differs for {case['name']}")
    if row.get("initial_graph") is not None:
        _require(isinstance(row["initial_graph"], dict)
                 and row.get("initial_graph_sha256")
                 == spec_digest(row["initial_graph"]),
                 f"saved native initial graph differs for {case['name']}")
    else:
        # Earlier checkpoints retained the initial digest but not its syntax.
        _require(isinstance(row.get("initial_graph_sha256"), str),
                 f"saved native initial graph digest is absent for {case['name']}")
    initial = row.get("initial_graph")
    if initial is not None:
        built = _native_built_reference(
            compiler, row.get("numbers"), row.get("length"))
        _require(port_graph_isomorphic(
            GraphSpec.from_dict(initial).instantiate(), built.net),
            f"saved native initial graph differs for {case['name']}")
        _require(row.get("stage_cell_counts")
                 == [len(cells) for cells in built.stage_cells],
                 f"saved native stage cells differ for {case['name']}")
    target = _native_terminal_reference(compiler, expected)
    _require(port_graph_isomorphic(GraphSpec.from_dict(final).instantiate(), target),
             f"saved native graph is not the terminal reference for {case['name']}")
    return True


def _compare_case(native, host):
    for key in ("case", "length", "schedule", "expected_results",
                "decoded_results", "observed_results", "termination_stage",
                "completion_stages"):
        if native[key] != host[key]:
            raise ValueError(f"native and host {key} differ for {native['case']}")
    if len(native.get("stages", ())) != len(host.get("stages", ())):
        raise ValueError("native and host stage counts differ")
    for native_stage, host_stage in zip(native["stages"], host["stages"]):
        if native_stage["status"] != host_stage["status"]:
            raise ValueError("native and host stage statuses differ")
        if native_stage["decoded_result"] != host_stage["decoded_result"]:
            raise ValueError("native and host stage results differ")
    return True


def _report_archive_binding(report):
    """Return the normalized report body that the trace archive binds."""
    normalized = _normalized_report(report)
    bindings = normalized.get("bindings")
    if isinstance(bindings, dict):
        bindings.pop("trace_archive_sha256", None)
    return normalized


def _report_archive_core(archive):
    _require(isinstance(archive, dict), "M16 trace archive is not a mapping")
    missing = set(TRACE_ARCHIVE_CORE_KEYS) - set(archive)
    _require(not missing, "M16 trace archive omits a core field")
    return {key: archive[key] for key in TRACE_ARCHIVE_CORE_KEYS}


def build_report(*, workers=1, native=True, fresh=False):
    """Build the report from durable host evidence and M15 native runs."""
    host_report = run_host_matrix(workers=workers, resume=not fresh)
    if not native:
        return host_report
    cases = matrix()
    native_started = perf_counter()
    native_report = run_native_matrix(workers=workers, resume=not fresh)
    native_elapsed = perf_counter() - native_started
    native_rows = native_report["native"]
    host_by_name = {row["case"]: row for row in host_report["host"]}
    comparisons = []
    for native_row in native_rows:
        host_row = host_by_name[native_row["case"]]
        comparisons.append({
            "case": native_row["case"],
            "same_results": _compare_case(native_row, host_row),
        })
    report = {
        "format": VERSION,
        "bindings": {
            **host_report["bindings"],
            "native_source": native_report["bindings"]["native_source"],
            "native_library": _native_library_binding(),
        },
        "host": host_report["host"],
        "native": native_rows,
        "counts": {
            "host": host_report["counts"],
            "native": native_report["counts"],
        },
        "comparisons": comparisons,
        "timing": {
            "workers": workers,
            "native_batch_seconds": native_elapsed,
            "scope": ("elapsed wall time of run_native_matrix, including "
                      "construction, primitive execution, readout, and "
                      "terminal validation"),
        },
        "status": ("passed" if all(row["status"] == "passed" for row in native_rows)
                   and all(row["same_results"] for row in comparisons)
                   else "not-accepted"),
        "scope": ("host per-stage reconstruction versus native M15 dataflow on "
                  "the complete frozen matrix"),
    }
    report["bindings"]["trace_archive_sha256"] = spec_digest(
        _report_archive_core(trace_archive(report)))
    return report


def _verify_host_saved(saved):
    if saved.get("format") != VERSION or saved.get("mode") != "host-only":
        raise ValueError("unknown M16 host report format")
    cases = matrix()
    source = host_source_binding()
    if saved["bindings"].get("matrix_sha256") != spec_digest(cases):
        raise ValueError("M16 host report matrix binding differs")
    saved_source = saved["bindings"].get("host_source", {}).get("sha256")
    current_source = source["sha256"]
    _require(isinstance(saved_source, str) and len(saved_source) == 64,
             "M16 host report has no source binding")
    rows = saved.get("host")
    if not isinstance(rows, list) or len(rows) != len(cases):
        raise ValueError("M16 host report omits a case")
    by_name = {row.get("case"): row for row in rows}
    if len(by_name) != len(rows):
        raise ValueError("M16 host report duplicates a case")
    for case in cases:
        row = by_name.get(case["name"])
        if row is None:
            raise ValueError("M16 host report omits a frozen case")
        if row.get("matrix_case_sha256") != spec_digest(case):
            raise ValueError("M16 host report case binding differs")
        if row.get("expected_results") != expected_observables(case):
            raise ValueError("M16 host report expected sequence differs")
        if row.get("status") != "passed":
            raise ValueError("M16 host report contains a failed case")
        if len(row.get("stages", ())) != _case_length(case):
            raise ValueError("M16 host report stage count differs")
        for stage in row["stages"]:
            if stage["status"] == "passed":
                validate_interaction_digest(
                    stage["interaction_digest"],
                    steps=stage["primitive_interactions"])
    if saved.get("status") != "passed":
        raise ValueError("M16 host report is not accepted")
    if saved_source != current_source:
        raise ValueError("M16 host report host source binding is stale")
    return {"source_current": saved_source == current_source,
            "saved_source_sha256": saved_source,
            "current_source_sha256": current_source}


def _verify_report_saved(saved, *, rerun=False, workers=1):
    if saved.get("format") != VERSION or saved.get("mode") is not None:
        raise ValueError("unknown M16 end-to-end report format")
    if saved.get("status") != "passed":
        raise ValueError("M16 end-to-end report is not accepted")
    host = saved.get("host")
    native = saved.get("native")
    if not isinstance(host, list) or not isinstance(native, list):
        raise ValueError("M16 end-to-end report omits a path")
    if len(host) != 54 or len(native) != 54:
        raise ValueError("M16 end-to-end report does not cover the frozen matrix")
    cases = matrix()
    if saved.get("bindings", {}).get("matrix_sha256") != spec_digest(cases):
        raise ValueError("M16 report matrix binding differs")
    host_by_name = {row.get("case"): row for row in host}
    native_by_name = {row.get("case"): row for row in native}
    if set(host_by_name) != {case["name"] for case in cases}:
        raise ValueError("M16 report host cases differ from the matrix")
    if set(native_by_name) != {case["name"] for case in cases}:
        raise ValueError("M16 report native cases differ from the matrix")
    saved_native_source = saved.get("bindings", {}).get("native_source")
    current_native_source = _native_source_binding()
    _require(isinstance(saved_native_source, dict)
             and isinstance(saved_native_source.get("sha256"), str),
             "M16 report native source binding is absent")
    if saved_native_source != current_native_source:
        raise ValueError("M16 report native source binding is stale")
    _require(saved.get("bindings", {}).get("native_library")
             == _native_library_binding(),
             "M16 report native library binding is stale")
    current_host_source = host_source_binding()["sha256"]
    saved_host_source = saved.get("bindings", {}).get("host_source", {}).get("sha256")
    if saved_host_source != current_host_source:
        raise ValueError("M16 report host source binding is stale")
    expected_comparisons = [{"case": case["name"], "same_results": True}
                            for case in cases]
    if saved.get("comparisons") != expected_comparisons:
        raise ValueError("M16 saved comparisons differ from recomputed evidence")
    compiler = CoherentICCompiler()
    for case in cases:
        host_row = host_by_name[case["name"]]
        native_row = native_by_name[case["name"]]
        _validate_saved_case(host_row, case)
        _validate_saved_native(native_row, case, compiler)
        _compare_case(native_row, host_row)
    if (saved.get("counts", {}).get("host", {}).get("cases") != 54
            or saved.get("counts", {}).get("host", {}).get("passed") != 54
            or saved.get("counts", {}).get("native", {}).get("cases") != 54):
        raise ValueError("M16 saved case counts differ from the frozen matrix")
    if not rerun:
        return True
    rebuilt = build_report(workers=workers, native=True, fresh=True)
    if (_report_archive_binding(rebuilt) != _report_archive_binding(saved)
            or trace_archive(rebuilt) != trace_archive(saved)):
        raise ValueError("M16 full rerun differs from the saved report")
    return True


def _normalized_report(report):
    """Remove wall-clock measurements and per-run counters for replay equality."""
    def normalize(value):
        if isinstance(value, dict):
            return {key: normalize(item) for key, item in value.items()
                    if key not in {"timing", "host_seconds", "wall_seconds",
                                   "construction_seconds", "execution_seconds",
                                   "decode_seconds", "cleanup_seconds",
                                   "stage_seconds", "resumed", "new",
                                   "stale_source_revalidated"}}
        if isinstance(value, list):
            return [normalize(item) for item in value]
        return value
    return normalize(report)


def trace_archive(report):
    """Package exact per-case interaction digests with replay instructions."""
    _require(isinstance(report, dict)
             and report.get("status") == "passed"
             and report.get("mode") is None,
             "a trace archive requires an accepted end-to-end report")
    host = {row["case"]: row for row in report["host"]}
    native = {row["case"]: row for row in report["native"]}
    cases = []
    for case in matrix():
        name = case["name"]
        host_row, native_row = host[name], native[name]
        cases.append({
            "case": name,
            "matrix_case_sha256": spec_digest(case),
            "host_stages": [{
                "index": stage["index"],
                "status": stage["status"],
                "interaction_digest": stage.get("interaction_digest"),
            } for stage in host_row["stages"]],
            "native": {
                "trace": native_row["trace"],
                "native_events": native_row["native_events"],
                "handoffs": native_row["handoffs"],
            },
        })
    archive = {
        "format": "M16-REPLAY-TRACE-ARCHIVE-v2",
        "report_sha256": spec_digest(_report_archive_binding(report)),
        "matrix_sha256": spec_digest(matrix()),
        "replay": {
            "command": "python -m ic_m16 --verify-report results/m16_end_to_end.json.gz --rerun",
            "checkpoint_command": "python -m ic_m16 --verify-report results/m16_end_to_end.json.gz",
            "trace_archive": TRACE_ARCHIVE.name,
        },
        "cases": cases,
        "scope": ("compact interaction digests and native event timing; "
                  "no full pair stream retained"),
    }
    return archive


def validate_trace_archive(archive, report):
    _require(isinstance(archive, dict)
             and archive.get("format") == "M16-REPLAY-TRACE-ARCHIVE-v2",
             "unknown M16 trace archive format")
    _require(archive.get("report_sha256")
             == spec_digest(_report_archive_binding(report)),
             "M16 trace archive report binding differs")
    _require(report.get("bindings", {}).get("trace_archive_sha256")
             == spec_digest(_report_archive_core(archive)),
             "M16 report trace archive binding differs")
    _require(archive.get("matrix_sha256") == spec_digest(matrix()),
             "M16 trace archive matrix binding differs")
    rows = archive.get("cases")
    _require(isinstance(rows, list) and len(rows) == 54,
             "M16 trace archive omits a case")
    host = {row["case"]: row for row in report["host"]}
    native = {row["case"]: row for row in report["native"]}
    seen = set()
    for entry in rows:
        name = entry.get("case")
        _require(name in host and name in native,
                 "M16 trace archive names an unknown case")
        _require(name not in seen, "M16 trace archive duplicates a case")
        seen.add(name)
        case = next(row for row in matrix() if row["name"] == name)
        _require(entry.get("matrix_case_sha256") == spec_digest(case),
                 "M16 trace archive case binding differs")
        _require(entry.get("host_stages") == [{
            "index": stage["index"], "status": stage["status"],
            "interaction_digest": stage.get("interaction_digest"),
        } for stage in host[name]["stages"]],
                 "M16 trace archive host stages differ from report")
        _require(entry.get("native") == {
            "trace": native[name]["trace"],
            "native_events": native[name]["native_events"],
            "handoffs": native[name]["handoffs"],
        }, "M16 trace archive native evidence differs from report")
    _require(seen == {case["name"] for case in matrix()},
             "M16 trace archive omits a frozen case")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-only", action="store_true")
    parser.add_argument("--native-only", action="store_true")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--verify-report", type=Path)
    parser.add_argument("--rerun", action="store_true",
                        help="independently rerun host and native evidence")
    parser.add_argument("--fresh", action="store_true",
                        help="ignore valid durable host case checkpoints")
    args = parser.parse_args()
    if args.verify_report:
        saved = read_json(args.verify_report)
        if saved.get("mode") == "host-only":
            verification = _verify_host_saved(saved)
            print("PASS: M16 host-only report bindings and trace coverage")
            if not verification["source_current"]:
                print("NOTE: host source changed since this report; "
                      "completed case checkpoints remain replayable")
        else:
            archive_path = TRACE_ARCHIVE
            if archive_path.exists():
                validate_trace_archive(read_json(archive_path), saved)
            else:
                raise ValueError("M16 replay trace archive is missing")
            _verify_report_saved(saved, rerun=args.rerun,
                                 workers=args.workers)
            print("PASS: M16 report bindings and acceptance")
            if args.rerun:
                print("PASS: M16 complete host and native rerun matched")
        return
    if args.host_only:
        result = run_host_matrix(workers=args.workers, resume=not args.fresh)
        write_json(args.report or HOST_REPORT, result)
        print(json.dumps({"status": result["status"], **result["counts"]},
                         sort_keys=True))
        if result["status"] != "passed":
            raise SystemExit("NOT ACCEPTED: M16 host baseline failed")
        return
    if args.native_only:
        result = run_native_matrix(workers=args.workers, resume=not args.fresh)
        write_json(args.report or NATIVE_REPORT, result)
        print(json.dumps({"status": result["status"], **result["counts"]},
                         sort_keys=True))
        if result["status"] != "passed":
            raise SystemExit("NOT ACCEPTED: M16 native matrix failed")
        return
    result = build_report(workers=args.workers, native=True, fresh=args.fresh)
    write_json(args.report or REPORT, result)
    if result["status"] == "passed":
        write_json(TRACE_ARCHIVE, trace_archive(result))
    print(json.dumps({"status": result["status"], "host": len(result["host"]),
                      "native": len(result["native"])}, sort_keys=True))
    if result["status"] != "passed":
        raise SystemExit("NOT ACCEPTED: M16 native comparison failed")


if __name__ == "__main__":
    main()
