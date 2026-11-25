"""Freeze, build, and independently verify the full cycle4 FIFO proof."""

import argparse
from concurrent.futures import as_completed
import json
from math import inf
from pathlib import Path
import sys
from time import perf_counter

from ic_coherent_feedback import read_json, spec_digest
from ic_m9 import _atomic_json
from ic_m10_verify import fields, require, same
from ic_m11_runtime import _native_path
from ic_m12 import (
    ENGINES, M11_EXCLUSION, _add_metrics, _check_classes, _class_identity,
    _maximum, _summarize, _witness_kind, _worker_pool,
)
from ic_m12_freeze import _file_digest, resolve_reference
from ic_m12_runtime import classify_candidates
from ic_m14_freeze import (
    BATCH_SIZE, DEFAULT_WORKERS, FREEZE, FULL_INPUT_COUNT, MAX_SEGMENT_SECONDS, PROOF,
    TOPOLOGY, VERSION, WALL_BUDGET_SECONDS, check_output, freeze, full_domain, require_frozen,
)
from ic_m14_runtime import Scan, sample, scan


class SegmentExpired(Exception):
    """All in-flight batches have been saved at the segment deadline."""


class Session:
    def __init__(self, pool, budget, engine, checkpoint, deadline, *, inputs=None, batch_size=BATCH_SIZE,
                 constructor="literal"):
        self.pool = pool
        self.budget = budget
        self.engine = engine
        self.checkpoint = checkpoint
        self.deadline = deadline
        self.inputs = inputs
        self.batch_size = batch_size
        self.constructor = constructor
        self.metrics = {"class_scans": 0, "completed_class_scans": 0, "witnesses": {}}
        self.attempts = {}
        self.coverage = {}

    def job(self, row, upper, expected=None):
        count = FULL_INPUT_COUNT if self.inputs is None else len(self.inputs)
        return Scan(row, self.budget, count, self.batch_size, upper, self.engine, self.checkpoint, self.deadline,
                    expected, self.inputs, self.constructor)

    def scans(self, rows, upper, expected=None):
        pending = [row for row in rows if (row["representative"], upper) not in self.attempts]
        jobs = [(row["representative"], self.job(row, upper, None if expected is None
                                                 else expected[row["representative"]])) for row in pending]
        if self.pool is None:
            results = ((key, scan(job)) for key, job in jobs)
        else:
            futures = {self.pool.submit(scan, job): key for key, job in jobs}
            results = ((futures[future], future.result()) for future in as_completed(futures))
        expired = False
        for key, (evidence, work) in results:
            _add_metrics(self.metrics, work)
            self.metrics["class_scans"] += 1
            self.coverage.setdefault(str(upper), {})[key] = {
                "visited_inputs": work.get("graph_constructions", 0),
                "complete_correct_inputs": work.get("complete_replays", 0),
                "completed_scan": evidence is not None,
            }
            if evidence is None:
                expired = True
                continue
            self.metrics["completed_class_scans"] += 1
            if evidence["witness"] is not None:
                self.metrics["witnesses"].setdefault(str(upper), {})[key] = evidence["witness"]
            self.attempts[key, upper] = evidence
        if expired:
            raise SegmentExpired
        return {row["representative"]: self.attempts[row["representative"], upper] for row in rows}


def search(session, classes, seeds, lower, m11_winners, order, domain):
    evidence = session.scans(seeds, lower)
    optimum = lower if any(_maximum(item) == lower for item in evidence.values()) else None
    if optimum is None:
        seed_ids = {row["representative"] for row in seeds}
        incorrect = {rep for rep, item in evidence.items() if _witness_kind(item) == "wrong-normal-form"}
        for row in [*seeds, *(row for row in classes if row["representative"] not in seed_ids)]:
            rep = row["representative"]
            if rep in incorrect:
                continue
            optimum = _maximum(session.scans([row], None)[rep])
            if optimum is not None:
                break
        evidence = session.scans(classes, optimum)
        if optimum is not None:
            best = min(cost for item in evidence.values() if (cost := _maximum(item)) is not None)
            if best < optimum:
                # Complete records at the final incumbent were already normalized.
                keep = {rep: item for rep, item in evidence.items() if _maximum(item) == best}
                evidence = {**keep, **session.scans([row for row in classes if row["representative"] not in keep],
                                                   best)}
                optimum = best
    rows = [{**_class_identity(row), "evidence": evidence.get(row["representative"], M11_EXCLUSION)}
            for row in classes]
    summary = _summarize(rows, order, optimum)
    _check_classes(rows, summary, classes, domain, lower, m11_winners, order, session.batch_size)
    return rows, summary


