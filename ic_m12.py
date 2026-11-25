"""Build and independently replay the M12 full-domain FIFO proof."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import nullcontext
import json
from pathlib import Path
from time import perf_counter

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m10_verify import fields, require, same
from ic_m12_freeze import (
    BATCH_SIZE, DEFAULT_WORKERS, FREEZE, PILOT, PROOF, VERSION, freeze, full_domain, inputs_digest,
    pilot_inputs, require_frozen, resolve_reference, verify_m11,
)
from ic_m12_runtime import Replay, classify_candidates, pilot_batch, replay_batch


ENGINES = ("python", "native-c")
CLASS_KEYS = ("representative", "members", "ir_sha256")
M11_EXCLUSION = {"kind": "m11"}


def _class_identity(row):
    return {key: row[key] for key in CLASS_KEYS}


def _add_metrics(total, metrics):
    for key, value in metrics.items():
        total[key] = total.get(key, 0) + value


def _scan(job):
    row, inputs, budget, topology, engine, upper, batch_size = job
    replay = Replay(topology, budget, engine=engine)
    batches = []
    witness = None
    for start in range(0, len(inputs), batch_size):
        result = replay_batch(replay, row["candidate"], row["prepared"],
                              inputs[start:start + batch_size], start, upper)
        if result["batch"] is not None:
            batches.append(result["batch"])
        witness = result["witness"]
        if witness is not None:
            break
    return {"kind": "replay", "batches": batches, "witness": witness}, replay.metrics


def _maximum(evidence):
    if evidence["kind"] == "replay" and evidence["witness"] is None:
        return max(batch["maximum"] for batch in evidence["batches"])
    return None


def _witness_kind(evidence):
    witness = evidence.get("witness")
    return witness["kind"] if witness is not None else None


def _summarize(rows, candidate_order, optimum):
    winners = set()
    unresolved = set()
    for row in rows:
        evidence = row["evidence"]
        if _witness_kind(evidence) == "budget":
            unresolved.update(row["members"])
        elif optimum is not None and _maximum(evidence) == optimum:
            winners.update(row["members"])
    return {
        "status": "best-known" if unresolved else "infeasible" if optimum is None else "exact",
        "best_known_worst_fifo_interactions": optimum,
        "winners": [candidate for candidate in candidate_order if candidate in winners],
        "unresolved_candidates": [candidate for candidate in candidate_order if candidate in unresolved],
    }


class _Checkpoint:
    """Cache finished class scans for a specific freeze and execution backend."""

    def __init__(self, path, freeze_sha256, engine):
        self.root = Path(path) / freeze_sha256 / engine

    def _path(self, row, upper):
        return self.root / ("unbounded" if upper is None else str(upper)) / (row["representative"] + ".json.gz")

    def load(self, row, upper):
        path = self._path(row, upper)
        if not path.exists():
            return None
        entry = read_json(path)
        fields(entry, ("payload", "sha256"), "invalid checkpoint entry")
        payload = entry["payload"]
        fields(payload, ("class", "upper", "evidence", "metrics"), "invalid checkpoint payload")
        same(entry["sha256"], spec_digest(payload), "checkpoint payload digest differs")
        same(payload["class"], _class_identity(row), "checkpoint IR class differs")
        same(payload["upper"], upper, "checkpoint bound differs")
        return payload["evidence"], payload["metrics"]

    def save(self, row, upper, evidence, metrics):
        payload = {"class": _class_identity(row), "upper": upper, "evidence": evidence, "metrics": metrics}
        _atomic_json(self._path(row, upper), {"payload": payload, "sha256": spec_digest(payload)})


def _worker_pool(workers):
    require(type(workers) is int and 1 <= workers <= 61, "invalid M12 worker count")
    return nullcontext(None) if workers == 1 else ProcessPoolExecutor(max_workers=workers)


def _build_classes(classes, inputs, budget, lower, m11_winners, *, workers=DEFAULT_WORKERS, engine="python",
                   checkpoint=None, candidate_order=None, topology="star4", batch_size=BATCH_SIZE):
    """Search at the M11 lower bound first, then tighten any larger feasible bound."""
    if candidate_order is None:
        candidate_order = sorted(member for row in classes for member in row["members"])
    m11_winners = set(m11_winners)
    seeds = [row for row in classes if m11_winners.intersection(row["members"])]
    attempts = {}
    metrics = {"class_scans": 0, "resumed_class_scans": 0}

    with _worker_pool(workers) as pool:
        def scans(rows, upper):
            pending = []
            for row in rows:
                key = (row["representative"], upper)
                if key in attempts:
                    continue
                cached = checkpoint.load(row, upper) if checkpoint is not None else None
                if cached is None:
                    pending.append(row)
                    continue
                attempts[key], previous = cached
                _add_metrics(metrics, previous)
                metrics["class_scans"] += 1
                metrics["resumed_class_scans"] += 1

            jobs = ((row, inputs, budget, topology, engine, upper, batch_size) for row in pending)
            if pool is None:
                results = ((row, _scan(job)) for row, job in zip(pending, jobs, strict=True))
            else:
                # Save each finished class immediately even if an earlier class is still running.
                futures = {pool.submit(_scan, job): row for row, job in zip(pending, jobs, strict=True)}
                results = ((futures[future], future.result()) for future in as_completed(futures))
            for row, (evidence, work) in results:
                attempts[row["representative"], upper] = evidence
                _add_metrics(metrics, work)
                metrics["class_scans"] += 1
                if checkpoint is not None:
                    checkpoint.save(row, upper, evidence, work)
            return {row["representative"]: attempts[row["representative"], upper] for row in rows}

        evidence = scans(seeds, lower)
        optimum = None
        if any(_maximum(result) == lower for result in evidence.values()):
            optimum = lower
        else:
            # An incorrect terminal graph is already decisive without a bound.
            incorrect = {rep: row for rep, row in evidence.items() if _witness_kind(row) == "wrong-normal-form"}
            order = [*seeds, *(row for row in classes if not m11_winners.intersection(row["members"]))]
            unbounded = dict(incorrect)
            for row in order:
                rep = row["representative"]
                if rep in incorrect:
                    continue
                unbounded.update(scans([row], None))
                optimum = _maximum(unbounded[rep])
                if optimum is not None:
                    break
            if optimum is None:
                # Repeat at the uncapped budget so the certificate proves the first
                # failure even when a different failure would have hit a smaller cap.
                evidence = scans(classes, None)
            else:
                evidence = scans(classes, optimum)
                best = min(cost for row in evidence.values() if (cost := _maximum(row)) is not None)
                if best < optimum:
                    # Complete passes through the final bound are already normalized.
                    keep = {rep: row for rep, row in evidence.items() if _maximum(row) == best}
                    evidence = {**keep, **scans([row for row in classes if row["representative"] not in keep], best)}
                optimum = best

    rows = [{**_class_identity(row), "evidence": evidence.get(row["representative"], M11_EXCLUSION)}
            for row in classes]
    summary = _summarize(rows, candidate_order, optimum)
    _check_classes(rows, summary, classes, inputs, lower, m11_winners, candidate_order, batch_size)
    return rows, summary, metrics


def _check_classes(rows, summary, classes, inputs, lower, m11_winners, candidate_order, batch_size):
    fields(summary, ("status", "best_known_worst_fifo_interactions", "winners", "unresolved_candidates"),
           "invalid optimum summary")
    optimum = summary["best_known_worst_fifo_interactions"]
    require(optimum is None or type(optimum) is int and optimum >= lower, "optimum is below the M11 lower bound")
    require(isinstance(rows, list) and len(rows) == len(classes), "IR class coverage differs from freeze")
    for row, expected in zip(rows, classes, strict=True):
        fields(row, (*CLASS_KEYS, "evidence"), "invalid IR class row")
        same(_class_identity(row), _class_identity(expected), "IR class membership, order, or representative differs")
        evidence = row["evidence"]
        if evidence == M11_EXCLUSION:
            require(optimum == lower and not m11_winners.intersection(row["members"]), "invalid M11 exclusion")
            continue
        fields(evidence, ("kind", "batches", "witness"), "invalid replay evidence")
        same(evidence["kind"], "replay", "invalid replay evidence kind")
        batches = evidence["batches"]
        require(isinstance(batches, list), "replay batches must be an array")
        witness = evidence["witness"]
        stop = len(inputs)
        if witness is not None:
            fields(witness, ("kind", "record"), "invalid replay witness")
            kind = witness["kind"]
            require(kind in ("above-upper", "wrong-normal-form", "budget"), "invalid replay witness kind")
            record = witness["record"]
            require(isinstance(record, dict), "invalid replay witness record")
            stop = record.get("input_index")
            require(type(stop) is int and 0 <= stop < len(inputs), "witness input index is out of range")
            same(record.get("bits"), list(inputs[stop]), "witness input differs from freeze")
            if kind == "above-upper":
                require(optimum is not None and type(record.get("steps")) is int and record["steps"] > optimum,
                        "FIFO exclusion must strictly exceed the optimum")
        ranges = range(0, stop, batch_size)
        require(len(batches) == len(ranges), "batch coverage differs from freeze")
        for batch, start in zip(batches, ranges, strict=True):
            fields(batch, ("start", "stop", "sha256", "maximum", "first_maximum"), "invalid replay batch")
            same(batch["start"], start, "batch omitted, repeated, or reordered")
            same(batch["stop"], min(start + batch_size, stop), "batch input range differs from freeze")
            digest = batch["sha256"]
            require(isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest),
                    "invalid replay batch digest")
            require(type(batch["first_maximum"]) is int and start <= batch["first_maximum"] < batch["stop"],
                    "batch argmax is out of range")
            require(type(batch["maximum"]) is int and batch["maximum"] >= 0
                    and (optimum is None or batch["maximum"] <= optimum), "invalid replay batch maximum")
        if witness is None:
            require(optimum is not None and _maximum(evidence) == optimum,
                    "complete class maximum differs from the optimum")
    actual = _summarize(rows, candidate_order, optimum)
    require(optimum is None or actual["winners"], "reported optimum has no complete class")
    same(summary, actual, "result summary differs from class coverage")


def _verify_classes(rows, summary, classes, inputs, budget, lower, m11_winners, *, workers=DEFAULT_WORKERS, engine="python",
                    candidate_order=None, topology="star4", batch_size=BATCH_SIZE):
    """Re-execute the full evidence up to each recorded terminal or exclusion."""
    if candidate_order is None:
        candidate_order = sorted(member for row in classes for member in row["members"])
    _check_classes(rows, summary, classes, inputs, lower, set(m11_winners), candidate_order, batch_size)
    upper = summary["best_known_worst_fifo_interactions"]
    checks = [(row, expected) for row, expected in zip(rows, classes, strict=True)
              if row["evidence"] != M11_EXCLUSION]
    jobs = ((expected, inputs, budget, topology, engine, upper, batch_size) for row, expected in checks)
    metrics = {"class_scans": len(checks)}
    with _worker_pool(workers) as pool:
        measured = map(_scan, jobs) if pool is None else pool.map(_scan, jobs)
        for (row, _), (actual, work) in zip(checks, measured, strict=True):
            same(row["evidence"], actual, f"replay evidence differs for {row['representative']}")
            _add_metrics(metrics, work)
    return metrics


def _inputs(bindings, topology):
    classes, metrics = classify_candidates(bindings["candidates"], topology)
    lower = bindings["m11"]["optima"][topology]
    winners = set(lower["winners"])
    tied = [row for row in classes if winners.intersection(row["members"])]
    expected = 48 if topology == "star4" else 32
    require(len(tied) == expected and (topology != "star4" or len(classes) == 242), "unexpected exact IR class counts")
    require(all(winners.issuperset(row["members"]) for row in tied), "an IR class mixes M11 ties and exclusions")
    return classes, tied, lower, metrics


def _measurement(path, started, workers, engine, summary, metrics, m11):
    return {"engine": engine, "workers": workers, "archive_bytes": Path(path).stat().st_size,
            "wall_seconds": perf_counter() - started, "summary": summary, "metrics": metrics, "m11": m11}


def _check_output(path, freeze_path, bindings):
    root = FREEZE.parent.parent
    protected = [FREEZE, Path(freeze_path), root / "docs/M10_FREEZE.json", root / "results/m10_topology.json.gz"]
    protected.extend(resolve_reference(bindings["m11"][key]) for key in ("freeze_path", "proof_path"))
    protected.extend(root / name for name in bindings["sources"])
    require(Path(path).resolve() not in {candidate.resolve() for candidate in protected},
            "M12 output would overwrite input evidence")


def build_proof(path=PROOF, *, freeze_path=FREEZE, workers=DEFAULT_WORKERS, engine="python", checkpoint_path=None):
    started = perf_counter()
    bindings = require_frozen(freeze_path)
    _check_output(path, freeze_path, bindings)
    m11 = verify_m11(bindings, engine=engine)
    freeze_sha256 = spec_digest(bindings)
    classes, _, lower, metrics = _inputs(bindings, "star4")
    path = Path(path)
    checkpoint = _Checkpoint(checkpoint_path or path.with_name(f".{path.name}.work"), freeze_sha256, engine)
    order = [row["id"] for row in bindings["candidates"]]
    rows, summary, work = _build_classes(classes, full_domain("star4"), bindings["budget"], lower["upper_bound"],
                                         lower["winners"], workers=workers, engine=engine, checkpoint=checkpoint,
                                         candidate_order=order, batch_size=bindings["batch_size"])
    _add_metrics(metrics, work)
    proof = {"contract": VERSION, "freeze_sha256": freeze_sha256, "topology": "star4",
             "classes": rows, "summary": summary}
    _atomic_json(path, proof)
    return _measurement(path, started, workers, engine, summary, metrics, m11)


def verify_proof(path=PROOF, *, freeze_path=FREEZE, workers=DEFAULT_WORKERS, engine="python"):
    started = perf_counter()
    bindings = require_frozen(freeze_path)
    m11 = verify_m11(bindings, engine=engine)
    proof = read_json(path)
    fields(proof, ("contract", "freeze_sha256", "topology", "classes", "summary"), "invalid M12 proof fields")
    same(proof["contract"], VERSION, "unknown M12 proof contract")
    same(proof["freeze_sha256"], spec_digest(bindings), "proof names a different freeze")
    same(proof["topology"], "star4", "proof names a different topology")
    classes, _, lower, metrics = _inputs(bindings, "star4")
    order = [row["id"] for row in bindings["candidates"]]
    work = _verify_classes(proof["classes"], proof["summary"], classes, full_domain("star4"), bindings["budget"],
                           lower["upper_bound"], lower["winners"], workers=workers, engine=engine,
                           candidate_order=order, batch_size=bindings["batch_size"])
    _add_metrics(metrics, work)
    return _measurement(path, started, workers, engine, proof["summary"], metrics, m11)


def _pilot_class(job):
    row, inputs, budget, engine, upper, batch_size = job
    replay = Replay("cycle4", budget, engine=engine)
    batches = [pilot_batch(replay, row["candidate"], row["prepared"], inputs[start:start + batch_size], start, upper)
               for start in range(0, len(inputs), batch_size)]
    first_failure = next((batch["first_failure"] for batch in batches if batch["first_failure"] is not None), None)
    return {**_class_identity(row), "batches": batches, "first_failure": first_failure}, replay.metrics


def pilot_cycle(path=PILOT, *, freeze_path=FREEZE, workers=DEFAULT_WORKERS, engine="python"):
    started = perf_counter()
    bindings = require_frozen(freeze_path)
    _check_output(path, freeze_path, bindings)
    m11 = verify_m11(bindings, engine=engine)
    _, tied, lower, metrics = _inputs(bindings, "cycle4")
    inputs = pilot_inputs()
    jobs = ((row, inputs, bindings["budget"], engine, lower["upper_bound"], bindings["batch_size"]) for row in tied)
    pilot_started = perf_counter()
    rows = []
    with _worker_pool(workers) as pool:
        results = map(_pilot_class, jobs) if pool is None else pool.map(_pilot_class, jobs)
        for row, work in results:
            rows.append(row)
            _add_metrics(metrics, work)
    pilot_seconds = perf_counter() - pilot_started
    full_case_count = len(tied) * (1 << bindings["input_widths"]["cycle4"])
    summary = {"classes": len(tied), "input_count": len(inputs), "cases": len(tied) * len(inputs),
               "classes_with_failure": sum(row["first_failure"] is not None for row in rows),
               "full_case_count": full_case_count, "pilot_wall_seconds": pilot_seconds,
               "estimated_full_replay_wall_seconds": pilot_seconds * full_case_count / (len(tied) * len(inputs))}
    evidence = {"contract": VERSION, "freeze_sha256": spec_digest(bindings), "topology": "cycle4", "engine": engine,
                "input_sha256": inputs_digest(inputs), "threshold": lower["upper_bound"],
                "classes": rows, "summary": summary, "metrics": metrics}
    _atomic_json(path, evidence)
    return _measurement(path, started, workers, engine, summary, metrics, m11)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", nargs="?", const=FREEZE, metavar="PATH")
    mode.add_argument("--build-proof", nargs="?", const=PROOF, metavar="PATH")
    mode.add_argument("--verify-proof", nargs="?", const=PROOF, metavar="PATH")
    mode.add_argument("--pilot-cycle", nargs="?", const=PILOT, metavar="PATH")
    parser.add_argument("--freeze-path", default=FREEZE, metavar="PATH")
    parser.add_argument("--checkpoint-path", type=Path, metavar="DIR")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--engine", choices=ENGINES, default="python")
    args = parser.parse_args()
    try:
        if args.freeze:
            bindings = freeze(args.freeze)
            print(f"Frozen {len(bindings['candidates'])} candidates, manifest SHA-256 {spec_digest(bindings)}")
            return 0
        settings = {"freeze_path": args.freeze_path, "workers": args.workers, "engine": args.engine}
        if args.build_proof:
            result = build_proof(args.build_proof, checkpoint_path=args.checkpoint_path, **settings)
        elif args.verify_proof:
            result = verify_proof(args.verify_proof, **settings)
        else:
            result = pilot_cycle(args.pilot_cycle, **settings)
    except (EOFError, OSError, ValueError) as error:
        parser.exit(1, f"M12 evidence rejected: {error}\n")
    print(json.dumps(result, indent=2))
    return 0 if result["summary"].get("status", "exact") == "exact" else 1


if __name__ == "__main__":
    raise SystemExit(main())
