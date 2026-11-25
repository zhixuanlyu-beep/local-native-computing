"""Build and independently verify the M11 exact FIFO optimality proof."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from time import perf_counter

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m10_core import TOPOLOGY_IDS
from ic_m10_verify import fields, ordered_records, ordered_rows, require, same
from ic_m11_freeze import BASELINE, FREEZE, PROOF, VERSION, _protected_paths, freeze, read_baseline, require_frozen
from ic_m11_runtime import Replay


STATIC = "static-live-bound"
PREFIX = "fifo-prefix"


def _jobs(bindings, topologies, engine):
    for domain, holdout, claim in zip(bindings["domains"], bindings["holdouts"], topologies, strict=True):
        topology = domain["id"]
        yield (topology, bindings["candidates"], domain["inputs"], holdout["inputs"],
               bindings["budget"], bindings["optima"][topology], claim, engine)


def _run(function, jobs, workers):
    require(type(workers) is int and 1 <= workers <= len(TOPOLOGY_IDS), "invalid topology worker count")
    if workers == 1:
        return list(map(function, jobs))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(function, jobs))


def _lower_bound(initial_live, reference_live):
    return (max(initial_live - reference_live, 0) + 1) // 2


def _representative(candidates, winners):
    members = set(winners)
    return min((row for row in candidates if row["id"] in members), key=lambda row: row["canonical"])


def _holdout_evidence(candidate, records):
    return {
        "candidate": candidate["id"],
        "records": records,
        "all_correct": all(record["status"] == "passed" and record["whole_graph_matches_reference"]
                           for record in records),
        "worst_fifo_interactions": max(record["steps"] for record in records),
    }


def _witness(replay, case, upper, kind):
    common = {"kind": kind, "input_index": case.index, "bits": list(case.bits),
              "initial_graph_sha256": case.graph_sha256}
    lower = _lower_bound(case.initial_live_cells, case.reference_live_cells)
    if kind == STATIC:
        require(lower > upper, "static exclusion must strictly exceed the upper bound")
        return {**common, "initial_live_cells": case.initial_live_cells,
                "reference_live_cells": case.reference_live_cells, "lower_bound": lower}
    require(lower <= upper, "FIFO witness bypassed a static exclusion for the same input")
    record = replay.prefix(case, upper)
    same(record["step_limit"], upper + 1, "FIFO prefix used an unexpected step cap")
    same(record["steps"], upper + 1, "FIFO prefix must reach exactly upper bound plus one")
    bounded_prefix = record["status"] == "incomplete" and record["steps"] < replay.budget["max_steps"]
    require((record["status"] in ("passed", "wrong-normal-form") or bounded_prefix)
            and record["steps"] <= replay.budget["max_steps"]
            and record["peak_live_cells"] <= replay.budget["max_cells"],
            "FIFO prefix reached a frozen budget cutoff")
    return {**common, "steps": record["steps"], "budget": dict(replay.budget)}


def _witness_index(witness, inputs):
    require(isinstance(witness, dict), "excluded candidate lacks a witness")
    kind = witness.get("kind")
    require(kind in (STATIC, PREFIX), "unknown exclusion witness kind")
    extra = ("initial_live_cells", "reference_live_cells", "lower_bound") if kind == STATIC else ("steps", "budget")
    fields(witness, ("kind", "input_index", "bits", "initial_graph_sha256", *extra), "invalid witness fields")
    index = witness["input_index"]
    require(type(index) is int and 0 <= index < len(inputs), "exclusion witness lies outside the frozen search domain")
    same(witness["bits"], inputs[index], "exclusion witness differs from frozen search input")
    return index


def _verify_witness(replay, candidate, prepared, inputs, upper, witness):
    index = _witness_index(witness, inputs)
    case = replay.build(candidate, prepared, inputs[index], index)
    same(witness["initial_graph_sha256"], case.graph_sha256, "exclusion graph digest differs from reconstruction")
    actual = _witness(replay, case, upper, witness["kind"])
    same(witness, actual, "exclusion steps, budget, or live-cell evidence differs from replay")


def _covered_records(records, inputs):
    require(isinstance(records, list) and len(records) == len(inputs), "complete replay omitted a frozen input")
    list(ordered_records(records, inputs))


def _check_coverage(proof, bindings):
    """Check every identity and input position before scheduling replay jobs."""
    fields(proof, ("contract", "freeze_sha256", "topologies"), "invalid proof fields")
    same(proof["contract"], VERSION, "unknown M11 proof contract")
    same(proof["freeze_sha256"], spec_digest(bindings), "proof does not bind the M11 freeze")
    topologies = proof["topologies"]
    require(isinstance(topologies, list) and len(topologies) == len(bindings["topologies"]),
            "topology coverage differs from freeze")
    for topology, candidates, inputs, holdouts, _, optimum, claim, _ in _jobs(bindings, topologies, "python"):
        fields(claim, ("id", "upper_bound", "candidates", "holdout"), "invalid topology evidence fields")
        same(claim["id"], topology, "topology omitted, substituted, or reordered")
        same(claim["upper_bound"], optimum["upper_bound"], "upper bound differs from the freeze")
        require({tuple(bits) for bits in inputs}.isdisjoint(map(tuple, holdouts)), "holdout input entered search")
        winners = []
        for row, candidate in ordered_rows(claim["candidates"], candidates):
            fields(row, ("candidate", "compiled_ir_sha256", "records", "witness"), "invalid candidate evidence fields")
            if row["witness"] is None:
                _covered_records(row["records"], inputs)
                winners.append(candidate["id"])
            else:
                same(row["records"], None, "exclusion contains unexpected complete records")
                _witness_index(row["witness"], inputs)
        same(winners, optimum["winners"], "tie set differs from the freeze")
        holdout = claim["holdout"]
        fields(holdout, ("candidate", "records", "all_correct", "worst_fifo_interactions"), "invalid holdout evidence fields")
        same(holdout["candidate"], optimum["representative"], "holdout candidate differs from the freeze")
        _covered_records(holdout["records"], holdouts)


def _replay_records(replay, candidate, prepared, inputs, records):
    for index, (bits, record) in enumerate(zip(inputs, records, strict=True)):
        actual = replay.full(replay.build(candidate, prepared, bits, index))
        require(actual["status"] == "passed" and actual["whole_graph_matches_reference"],
                f"{candidate['id']} input {index} did not reach a correct complete terminal")
        same(record, actual, f"{candidate['id']} input {index} differs from complete FIFO replay")
        yield actual


def _prepare(replay, candidate, row):
    prepared = replay.prepare(candidate)
    same(row["compiled_ir_sha256"], prepared["compiled_ir_sha256"], "compiled candidate identity differs from reconstruction")
    return prepared


def _verify_topology(job):
    topology, candidates, inputs, holdouts, budget, optimum, claim, engine = job
    started = perf_counter()
    replay = Replay(topology, budget, engine=engine)
    upper = claim["upper_bound"]
    ties, excluded = [], []
    for row, candidate in zip(claim["candidates"], candidates, strict=True):
        (ties if row["witness"] is None else excluded).append((row, candidate))

    prepared_ties = {}
    for row, candidate in ties:
        prepared = _prepare(replay, candidate, row)
        results = _replay_records(replay, candidate, prepared, inputs, row["records"])
        same(max(record["steps"] for record in results), upper, "complete candidate maximum differs from the upper bound")
        prepared_ties[candidate["id"]] = prepared

    static_count = 0
    for row, candidate in excluded:
        witness = row["witness"]
        _verify_witness(replay, candidate, _prepare(replay, candidate, row), inputs, upper, witness)
        static_count += witness["kind"] == STATIC

    winners = list(prepared_ties)
    representative = _representative(candidates, winners)
    same(representative["id"], optimum["representative"], "canonical holdout selection differs from the freeze")
    records = list(_replay_records(replay, representative, prepared_ties[representative["id"]],
                                   holdouts, claim["holdout"]["records"]))
    holdout = _holdout_evidence(representative, records)
    same(claim["holdout"], holdout, "holdout correctness or worst cost differs from replay")
    return {
        "id": topology, "upper_bound": upper, "winners": winners,
        "holdout": {key: value for key, value in holdout.items() if key != "records"},
        "metrics": {**replay.metrics, "search_replays": len(ties) * len(inputs),
                    "static_witnesses": static_count, "prefix_witnesses": len(excluded) - static_count,
                    "holdout_replays": len(records)},
        "host_seconds": perf_counter() - started,
    }


def _select_witness(records, upper):
    for index, record in enumerate(records):
        if _lower_bound(record["initial_live_cells"], record["reference_live_cells"]) > upper:
            return index, STATIC
    for index, record in enumerate(records):
        if record["status"] == "passed" and record["steps"] > upper:
            return index, PREFIX
    raise ValueError("M10 archive has no strict exclusion for a non-optimal candidate")


def _build_topology(job):
    topology, candidates, inputs, _, budget, optimum, baseline, engine = job
    started = perf_counter()
    same(baseline["id"], topology, "M10 archive topology differs from the freeze")
    upper, winners = optimum["upper_bound"], optimum["winners"]
    expected_summary = {"status": "exact", "best_known_worst_fifo_interactions": upper,
                        "winners": winners, "unresolved_candidates": []}
    for group in ("full_enumeration", "certificate"):
        same(baseline[group]["summary"], expected_summary, "M10 archive optimum differs from the freeze")

    replay = Replay(topology, budget, engine=engine)
    winner_ids = set(winners)
    rows = []
    for archived, candidate in ordered_rows(baseline["full_enumeration"]["candidates"], candidates):
        records = archived["records"]
        row = {"candidate": candidate["id"], "compiled_ir_sha256": archived["compiled_ir_sha256"],
               "records": None, "witness": None}
        if candidate["id"] in winner_ids:
            row["records"] = records
        else:
            index, kind = _select_witness(records, upper)
            case = replay.build(candidate, _prepare(replay, candidate, row), inputs[index], index)
            same(records[index]["initial_graph_sha256"], case.graph_sha256, "M10 witness graph differs from reconstruction")
            row["witness"] = _witness(replay, case, upper, kind)
        rows.append(row)
    holdout = {key: baseline["holdout"][key]
               for key in ("candidate", "records", "all_correct", "worst_fifo_interactions")}
    claim = {"id": topology, "upper_bound": upper, "candidates": rows, "holdout": holdout}
    return claim, {"id": topology, "metrics": replay.metrics, "host_seconds": perf_counter() - started}


def _measurement(path, started, workers, engine, topologies):
    return {"engine": engine, "topology_workers": workers, "archive_bytes": Path(path).stat().st_size,
            "topologies": topologies, "wall_seconds": perf_counter() - started}


def build_proof(path=PROOF, *, freeze_path=FREEZE, baseline_path=BASELINE, workers=2):
    """Use the digest-bound M10 archive to select and reconstruct proof witnesses."""
    started = perf_counter()
    path = Path(path)
    protected = _protected_paths(baseline_path=baseline_path) | {FREEZE.resolve(), Path(freeze_path).resolve()}
    require(path.resolve() not in protected, "proof output would overwrite input evidence")
    bindings = require_frozen(freeze_path)
    baseline = read_baseline(baseline_path, bindings)
    built = _run(_build_topology, _jobs(bindings, baseline["topologies"], "python"), workers)
    claims, measurements = zip(*built, strict=True)
    proof = {"contract": VERSION, "freeze_sha256": spec_digest(bindings), "topologies": list(claims)}
    _check_coverage(proof, bindings)
    _atomic_json(path, proof)
    return _measurement(path, started, workers, "python", list(measurements))


def verify_proof(path=PROOF, *, freeze_path=FREEZE, workers=2, engine="python"):
    """Reconstruct frozen inputs and replay the proof independently of the M10 archive."""
    started = perf_counter()
    require(engine in ("python", "native-c"), "unknown full replay engine")
    bindings = require_frozen(freeze_path)
    proof = read_json(path)
    _check_coverage(proof, bindings)
    measured = _run(_verify_topology, _jobs(bindings, proof["topologies"], engine), workers)
    return _measurement(path, started, workers, engine, measured)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", nargs="?", const=FREEZE, metavar="PATH")
    mode.add_argument("--build-proof", nargs="?", const=PROOF, metavar="PATH")
    mode.add_argument("--verify-proof", nargs="?", const=PROOF, metavar="PATH")
    parser.add_argument("--freeze-path", default=FREEZE, metavar="PATH")
    parser.add_argument("--baseline-path", default=BASELINE, metavar="PATH")
    parser.add_argument("--workers", default=2, type=int, help="number of concurrent topology workers")
    parser.add_argument("--engine", choices=("python", "native-c"), default="python", help="complete replay backend")
    args = parser.parse_args()
    try:
        if args.freeze:
            bindings = freeze(args.freeze, baseline_path=args.baseline_path)
            print(f"Frozen {len(bindings['candidates'])} candidates per topology")
            return 0
        if args.build_proof:
            result = build_proof(args.build_proof, freeze_path=args.freeze_path, baseline_path=args.baseline_path,
                                 workers=args.workers)
        else:
            result = verify_proof(args.verify_proof, freeze_path=args.freeze_path, workers=args.workers, engine=args.engine)
    except (EOFError, OSError, ValueError) as error:
        parser.exit(1, f"M11 evidence rejected: {error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