def _catalog(bindings):
    candidates = bindings["candidates"]
    order = [row["id"] for row in candidates]
    classes, metrics = classify_candidates(candidates, TOPOLOGY)
    same(sorted(member for row in classes for member in row["members"]), order,
         "IR class partition differs from frozen raw candidate order")
    optimum = bindings["m11"]["optima"][TOPOLOGY]
    winners = set(optimum["winners"])
    seeds = sorted((row for row in classes if winners.intersection(row["members"])),
                   key=lambda row: row["candidate"]["canonical"])
    require(len(seeds) == 32 and all(winners.issuperset(row["members"]) for row in seeds),
            "M11 ties must occupy 32 complete exact ordered IR classes")
    return classes, seeds, optimum["upper_bound"], winners, order, metrics


def _verify_m11(bindings, engine, workers):
    from ic_m11 import verify_proof

    parent = bindings["m11"]
    return verify_proof(resolve_reference(parent["proof_path"]), freeze_path=resolve_reference(parent["freeze_path"]),
                        workers=min(2, workers), engine=engine)


def _duration(value):
    require(type(value) in (float, int) and 0 < value <= MAX_SEGMENT_SECONDS,
            "M14 segment must be positive and at most eight hours")
    return value


def _native_digest(engine):
    return _file_digest(_native_path()) if engine == "native-c" else None


def _check_constructor(constructor, engine, workers):
    require(constructor in ("literal", "template"), "unknown M14 constructor")
    if constructor == "template":
        from ic_m13_accept import require_adoption

        require(require_adoption(engine=engine, workers=workers),
                "M13 found no end-to-end template speedup for this configuration")


def _run(path, freeze_path, checkpoint_path, workers, engine, segment_seconds, *, verify, constructor="literal"):
    started = perf_counter()
    deadline = started + _duration(segment_seconds)
    bindings = require_frozen(freeze_path)
    fingerprint = spec_digest(bindings)
    if not verify:
        _check_constructor(constructor, engine, workers)
        check_output(path, freeze_path, bindings)
    classes, seeds, lower, m11_winners, order, catalog_work = _catalog(bindings)
    domain = full_domain()
    label = "verify" if verify else "build"
    root = checkpoint_path or path.with_name(f".{path.name}.work")
    native_sha256 = _native_digest(engine)
    if verify:
        proof = read_json(path)
        fields(proof, ("contract", "freeze_sha256", "topology", "classes", "summary"), "invalid M14 proof fields")
        same(proof["contract"], VERSION, "unknown M14 proof contract")
        same(proof["freeze_sha256"], fingerprint, "M14 proof names a different freeze")
        same(proof["topology"], TOPOLOGY, "incorrect M14 proof topology")
        rows, summary = proof["classes"], proof["summary"]
        _check_classes(rows, summary, classes, domain, lower, m11_winners, order, BATCH_SIZE)
        identity = spec_digest(proof)
    else:
        identity = spec_digest({"engine": engine, "native_sha256": native_sha256, "constructor": constructor})
    checkpoint = root / label / fingerprint / identity
    m11 = _verify_m11(bindings, engine, workers)
    report = {"contract": VERSION, "phase": label, "freeze_sha256": fingerprint, "engine": engine,
              "constructor": constructor, "native_sha256": native_sha256, "workers": workers,
              "checkpoint": str(checkpoint), "archive": str(path), "m11_wall_seconds": m11["wall_seconds"],
              "m10_archive_present": resolve_reference("results/m10_topology.json.gz").exists(),
              "python_version": sys.version.split()[0], "seed_classes": len(seeds),
              "planned_seed_inputs": len(seeds) * len(domain), "candidate_count": len(order)}
    with _worker_pool(workers) as pool:
        session = Session(pool, bindings["budget"], engine, checkpoint, deadline, constructor=constructor)
        try:
            if verify:
                expected = {row["representative"]: row["evidence"] for row in rows
                            if row["evidence"] != M11_EXCLUSION}
                replayed = [row for row in classes if row["representative"] in expected]
                session.scans(replayed, summary["best_known_worst_fifo_interactions"], expected)
            else:
                rows, summary = search(session, classes, seeds, lower, m11_winners, order, domain)
        except SegmentExpired:
            report["status"] = "paused"
        else:
            if not verify:
                proof = {"contract": VERSION, "freeze_sha256": fingerprint, "topology": TOPOLOGY,
                         "classes": rows, "summary": summary}
                _atomic_json(path, proof)
            report.update(status="verified" if verify else "built", summary=summary,
                          archive_bytes=path.stat().st_size, proof_sha256=spec_digest(proof),
                          replayed_classes=sum(row["evidence"] != M11_EXCLUSION for row in rows))
    return {**report, "wall_seconds": perf_counter() - started, "catalog": catalog_work,
            "metrics": session.metrics, "coverage_by_bound": session.coverage}


