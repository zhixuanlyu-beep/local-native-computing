# M19 single-stage end-to-end cost comparison

M19 isolates the costs of program supply, native result readout, and the
complete stage protocol on the 18 single-stage cases of the frozen M15
matrix. Each case is built and reduced four ways from the same external
numeral, schedule, and seed.

| Construction | Program supply | Result port |
|---|---|---|
| A | M16 ordinary compile | passive |
| B | bare compiler extensions and one shared initial `!Gamma` | passive |
| C | M16 ordinary compile | existing bounded native reader |
| D | bare compiler extensions and one shared initial `!Gamma` | existing bounded native reader |

The paired differences measure one change at a time. `B-A` changes program
supply while retaining the passive port. `D-B` adds native readout to the
shared supply. `D-C` checks the same supply change with readout present, and
`C-A` checks readout under ordinary compilation. The complete M18
`direct-first` single-stage cost minus D measures the protocol machinery that
M19 removes.

## Reproduce

Run from `ic-research-docs`.

```sh
python -m ic_m19 --smoke
python -m ic_m19 --matrix
python -m ic_m19 --verify-report results/m19_single_stage_cost.json.gz
python -m ic_m19 --verify-report results/m19_single_stage_cost.json.gz --rerun
```

The smoke command executes variants A through D for the FIFO cases starting
at 0, 2, and 9. The matrix command first runs the same 12 executions, then
all 18 cases in each of the four variants, then independently reconstructs
and reruns all 72 matrix executions. A complete campaign therefore contains
72 measured matrix executions and 72 independent replays in addition to the
12 smoke executions.

The campaign defaults to four workers and the M15 bounds of 2,000,000
primitive interactions and 250,000 live cells per case. Each phase defaults
to an eight-hour wall-clock limit. `--workers`, `--seconds`, `--checkpoint`,
and `--fresh` adjust the run. Checkpoints bind the source files, matrix,
smoke cases, variants, budgets, and six input artifacts. A source or input
change invalidates an otherwise successful checkpoint.

`--verify-report` checks the saved report and compact trace without rerunning.
Adding `--rerun` reconstructs every measured execution from its archived
constructor and compares the new ordered pair batches with the archived
batches. It also requires normalized graph, result, resource, and ready
evidence to agree. A failed case or phase limit leaves the report in
the `incomplete` state, writes its failure evidence, and prevents an M20
recommendation.

## Evidence and validation

A must reproduce the exact M16 host single-stage archive. The validator checks
the ordinary compile's M16 graph digests, interaction count, ordered pair
batches, cell counts, result, peak, and cumulative allocation. The report
retains A's `m16_initial_graph_sha256` and `m16_final_graph_sha256` separately
from the M19 graph digests.

Every variant checks the resource ledger against its primitive rule census,
retained final graph, and budget. The final graph must be port-graph
isomorphic to an independently compiled result terminal. For C and D, that
reference also contains the ready loop, and the run must observe the exact
ready loop during reduction. Passive A and B must decode the same result
without producing ready.

The compact trace archive retains the initial and final graph digests plus
ordered interaction batches. The full report retains each final graph for
independent terminal validation. Initial graph syntax and wall-clock fields
are omitted from compact records to keep the archive small. Atomic checkpoints
retain the execution records used to resume an interrupted phase.

Run the focused integrity checks.

```sh
python -m unittest tests.m19_campaign_integrity tests.m19_evidence_integrity -v
```

## Smoke evidence

All 12 smoke executions passed. A matched M16 exactly on every graph, resource,
result, and ordered interaction batch. B and D installed one shared initial
`!Gamma`. C and D each produced a terminal READY Loop, and all four variants
decoded the independent integer result.

| FIFO input | Variant | Primitive interactions | Cumulative allocations | Peak live cells | Ready step |
|---|---:|---:|---:|---:|---:|
| 0 | A | 21,912 | 50,965 | 7,597 | — |
| 0 | B | 38,866 | 84,873 | 7,227 | — |
| 0 | C | 39,205 | 85,552 | 10,316 | 4,818 |
| 0 | D | 56,159 | 119,460 | 7,898 | 25,480 |
| 2 | A | 450,840 | 923,697 | 49,697 | — |
| 2 | B | 488,524 | 999,065 | 49,697 | — |
| 2 | C | 496,699 | 1,015,416 | 52,386 | 375,819 |
| 2 | D | 534,383 | 1,090,784 | 52,386 | 413,701 |
| 9 | A | 762,690 | 1,543,543 | 73,871 | — |
| 9 | B | 872,929 | 1,764,021 | 73,871 | — |
| 9 | C | 801,409 | 1,620,982 | 76,650 | 685,908 |
| 9 | D | 911,648 | 1,841,460 | 76,650 | 796,062 |

Across these three cases, ordinary compile to shared supply (`B-A`) added
164,877 interactions and 329,754 symbolic allocations. Adding readout under
shared supply (`D-B`) added 101,871 interactions and 203,745 allocations.
The paired controls gave `D-C` 164,877 interactions and 329,754 allocations
for supply, and `C-A` 101,871 interactions and 203,745 allocations for readout.
Both changes increased cost in the smoke set. The paired effects had the same
sign.

