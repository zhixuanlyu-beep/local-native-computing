"""Batch-level durable construction and independent FIFO replay for M14."""

from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from time import perf_counter

from ic_coherent_feedback import spec_digest
from ic_m10_verify import fields, require, same
from ic_m12 import _add_metrics, _class_identity
from ic_m12_runtime import Replay, replay_batch
from ic_m14_freeze import TOPOLOGY, input_batch


@dataclass(frozen=True)
class Scan:
    row: dict
    budget: dict
    count: int
    batch_size: int
    upper: int | None
    engine: str
    checkpoint: Path | None
    deadline: float
    expected: dict | None = None
    inputs: list | None = None
    constructor: str = "literal"

    def batch(self, start):
        stop = min(start + self.batch_size, self.count)
        return input_batch(start, stop) if self.inputs is None else self.inputs[start:stop]


def _prepare(job):
    prepared = job.row["prepared"]
    if job.constructor == "literal":
        return Replay(TOPOLOGY, job.budget, engine=job.engine), prepared, {}
    from ic_m13_runtime import template_replay, template_supported

    require(job.constructor == "template" and job.expected is None, "invalid M14 constructor")
    replay = template_replay(TOPOLOGY, job.budget, engine=job.engine)
    started = perf_counter()
    template = template_supported(job.row["candidate"], prepared, TOPOLOGY)
    return (replay, {**prepared, "template": template},
            {"template_setups": int(template is not None), "literal_layout_fallbacks": int(template is None),
             "template_setup_seconds": perf_counter() - started})


class BatchStore:
    """Persist each finished batch atomically, including its first witness."""

    def __init__(self, connection, identity):
        self.connection = connection
        with connection:
            connection.execute("CREATE TABLE IF NOT EXISTS identity (slot INTEGER PRIMARY KEY, sha256 TEXT NOT NULL)")
            connection.execute("CREATE TABLE IF NOT EXISTS batches "
                               "(start INTEGER PRIMARY KEY, payload TEXT NOT NULL, sha256 TEXT NOT NULL)")
            connection.execute("INSERT OR IGNORE INTO identity VALUES (1, ?)", (spec_digest(identity),))
        same(connection.execute("SELECT sha256 FROM identity WHERE slot = 1").fetchone()[0],
             spec_digest(identity), "checkpoint identity differs")

    @staticmethod
    def _read(row):
        start, encoded, digest = row
        payload = json.loads(encoded)
        fields(payload, ("start", "result", "work"), "invalid checkpoint payload")
        same(payload["start"], start, "checkpoint batch index differs")
        same(digest, spec_digest(payload), "checkpoint batch digest differs")
        return payload

    def rows(self):
        return [self._read(row) for row in self.connection.execute("SELECT * FROM batches ORDER BY start")]

    def save(self, start, result, work):
        payload = {"start": start, "result": result, "work": work}
        with self.connection:
            inserted = self.connection.execute("INSERT OR IGNORE INTO batches VALUES (?, ?, ?)",
                                               (start, json.dumps(payload), spec_digest(payload)))
            if inserted.rowcount == 0:
                previous = self._read(self.connection.execute("SELECT * FROM batches WHERE start = ?", (start,))
                                      .fetchone())
                same(previous["result"], result, "concurrent checkpoint evidence differs")


def _expected_batch(expected, start, batch_size):
    index = start // batch_size
    batches = expected["batches"]
    witness = expected["witness"]
    if witness is not None and witness["record"]["input_index"] // batch_size != index:
        witness = None
    return {"batch": batches[index] if index < len(batches) else None, "witness": witness}


def _scan(job, store):
    row = job.row
    evidence = {"kind": "replay", "batches": [], "witness": None}
    work = {"new_batches": 0, "resumed_batches": 0, "new_inputs": 0, "resumed_inputs": 0}
    cached = store.rows() if store is not None else []
    require(len(cached) <= len(range(0, job.count, job.batch_size)), "checkpoint has excess batches")
    replay = prepared = None
    for start in range(0, job.count, job.batch_size):
        index = start // job.batch_size
        if index < len(cached):
            entry = cached[index]
            same(entry["start"], start, "checkpoint batch omitted or reordered")
            result, batch_work = entry["result"], entry["work"]
            mode = "resumed"
        else:
            if perf_counter() >= job.deadline:
                return None, work
            setup_work = {}
            if replay is None:
                replay, prepared, setup_work = _prepare(job)
            replay.metrics = {key: 0 if type(value) is int else 0.0 for key, value in replay.metrics.items()}
            elapsed = perf_counter()
            result = replay_batch(replay, row["candidate"], prepared, job.batch(start), start, job.upper)
            batch_work = {**replay.metrics, **setup_work, "batch_wall_seconds": perf_counter() - elapsed}
            mode = "new"
        if job.expected is not None:
            expected = _expected_batch(job.expected, start, job.batch_size)
            same(result, expected, f"replay evidence differs for {row['representative']} at batch {start}")
        if mode == "new" and store is not None:
            store.save(start, result, batch_work)
        _add_metrics(work, batch_work)
        work[f"{mode}_batches"] += 1
        work[f"{mode}_inputs"] += batch_work["graph_constructions"]
        if result["batch"] is not None:
            evidence["batches"].append(result["batch"])
        if result["witness"] is not None:
            require(len(cached) <= index + 1, "checkpoint continues after a witness")
            evidence["witness"] = result["witness"]
            break
    return evidence, work


def scan(job):
    if job.checkpoint is None:
        return _scan(job, None)
    label = "unbounded" if job.upper is None else str(job.upper)
    path = job.checkpoint / label / f"{job.row['representative']}.sqlite3"
    if not path.exists() and perf_counter() >= job.deadline:
        return None, {}
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=60)) as connection:
        identity = {"class": _class_identity(job.row), "upper": job.upper, "count": job.count,
                    "batch_size": job.batch_size, "expected": job.expected, "inputs": job.inputs,
                    "engine": job.engine, "constructor": job.constructor}
        return _scan(job, BatchStore(connection, identity))


def sample(job, starts):
    started = perf_counter()
    replay, prepared, setup = _prepare(job)
    witnesses = []
    for start in starts:
        result = replay_batch(replay, job.row["candidate"], prepared, job.batch(start), start, job.upper)
        if result["witness"] is not None:
            witnesses.append(result["witness"])
    return {"class_wall_seconds": perf_counter() - started, **replay.metrics, **setup}, witnesses