def build_proof(path=PROOF, *, freeze_path=FREEZE, checkpoint_path=None, workers=DEFAULT_WORKERS, engine="python",
                segment_seconds=MAX_SEGMENT_SECONDS, constructor="literal"):
    return _run(Path(path), Path(freeze_path), Path(checkpoint_path) if checkpoint_path is not None else None,
                workers, engine, segment_seconds, verify=False, constructor=constructor)


def verify_proof(path=PROOF, *, freeze_path=FREEZE, checkpoint_path=None, workers=DEFAULT_WORKERS,
                 segment_seconds=MAX_SEGMENT_SECONDS):
    return _run(Path(path), Path(freeze_path), Path(checkpoint_path) if checkpoint_path is not None else None,
                workers, "python", segment_seconds, verify=True)


def measure(freeze_path=FREEZE, *, workers=DEFAULT_WORKERS, engine="python", constructor="literal"):
    """Measure terminal replay on a spread of 256-input batches from the seed classes."""
    bindings = require_frozen(freeze_path)
    _check_constructor(constructor, engine, workers)
    _, seeds, lower, _, _, _ = _catalog(bindings)
    passes = []
    for label, backend, route in (("build", engine, constructor), ("verify", "python", "literal")):
        started = perf_counter()
        total = {}
        witnesses = []
        with _worker_pool(workers) as pool:
            session = Session(pool, bindings["budget"], backend, None, inf, constructor=route)
            jobs = [(session.job(row, lower), (index * (FULL_INPUT_COUNT // (len(seeds) * BATCH_SIZE))
                                              * BATCH_SIZE,)) for index, row in enumerate(seeds)]
            if pool is None:
                results = (sample(*job) for job in jobs)
            else:
                results = (future.result() for future in as_completed([pool.submit(sample, *job) for job in jobs]))
            for work, failures in results:
                _add_metrics(total, work)
                witnesses.extend(failures)
        seconds = perf_counter() - started
        projected = seconds * FULL_INPUT_COUNT / BATCH_SIZE
        passes.append({"phase": label, "engine": backend, "constructor": route, "wall_seconds": seconds,
                       "projected_replay_seconds": projected, "metrics": total, "witnesses": witnesses})
    return {"contract": VERSION, "freeze_sha256": spec_digest(bindings), "workers": workers, "phases": passes,
            "projected_replay_seconds": sum(row["projected_replay_seconds"] for row in passes),
            "wall_budget_seconds": WALL_BUDGET_SECONDS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", nargs="?", const=FREEZE, type=Path, metavar="PATH")
    mode.add_argument("--build-proof", nargs="?", const=PROOF, type=Path, metavar="PATH")
    mode.add_argument("--verify-proof", nargs="?", const=PROOF, type=Path, metavar="PATH")
    mode.add_argument("--measure", action="store_true")
    parser.add_argument("--freeze-path", type=Path, default=FREEZE)
    parser.add_argument("--checkpoint-path", type=Path)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--engine", choices=ENGINES, default="python")
    parser.add_argument("--constructor", choices=("literal", "template"), default="literal")
    parser.add_argument("--segment-seconds", type=float, default=MAX_SEGMENT_SECONDS)
    args = parser.parse_args()
    common = {"freeze_path": args.freeze_path, "workers": args.workers, "checkpoint_path": args.checkpoint_path,
              "segment_seconds": args.segment_seconds}
    if args.freeze is not None:
        report = {"freeze": str(args.freeze), "freeze_sha256": spec_digest(freeze(args.freeze))}
    elif args.measure:
        report = measure(args.freeze_path, workers=args.workers, engine=args.engine, constructor=args.constructor)
    elif args.build_proof is not None:
        report = build_proof(args.build_proof, engine=args.engine, constructor=args.constructor, **common)
    else:
        if args.engine != "python" or args.constructor != "literal":
            parser.error("independent verification uses Python with literal construction")
        report = verify_proof(args.verify_proof, **common)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
