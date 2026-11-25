"""Exact IR-class replay for the M12 full-domain proof."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from time import perf_counter

from ic_m10_verify import require

import ic_m10_core as core
import ic_m10_search as search


METRIC_KEYS = (
    "compile_calls",
    "graph_constructions",
    "execution_calls",
    "complete_replays",
    "fifo_steps",
    "prefix_replays",
    "prefix_steps",
    "incorrect_replays",
    "budget_cutoffs",
)
TIME_KEYS = ("compile_seconds", "construction_seconds", "execution_seconds")


def _metrics():
    return {**dict.fromkeys(METRIC_KEYS, 0), **dict.fromkeys(TIME_KEYS, 0.0)}


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


@dataclass(frozen=True)
class Case:
    """One candidate/input pair with its expected terminal graph."""

    topology: str
    candidate: str
    bits: tuple[bool, ...]
    index: int
    graph: object
    graph_sha256: str
    reference: bool
    expected: object


class Replay:
    """Compile and replay M10 candidates under the frozen budget."""

    def __init__(self, topology, budget=None, *, engine="python", native_library=None):
        if topology not in core.TOPOLOGY_IDS:
            raise ValueError("unknown M12 topology")
        if engine not in ("python", "native-c"):
            raise ValueError("M12 replay engine must be python or native-c")
        if not isinstance(budget, dict) or set(budget) != {"max_steps", "max_cells"}:
            raise ValueError("M12 replay budget must contain max_steps and max_cells")
        if any(type(value) is not int or value <= 0 for value in budget.values()):
            raise ValueError("M12 replay budget limits must be positive integers")
        self.topology = topology
        self.budget = dict(budget)
        self.engine = engine
        self.metrics = _metrics()
        if engine == "native-c":
            from ic_m11_runtime import _native_path
            import os

            path = _native_path(native_library)
            os.environ["IC_M9_NATIVE_LIBRARY"] = str(path.resolve())
            self.native_library = str(path.resolve())
        else:
            self.native_library = None

    def prepare(self, candidate):
        """Compile a candidate and return a process-safe preparation record."""
        description = candidate.get("transform") if isinstance(candidate, dict) else candidate
        started = perf_counter()
        prepared = core.prepare_candidate(description, self.topology)
        self.metrics["compile_calls"] += 1
        self.metrics["compile_seconds"] += perf_counter() - started
        return prepared

    def build(self, candidate, prepared, bits, index=0):
        """Build the exact initial graph and its expected terminal graph."""
        if type(index) is not int or index < 0:
            raise ValueError("case index must be a non-negative integer")
        values = tuple(bits)
        started = perf_counter()
        graph = core.build_network(candidate["transform"], values, topology=self.topology,
                                   compiled=prepared["compiled"])
        reference = core.reference(values, self.topology)
        expected = search._expected(reference)
        graph_sha256 = core.graph_digest(graph)
        self.metrics["graph_constructions"] += 1
        self.metrics["construction_seconds"] += perf_counter() - started
        return Case(self.topology, candidate["id"], values, index, graph, graph_sha256,
                    reference, expected)

    def full(self, case):
        """Run one case to termination under the full frozen budget."""
        self._check_case(case)
        started = perf_counter()
        record = search._evaluate(case.graph, case.graph_sha256, case.reference, case.expected,
                                  case.bits, case.index, self.budget, None, self.engine)
        self._count(record, perf_counter() - started, upper=None)
        return record

    def prefix(self, case, upper):
        """Run a FIFO prefix with a cap of exactly upper plus one."""
        self._check_case(case)
        if type(upper) is not int or upper < 0 or upper + 1 >= self.budget["max_steps"]:
            raise ValueError("invalid M12 prefix upper bound")
        started = perf_counter()
        record = search._evaluate(case.graph, case.graph_sha256, case.reference, case.expected,
                                  case.bits, case.index, self.budget, upper + 1, self.engine)
        self._count(record, perf_counter() - started, upper=upper)
        return record

    def _check_case(self, case):
        if not isinstance(case, Case) or case.topology != self.topology:
            raise ValueError("case belongs to a different M12 topology")

    def _count(self, record, elapsed, *, upper):
        metrics = self.metrics
        metrics["execution_calls"] += 1
        metrics["execution_seconds"] += elapsed
        metrics["fifo_steps"] += record["steps"]
        if _strictly_above(record, upper):
            metrics["prefix_replays"] += 1
            metrics["prefix_steps"] += record["steps"]
        elif record["status"] == "passed" and record["whole_graph_matches_reference"]:
            metrics["complete_replays"] += 1
        elif record["status"] == "wrong-normal-form":
            metrics["incorrect_replays"] += 1
        elif record["status"] in ("incomplete", "resource-exhausted"):
            metrics["budget_cutoffs"] += 1


def _normal_record(record):
    return {**record, "step_limit": None}


def _strictly_above(record, upper):
    if upper is None or record["steps"] <= upper:
        return False
    if record["status"] in search.TERMINAL:
        return True
    return record["status"] == "incomplete" and record["step_limit"] == upper + 1


def replay_batch(replay, candidate, prepared, inputs, start, upper):
    """Replay a contiguous batch and stop at the first strict exclusion."""
    require(type(start) is int and start >= 0, "invalid replay batch start")
    require(isinstance(inputs, list) and inputs, "replay batch must not be empty")
    require(upper is None or type(upper) is int and upper >= 0, "invalid replay upper bound")
    records = []
    witness = None
    for offset, bits in enumerate(inputs):
        index = start + offset
        case = replay.build(candidate, prepared, bits, index)
        if upper is None or upper + 1 >= replay.budget["max_steps"]:
            record = replay.full(case)
        else:
            record = replay.prefix(case, upper)
        if _strictly_above(record, upper):
            witness = {"kind": "above-upper", "record": record}
            break
        if record["status"] == "wrong-normal-form":
            witness = {"kind": "wrong-normal-form", "record": record}
            break
        if record["status"] in ("incomplete", "resource-exhausted"):
            witness = {"kind": "budget", "record": record}
            break
        require(record["status"] == "passed" and record["whole_graph_matches_reference"],
                "complete replay did not reach the reference terminal")
        records.append(_normal_record(record))
    batch = None
    if records:
        maximum = max(record["steps"] for record in records)
        first = next(record for record in records if record["steps"] == maximum)
        batch = {
            "start": start,
            "stop": start + len(records),
            "sha256": _digest(records),
            "maximum": maximum,
            "first_maximum": first["input_index"],
        }
    return {"batch": batch, "witness": witness}


def pilot_batch(replay, candidate, prepared, inputs, start, upper):
    """Replay every pilot case and record the first non-passing case."""
    require(type(start) is int and start >= 0, "invalid pilot batch start")
    require(isinstance(inputs, list) and inputs, "pilot batch must not be empty")
    records = []
    first_bad = None
    maximum = None
    first_maximum = None
    for offset, bits in enumerate(inputs):
        index = start + offset
        case = replay.build(candidate, prepared, bits, index)
        record = replay.full(case)
        records.append(_normal_record(record))
        if record["status"] == "passed" and record["whole_graph_matches_reference"]:
            if maximum is None or record["steps"] > maximum:
                maximum, first_maximum = record["steps"], index
            if maximum > upper and first_bad is None:
                first_bad = {"kind": "above-upper", "record": record}
        elif first_bad is None:
            kind = "wrong-normal-form" if record["status"] == "wrong-normal-form" else "budget"
            first_bad = {"kind": kind, "record": record}
    return {
        "start": start,
        "stop": start + len(records),
        "sha256": _digest(records),
        "maximum": maximum,
        "first_maximum": first_maximum,
        "first_failure": first_bad,
        "passed": sum(record["status"] == "passed"
                      and record["whole_graph_matches_reference"] for record in records),
    }


def classify_candidates(candidates, topology):
    """Group candidates by complete ordered IR, representation, and output."""
    started = perf_counter()
    metrics = {"compile_calls": 0, "compile_seconds": 0.0}
    by_structure = {}
    for candidate in candidates:
        require(isinstance(candidate, dict) and {"id", "canonical", "transform"} <= set(candidate),
                "invalid frozen candidate row")
        compile_started = perf_counter()
        prepared = core.prepare_candidate(candidate["transform"], topology)
        metrics["compile_calls"] += 1
        metrics["compile_seconds"] += perf_counter() - compile_started
        compiled = prepared["compiled"]
        structure = (
            topology,
            compiled.transform.representation,
            tuple((operation.kind, operation.arguments) for operation in compiled.ir),
            compiled.output,
        )
        by_structure.setdefault(structure, []).append((candidate, prepared))
    rows = []
    seen = set()
    for members in by_structure.values():
        representative, prepared = min(members, key=lambda item: item[0]["canonical"])
        identifiers = [candidate["id"] for candidate, _ in members]
        require(len(set(identifiers)) == len(identifiers), "duplicate candidate in IR class")
        require(not seen.intersection(identifiers), "candidate occurs in more than one IR class")
        seen.update(identifiers)
        rows.append({
            "representative": representative["id"],
            "members": identifiers,
            "ir_sha256": prepared["compiled_ir_sha256"],
            "candidate": representative,
            "prepared": prepared,
        })
    require(len(seen) == len(candidates), "IR classes omit frozen candidates")
    metrics["class_count"] = len(rows)
    metrics["host_seconds"] = perf_counter() - started
    return rows, metrics