The archived smoke report binds three cases, 12 executions, and 12 compact
trace records. Its status is `passed` and its failure ledger is empty. The
smoke summary deliberately makes no M20 choice. A recommendation requires the
complete 18-case matrix, all 72 independent replays, a unique largest positive
contrast, and no opposite-sign effect between the paired controls.

## Matrix results

All 72 matrix executions and 72 independent replays passed. Every replay
reproduced its execution record and ordered pair batches. The 36
native-readout executions each retained the expected result and produced
`READY`. The compact trace contains all 72 records, and the failure ledger
is empty.

| Path | Primitive interactions | Cumulative symbolic allocations | Worst live-cell peak |
|---|---:|---:|---:|
| A: compiled, passive | 6,839,562 | 13,963,050 | 99,997 |
| B: shared supply, passive | 7,735,539 | 15,755,004 | 110,363 |
| C: compiled, native readout | 7,450,788 | 15,185,520 | 102,776 |
| D: shared supply, native readout | 8,346,765 | 16,977,474 | 113,142 |
| M18 `direct-first` protocol | 8,412,345 | 17,166,810 | 116,402 |

The two supply contrasts agree exactly. `B-A` and `D-C` each add 895,977
interactions and 1,791,954 symbolic allocations. The two readout contrasts
also agree. `D-B` and `C-A` each add 611,226 interactions and 1,222,470
allocations. The full M18 `direct-first` protocol adds 65,580 interactions
and 189,336 allocations over D.

| Schedule | A | B | C | D | M18 |
|---|---:|---:|---:|---:|---:|
| FIFO | 73,871 | 73,871 | 76,650 | 76,650 | 79,908 |
| LIFO | 99,997 | 110,363 | 102,776 | 113,142 | 116,402 |
| Seeded | 75,093 | 77,055 | 77,788 | 78,422 | 83,182 |

Each peak is the maximum over the six inputs for that schedule. Shared
supply produces the same FIFO peak with either output port. The native reader
increases both FIFO peaks by 2,779 cells. The LIFO and seeded maxima increase
under both changes.

### Per-case costs

| Input | Schedule | A interactions | B interactions | C interactions | D interactions |
|---:|---|---:|---:|---:|---:|
| 0 | FIFO | 21,912 | 38,866 | 39,205 | 56,159 |
| 0 | LIFO | 21,912 | 38,866 | 39,205 | 56,159 |
| 0 | Seeded | 21,912 | 38,866 | 39,205 | 56,159 |
| 1 | FIFO | 165,346 | 192,665 | 189,781 | 217,100 |
| 1 | LIFO | 165,346 | 192,665 | 189,781 | 217,100 |
| 1 | Seeded | 165,346 | 192,665 | 189,781 | 217,100 |
| 2 | FIFO | 450,840 | 488,524 | 496,699 | 534,383 |
| 2 | LIFO | 450,840 | 488,524 | 496,699 | 534,383 |
| 2 | Seeded | 450,840 | 488,524 | 496,699 | 534,383 |
| 3 | FIFO | 462,034 | 510,083 | 507,893 | 555,942 |
| 3 | LIFO | 462,034 | 510,083 | 507,893 | 555,942 |
| 3 | Seeded | 462,034 | 510,083 | 507,893 | 555,942 |
| 4 | FIFO | 417,032 | 475,446 | 448,609 | 507,023 |
| 4 | LIFO | 417,032 | 475,446 | 448,609 | 507,023 |
| 4 | Seeded | 417,032 | 475,446 | 448,609 | 507,023 |
| 9 | FIFO | 762,690 | 872,929 | 801,409 | 911,648 |
| 9 | LIFO | 762,690 | 872,929 | 801,409 | 911,648 |
| 9 | Seeded | 762,690 | 872,929 | 801,409 | 911,648 |

Interaction totals are identical across schedules for a fixed input and
variant. The schedule changes which active pairs run first and therefore the
peak, while the terminal result and reduction census remain the same.

The positive program-supply contrast is the sole follow-up selected by this
matrix. The matching `D-C` contrast confirms that the cost persists when the
native reader is already present. This evidence justifies revisiting the
first-stage one-copy `!Gamma` fanout in M20.

The 54-case gate applies to the selected M20 optimization. It uses M18
`direct-first` as the baseline. The candidate must pass semantic and
independent replay checks, strictly reduce total primitive interactions, and
keep both cumulative symbolic allocations and the worst single-case live-cell
peak at or below the M18 values. M19 measured this construction on the 18
single-stage cases.

[Smoke report](../results/m19_smoke.json.gz) ·
[Smoke trace archive](../results/m19_smoke_trace.json.gz) ·
[Smoke failure ledger](../results/m19_smoke_failures.json) ·
[Matrix report](../results/m19_single_stage_cost.json.gz) ·
[Matrix trace archive](../results/m19_replay_trace.json.gz) ·
[Matrix failure ledger](../results/m19_failures.json)
