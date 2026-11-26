# M17–M18 native cost attribution and optimization

M17 profiles the accepted M15 native construction over its frozen 54 cases.
M18 measures two individual changes on the same inputs and schedules. The
[M15 baseline](M15_BASELINE.md) preserves the exact archived trajectory, and
the [M16 report](M16_END_TO_END.md) supplies the host comparison.

## Reproduce the experiments

The accepted M17-M18 source, reports, and compact traces are sealed in commit
`a2a655f` (`Seal verified M17-M18 native cost evidence`). Run these checks
from an existing clean checkout at that commit, or create a disposable worktree
first. The flat M15 trace is ignored and must be absent before restoration.

```sh
git worktree add --detach ../m19-baseline a2a655f
cd ../m19-baseline
git status --short
python ic_m15_baseline.py --verify
python ic_m15_baseline.py --restore results/m15_native_dataflow.ictrace.gz
python -m ic_m15_evidence --verify-report results/m15_native_dataflow.json.gz
python -m ic_m17 --verify-report results/m17_profile.json.gz --verify-trace results/m17_profile_trace.json.gz
python -m ic_m18 --verify-report results/m18_cost_experiments.json.gz
```

`git status --short` must print nothing. The restore command refuses to
overwrite an existing trace. The remaining commands verify the archived
reports and compact traces. Add
`--replay-trace results/m15_native_dataflow.ictrace.gz` to the M15 command
to replay its restored primitive stream. Add `--rerun` to the M18 command
to reexecute every archived case and compare the new records with the archive.

Run the campaign commands from the research repository root.

```sh
python -m ic_m17 --profile
python -m ic_m17 --verify-report results/m17_profile.json.gz --verify-trace results/m17_profile_trace.json.gz
python -m ic_m18 --smoke
python -m ic_m18 --matrix
python -m ic_m18 --verify-report results/m18_cost_experiments.json.gz
python -m ic_m18 --verify-report results/m18_cost_experiments.json.gz --rerun
```

M17 and M18 default to four local workers and the M15 bounds of 2,000,000 primitive
interactions and 250,000 live cells per case. Each phase defaults to an
eight-hour wall-clock limit. `--seconds` lowers the limit, `--checkpoint`
selects a separate directory, and `--fresh` bypasses successful checkpoints.
Completed cases advance atomically. A case interrupted by the phase limit
records its observed progress and starts again on resume. M18’s `--variant`
selects `direct-first` or `prewired-code` for an isolated run. Use separate
`--report`, `--trace`, and `--failures` paths for that run if preserving the
combined campaign archives.

The four FIFO smoke shapes cover a single stage, repeated zero handoff,
first-stage `BR`, and `9 → SQ(3) → BR(1,2)` with a third stage to clean up.
The matrix adds every M15 input and stage count under FIFO, LIFO, and seeded
selection. A second execution reconstructs each case and checks every
ordered active-pair batch against the measured run, then compares the initial
and complete final graph digests, resources, and stage events. An independent
integer recurrence and terminal construction check all per-stage results,
handoff values and order, skipped-stage cleanup, the retained library, final
enable signal, and completion signal.

## M17 attribution

The profiler labels the cells allocated by the accepted M15 constructor.
The program-code origin includes the literal `!Gamma` and the native code
fanouts. Activation includes the suspension, grant, and unpacking machinery.
The reader origin covers the output and mirror path. Continuation and cleanup
cover the remaining stage control, branch clearing, and finalization.

The profiler uses M15’s original primitive scheduler. It assigns each
interaction and its allocations to the common origin of its two agents,
or to the cross-component ledger for mixed-origin pairs. Commutation
preserves each copied kind’s origin. New erasers inherit the incoming
epsilon’s origin. These labels follow cell lineages into subsequent work,
including feedback evaluation, so a category total does not measure how
many interactions can be removed. M18 measures the savings from each change
in isolation.

All 54 profiled cases matched the accepted M15 initial and complete final
graphs, native events, ordered pair streams, and resource ledgers. The
attributed rows sum to 34,635,123 interactions and 70,722,438 symbolic
allocations, including the initial cells.

| Origin of the interacting cells | Primitive interactions | Cumulative symbolic allocations |
|---|---:|---:|
| Program code | 14,461,095 | 16,488,975 |
| Stage activation | 1,638,444 | 106,995 |
| Result readout and mirror | 421,431 | 510,216 |
| Continuation and cleanup | 4,662 | 2,844 |
| Mixed origins | 18,109,491 | 53,613,408 |

Mixed-origin interactions account for 52.3% of the matrix. Program code
paired with stage activation accounts for 14,746,062 interactions. Program
code paired with result readout or mirroring accounts for another 3,316,338.
These two pairs also dominate the mixed-origin costs in the single-stage
group. The measured M18 savings show the effect of removing the first
suspension codec or changing code delivery within those lineages.

[M17 profile report](../results/m17_profile.json.gz) ·
[M17 compact profile trace](../results/m17_profile_trace.json.gz) ·
[M17 failure ledger](../results/m17_failures.json.gz)

## Baseline costs by execution path

Six matrix cases include both an actual `SQ` handoff and cleanup of a later
stage after `BR`. These cases appear in both applicable rows.

| Execution path | Cases | M15 native interactions | M16 host interactions | Native excess |
|---|---:|---:|---:|---:|
| Single stage | 18 | 8,413,347 | 6,839,562 | 1,573,785 |
| Actual `SQ` handoff | 24 | 19,435,752 | 15,364,446 | 4,071,306 |
| Skipped stages after `BR` | 18 | 14,426,985 | 11,755,032 | 2,671,953 |

## Cost criteria

`direct-first` assembles the necessarily active first stage from the
compiler’s bare extensions and native program-code fanout. Subsequent stages
still receive their inputs after complete native `SQ` recognition. The first
stage is authorized in the initial graph. Its event uses the first trace step
as the timestamp convention.
`prewired-code` distributes one initial `!Gamma` to stage-local consumers
through a native fanout. Each stage releases its code under local control
and the `BR` path clears the unused branches.

The primary comparison is M15’s native path. M16’s host reconstruction gives
a second comparison on the same results. The ranking requires a complete
semantic and replay pass, fewer matrix interactions, and no increase in
cumulative symbolic allocations or the worst single-case peak relative to
M15. Eligible variants are ordered by interactions, allocations, and peak.

| Path | Primitive interactions | Cumulative symbolic allocations | Worst live-cell peak |
|---|---:|---:|---:|
| M15 native | 34,635,123 | 70,722,438 | 123,580 |
| M16 host | 27,681,252 | 56,640,090 | 99,997 |
| M18 direct first stage | 34,632,117 | 70,716,426 | 123,580 |
| M18 prewired code | 34,635,117 | 70,722,426 | 130,042 |

Both variants passed the 54-case execution matrix and independent replay.
Each variant replayed 30 actual numeric handoffs and verified 24 skipped
stages. **Direct first-stage assembly qualifies and is recommended.** It saved
3,006 interactions and 6,012 symbolic allocations while matching M15’s
worst peak. Prewired distribution saved six interactions and 12 allocations.
Its peak increase of 6,462 cells exceeds the acceptance limit. Both variant
peaks occurred in the LIFO case starting at 9 with three prewired stages.
Direct assembly still used 6,950,865 more interactions than M16’s host path.

[M18 report](../results/m18_cost_experiments.json.gz) ·
[M18 compact replay trace](../results/m18_replay_trace.json.gz) ·
[M18 failure ledger](../results/m18_failures.json)
