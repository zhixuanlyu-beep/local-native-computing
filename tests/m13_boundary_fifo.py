"""Replay every IR class's boundary cases through both construction paths."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ic_m10_verify import require
import ic_m12_freeze as frozen
import ic_m12_runtime as m12
import ic_m13_runtime as m13


VECTORS = (
    (False,) * 18,
    (True,) * 18,
    tuple(index % 2 == 0 for index in range(18)),
    tuple(index % 3 == 0 for index in range(18)),
)


def _worker(job):
    row, budget, engine = job
    evidence = []
    for use_templates in (False, True):
        replay = m13.template_replay("cycle4", budget, engine=engine,
                                     use_templates=use_templates)
        prepared = replay.prepare(row["candidate"])
        records = []
        for index, bits in enumerate(VECTORS):
            case = replay.build(row["candidate"], prepared, bits, index)
            record = replay.full(case)
            records.append(record)
            require(record["status"] == "passed" and record["whole_graph_matches_reference"],
                    f"M13 boundary FIFO failed for {row['representative']}")
        evidence.append(records)
    require(evidence[1] == evidence[0],
            f"M13 boundary FIFO records differ for {row['representative']}")
    return {
        "representative": row["representative"],
        "representation": row["prepared"]["compiled"].transform.representation,
        "vectors": [list(bits) for bits in VECTORS],
        "record_sha256": m12._digest(evidence[1]),
        "maximum": max(record["steps"] for record in evidence[1]),
        "status": "passed",
    }


def main():
    bindings = frozen.require_frozen()
    classes, _ = m12.classify_candidates(bindings["candidates"], "cycle4")
    require(len(classes) == 242, "M13 boundary FIFO requires all 242 cycle4 classes")
    jobs = ((row, bindings["budget"], "python") for row in classes)
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(_worker, jobs))
    require({row["representation"] for row in rows} == {"S", "P"},
            "M13 boundary FIFO must cover both representations")
    require(len(rows) == 242, "M13 boundary FIFO class coverage is incomplete")
    print(f"M13 boundary FIFO: {len(rows)} classes, {len(rows) * len(VECTORS)} cases, all records identical")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
