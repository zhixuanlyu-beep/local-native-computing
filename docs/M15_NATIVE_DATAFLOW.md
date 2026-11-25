# M15 native result-number dataflow

One prewired IC network executes up to three feedback stages. The builder
installs the first natural number and leaves later INIT inputs open. The
bounded result reader retains each completed result. For `SQ(k)` it
reconstructs a second unary chain from the actual selected `S` and `Z`
constructors and wires that number to the next INIT. Native completion
releases the next stage. For `BR(lo, hi)` the reader keeps both bounds and
the native continuation erases every unstarted stage.

## Fixed matrix and acceptance

The 54 cases are the product of first inputs `0, 1, 2, 3, 4, 9`, lengths
1 through 3, and FIFO, LIFO, and seeded scheduling with seed 17. An
independent integer square-root recurrence gives the expected result at
each stage. The verifier compares decoded results, native event order
and handoff values, complete terminal graphs, and the exact interaction
stream. Skipped outputs consist of the declared epsilon placeholders.

All 54 cases reached their expected complete terminal. They contain 84
activated stages, 30 handoffs, and 24 skipped stages. In all three schedules
the length-three case starting at 9 produced `SQ(3)`, passed 3 into the
second INIT, retained `BR(1,2)`, and left the third stage unactivated. This
case took 1,486,576 primitive interactions under each of the three
schedules. The full matrix took 34,635,123 interactions.

The report retains four rejected mutations of the key case. They reorder
native events, change a mirrored unary constructor, omit the skipped-stage
cleanup event, and add a terminal wire cycle. The checks bind each
rejection to the original accepted evidence.

## Reproduction

Run from the repository root.

```sh
python -m ic_m15_evidence --workers 4
python -m ic_m15_evidence --verify-report results/m15_native_dataflow.json.gz
python -m ic_m15_evidence --verify-report results/m15_native_dataflow.json.gz --replay-trace results/m15_native_dataflow.ictrace.gz
python ic_m15_baseline.py --restore results/m15_native_dataflow.ictrace.gz
python ic_m15_baseline.py --replay
python tests/m15_integrity.py
```

The build resumes at a committed case checkpoint. The trace stores the
ordered primitive active pairs, and primitive replay independently
reconstructs the initial graph for each case before checking those pairs.
The four-worker acceptance reconstructed all 54 cases in 1,215.326 wall
seconds using case slices of that stream. Each slice matched the archived
batch digests and replayed every recorded pair.
The result applies to the declared input matrix, reader depth, resource
budget, and schedules.
[Acceptance report](../results/m15_native_dataflow.json.gz) ·
[Primitive trace pack](../docs/M15_BASELINE.md) ·
[Independent replay measurements](../results/m15_independent_replay.json)

The flat primitive trace is ignored because it exceeds the source repository's
artifact limits. A clean checkout restores it byte for byte from the committed
raw shard pack. The report-only command runs directly from that checkout. The
`--replay-trace` command requires the restore above, while
`python ic_m15_baseline.py --replay` verifies the pack and replays it through a
temporary restored trace. [Baseline pack and digests](M15_BASELINE.md).
