"""Execution helpers for the independently verifiable M11 proof.

The M10 compiler and full-run record remain the source of truth.  M11 adds
explicit case objects, a Python FIFO prefix check for exclusions, and work
counters that can be compared with the archived M10 verification run.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import os
from pathlib import Path
from time import perf_counter

from ic_coherent_feedback import read_json
import ic_m10_core as core
import ic_m10_search as search


ROOT = Path(__file__).resolve().parent
NATIVE_CANDIDATES = (
    ROOT.parent / "ic-research-scratch" / "m11_native.dll",
    ROOT.parent / "ic-research-scratch" / "ic_m9_native.dll",
)
METRIC_KEYS = (
    "compile_calls",
    "graph_constructions",
    "execution_calls",
    "native_full_replays",
    "python_prefix_replays",
    "complete_replays",
    "fifo_steps",
    "full_steps",
    "prefix_steps",
    "prefix_cutoffs",
)
TIME_KEYS = ("compile_seconds", "construction_seconds", "execution_seconds")

# ``compile_calls`` counts completed M10 compiler invocations.  A graph
# construction is one initial graph from the compiler plus one expected-value
# graph per evaluated input.  ``full_steps`` and ``prefix_steps`` are FIFO
# interactions from uncapped and Python-capped evaluations respectively.


def _new_metrics():
    return {**dict.fromkeys(METRIC_KEYS, 0), **dict.fromkeys(TIME_KEYS, 0.0)}


def _native_path(configured=None):
    if configured is not None:
        path = Path(configured)
        if not path.is_file():
            raise ValueError(f"configured native executor does not exist: {path}")
        return path
    from_environment = os.environ.get("IC_M9_NATIVE_LIBRARY")
    if from_environment:
        path = Path(from_environment)
        if not path.is_file():
            raise ValueError(f"configured native executor does not exist: {path}")
        return path
    for path in NATIVE_CANDIDATES:
        if path.is_file():
            return path
    raise ValueError("native FIFO requested but no M11 or M9 shared library is available")


@dataclass(frozen=True)
class Case:
    """One frozen candidate/input pair with the reference graphs already bound."""

    topology: str
    candidate: str
    bits: tuple[bool, ...]
    index: int
    graph: object
    graph_sha256: str
    initial_live_cells: int
    reference: bool
    expected: object
    reference_graph_sha256: str
    reference_live_cells: int


class Replay:
    """Build and execute M10 candidates under the M11 proof contract.

    Full runs use ``engine``.  Prefix runs always use Python so an exclusion
    cannot rely on the same native terminal shortcut as the upper-bound run.
    ``native_library`` selects the C library for this process.  Verification
    with ``engine="python"`` never loads it.
    """

    def __init__(self, topology, budget=None, *, engine="python", native_library=None):
        if topology not in core.TOPOLOGY_IDS:
            raise ValueError("unknown M10 topology")
        if engine not in ("python", "native-c"):
            raise ValueError("M11 replay engine must be python or native-c")
        if not isinstance(budget, dict) or set(budget) != {"max_steps", "max_cells"}:
            raise ValueError("M11 replay budget must contain max_steps and max_cells")
        if any(type(value) is not int or value <= 0 for value in budget.values()):
            raise ValueError("M11 replay budget limits must be positive integers")
        self.topology = topology
        self.budget = dict(budget)
        self.engine = engine
        self.metrics = _new_metrics()
        if engine == "native-c":
            path = _native_path(native_library)
            os.environ["IC_M9_NATIVE_LIBRARY"] = str(path.resolve())
            self.native_library = str(path.resolve())
        else:
            self.native_library = None

    def prepare(self, candidate):
        """Compile a frozen candidate and return the reusable M10 preparation."""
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
        return Case(
            topology=self.topology,
            candidate=candidate["id"],
            bits=values,
            index=index,
            graph=graph,
            graph_sha256=graph_sha256,
            initial_live_cells=len(graph.kinds),
            reference=reference,
            expected=expected,
            reference_graph_sha256=core.graph_digest(expected),
            reference_live_cells=len(expected.kinds),
        )

    def full(self, case):
        """Run a case to termination under the full frozen budget."""
        self._check_case(case)
        started = perf_counter()
        record = search._evaluate(
            case.graph,
            case.graph_sha256,
            case.reference,
            case.expected,
            case.bits,
            case.index,
            self.budget,
            None,
            self.engine,
        )
        elapsed = perf_counter() - started
        self._count_execution(record, elapsed, prefix=False)
        return record

    def prefix(self, case, upper):
        """Run the Python FIFO prefix with a cap of exactly ``upper + 1`` steps."""
        self._check_case(case)
        if type(upper) is not int or upper < 0:
            raise ValueError("prefix upper bound must be a non-negative integer")
        limit = upper + 1
        if limit > self.budget["max_steps"]:
            raise ValueError("prefix cap exceeds the frozen step budget")
        started = perf_counter()
        record = search._evaluate(
            case.graph,
            case.graph_sha256,
            case.reference,
            case.expected,
            case.bits,
            case.index,
            self.budget,
            limit,
            "python",
        )
        elapsed = perf_counter() - started
        self._count_execution(record, elapsed, prefix=True)
        return record

    def _check_case(self, case):
        if not isinstance(case, Case) or case.topology != self.topology:
            raise ValueError("case belongs to a different M11 topology")

    def _count_execution(self, record, elapsed, *, prefix):
        metrics = self.metrics
        metrics["execution_calls"] += 1
        metrics["execution_seconds"] += elapsed
        metrics["fifo_steps"] += record["steps"]
        if prefix:
            metrics["python_prefix_replays"] += 1
            metrics["prefix_steps"] += record["steps"]
            metrics["prefix_cutoffs"] += record["status"] == "incomplete" and record["steps"] == record["step_limit"]
        else:
            metrics["full_steps"] += record["steps"]
            metrics["native_full_replays"] += self.engine == "native-c"
            metrics["complete_replays"] += record["status"] == "passed" and record["whole_graph_matches_reference"]


def _m10_benchmark_worker(arguments):
    bindings, claimed, topology_index = arguments
    import ic_m10_verify as verifier

    topology = bindings["topologies"][topology_index]
    domain = bindings["domains"][topology_index]
    holdout = bindings["holdouts"][topology_index]
    job = (topology["id"], bindings["candidates"], domain["inputs"], holdout["inputs"],
           bindings["budget"])
    metrics = _new_metrics()
    original_evaluate = search._evaluate
    original_compile = core.compile_transform
    original_build = core.build_network

    def counted_compile(*args, **kwargs):
        started = perf_counter()
        result = original_compile(*args, **kwargs)
        metrics["compile_calls"] += 1
        metrics["compile_seconds"] += perf_counter() - started
        return result

    def counted_build(*args, **kwargs):
        started = perf_counter()
        result = original_build(*args, **kwargs)
        metrics["graph_constructions"] += 1
        metrics["construction_seconds"] += perf_counter() - started
        return result

    def counted(*args, **kwargs):
        started = perf_counter()
        record = original_evaluate(*args, **kwargs)
        metrics["execution_calls"] += 1
        metrics["execution_seconds"] += perf_counter() - started
        metrics["fifo_steps"] += record["steps"]
        if record["step_limit"] is None:
            metrics["full_steps"] += record["steps"]
            metrics["native_full_replays"] += kwargs.get("engine", args[-1]) == "native-c"
            metrics["complete_replays"] += record["status"] == "passed" and record["whole_graph_matches_reference"]
        else:
            metrics["python_prefix_replays"] += kwargs.get("engine", args[-1]) == "python"
            metrics["prefix_steps"] += record["steps"]
            metrics["prefix_cutoffs"] += record["status"] == "incomplete" and record["steps"] == record["step_limit"]
        return record

    search._evaluate = counted
    core.compile_transform = counted_compile
    core.build_network = counted_build
    started = perf_counter()
    try:
        measurement = verifier.verify_topology((job, claimed["topologies"][topology_index], True))
    finally:
        search._evaluate = original_evaluate
        core.compile_transform = original_compile
        core.build_network = original_build
    return {
        "id": topology["id"],
        "metrics": metrics,
        "host_seconds": perf_counter() - started,
        "verification": measurement,
    }


def benchmark_m10_report(report_path, *, freeze_path=None, workers=2):
    """Verify the full M10 archive through its existing verifier, instrumented.

    Both topology workers use the same native library selected by the parent
    environment.  This is the matched M11 baseline measurement and does not
    rewrite or weaken the archived M10 evidence.
    """
    import ic_m10
    import ic_m10_verify as verifier

    if type(workers) is not int or not 1 <= workers <= len(core.TOPOLOGY_IDS):
        raise ValueError("benchmark workers must be one or two")
    started = perf_counter()
    bindings = ic_m10.require_frozen(freeze_path or ic_m10.FREEZE)
    claimed = read_json(report_path)
    verifier.validate_report(claimed, bindings, ic_m10.VERSION, ic_m10.MATRIX_CHECKS)
    jobs = [(bindings, claimed, index) for index in range(len(core.TOPOLOGY_IDS))]
    if workers == 1:
        rows = list(map(_m10_benchmark_worker, jobs))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_m10_benchmark_worker, jobs))
    totals = _new_metrics()
    for row in rows:
        for key, value in row["metrics"].items():
            totals[key] += value
    return {
        "contract": "M11-M10-matched-baseline-v1",
        "report": str(Path(report_path).resolve()),
        "freeze": str(Path(freeze_path or ic_m10.FREEZE).resolve()),
        "engine": "native-c" if totals["native_full_replays"] else "python",
        "workers": workers,
        "topologies": rows,
        "metrics": totals,
        "host_seconds": {"total": perf_counter() - started},
    }
