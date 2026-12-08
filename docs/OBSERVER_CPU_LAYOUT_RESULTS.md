# Interleaved CPU layout rankings

The [registered layout experiment](OBSERVER_CPU_LAYOUT_PROTOCOL.md)
compares two implementations with identical depth, round budget, hidden
word and output. The frame layout balances operand delivery. The strict
layout adds a Boolean tree and its ready-token joins. The latter changes
primitive interactions and the availability of wire paths at each wave.
[Predicate constructions and exact span results](OBSERVER_LOGIC_SPAN_RESULTS.md)
The [protocol](https://github.com/zhixuanlyu-beep/local-native-computing/commit/c2c364f799a7a88a6cf40dad24540d27dbf11ce8)
and [runner](https://github.com/zhixuanlyu-beep/local-native-computing/commit/29d1c213f89baec3d4311411a609553ed6751dde)
were frozen before the experiment.

The binary and timer are those of the [frozen CPU reducer](OBSERVER_CPU_WAVE_RESULTS.md).
There are six matched cases and four timing arms per case. Build each
graph once before measurement and keep its serialized file separate from
the other graph. The release binary loads the selected file, then starts
its timer after decoding and worker creation. Calibration precedes eight
counterbalanced timing passes. Each arm occupies each position twice,
and each ordered adjacent pair appears twice. Each case therefore has
32 timed runs. The 192 samples on each host include phase times and the
whole-normalization interval. The verifier checks source and evidence
bindings, replays all frontiers, and recomputes the timing summaries.

Each reported ratio is the median of `frame time / strict time` within
paired passes for one thread count. Ratios greater than one favor the
strict layout. Both use the same executable and timer at matched thread
counts. A separate process executes each timed run. The two platform
runs use different host, compiler and OS configurations.

## Windows results

All 12 graphs preserve their frozen records, spans and primitive work.
Both thread counts match the exact numeric-order frontier trace and
typed terminal graph. The frame graph has lower span and work in
every pair. The preregistered Windows prediction holds. With six rounds
and one thread, strict reaches the `1.05×` threshold for the all-zero
and all-one words, two of the three registered words. All six
eight-round ratios favor the frame layout. [Windows raw samples](../results/observer_native/cpu-layout-windows.json.gz)

| Rounds | Hidden word | Frame / strict waves | Frame / strict work | Time ratio, one thread | Time ratio, four threads |
| ---: | --- | ---: | ---: | ---: | ---: |
| 6 | All zero | 164 / 338 | 198,165 / 240,915 | 1.164 | 0.905 |
| 6 | Mixed | 164 / 338 | 197,703 / 240,453 | 1.032 | 1.055 |
| 6 | All one | 165 / 339 | 197,241 / 239,991 | 1.146 | 0.988 |
| 8 | All zero | 201 / 433 | 82,677 / 109,277 | 0.682 | 0.778 |
| 8 | Mixed | 201 / 433 | 82,385 / 108,985 | 0.649 | 0.651 |
| 8 | All one | 202 / 434 | 82,065 / 108,665 | 0.696 | 0.641 |

In the six-round all-zero case, strict wins seven of eight single-thread
pairs despite using 174 additional waves and 42,750 additional primitive
interactions. The control fixes the word, probe sequence, round count,
reducer and default topology-construction pipeline. It varies the whole
compiled layout. The observed ranking reversal therefore leaves open
which graph or implementation details account for the timing difference.

The exploratory phase summaries locate the reversal in preparation.
In the six-round all-zero case, its single-thread median is 37.349 ms
for frame and 28.737 ms for strict. Strict has the higher medians in
both resolution and commit. Preparation includes active-pair sorting,
bridge construction and fresh cell allocation. The current timer
combines those operations, so their separate contributions remain open.

A separate untimed counting build reproduced both exact all-zero
six-round traces. It counted 2,322,964 active-pair comparisons for frame
and 2,698,003 for strict. Comparison count alone therefore gives the
opposite ranking from the measured preparation medians in this case.
To repeat the diagnostic, add a `usize` counter to Rust `Statistics` and
replace `active.sort_unstable()` with
`active.sort_unstable_by(|a, b| { stats.sort_compares += 1; a.cmp(b) })`.
Print the count after normalization and compare the frontier trace with
the archived evidence. The timed measurements use the frozen binary.

The Windows archive SHA-256 is
`b18a988552d51c577aae5d1e98685ef91e68ffc91ece603d2bd9369b67cdfae7`.

## Linux replication

The hosted Linux run reconstructed the same exact records for all
12 graphs and both thread counts before repeating the timing schedule.
It produced 192 observations across the six matched cases.
[Successful Linux job](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47976907433/job/147176420124)
· [Linux raw samples](../results/observer_native/cpu-layout-linux.json.gz)

| Rounds | Hidden word | Frame / strict time, one thread | Frame / strict time, four threads |
| ---: | --- | ---: | ---: |
| 6 | All zero | 0.799 | 0.744 |
| 6 | Mixed | 0.805 | 0.732 |
| 6 | All one | 0.794 | 0.729 |
| 8 | All zero | 0.729 | 0.703 |
| 8 | Mixed | 0.723 | 0.687 |
| 8 | All one | 0.733 | 0.702 |

The registered Linux prediction holds for all three six-round words.
At one thread, frame is 1.242× to 1.259× faster across those words.
The frame graph finishes sooner in all 96 within-pass Linux layout
comparisons across the tested cases and thread counts. The registered
Windows prediction holds for two of the three six-round words, where
strict has the higher symbolic work and wave counts and the lower
elapsed time. The reversal identifies a limit of those symbolic
counts as predictors of elapsed time for these layouts. The two hosts
also differ in CPU environment and compiler, so the reversal is a
comparison of the recorded configurations. [Published byte and timing-summary checks](OBSERVER_CPU_REPLICATION.md)

## Reconstruction

From the repository root, use Python 3.11 or later and Rust. On Windows
use an MSVC developer shell and append `.exe` to the binary path.

```sh
python -m pip install -r requirements.txt
cargo build --locked --offline --release --manifest-path native/observer_wave/Cargo.toml
python -m observer_native.cpu_layout --binary native/observer_wave/target/release/observer-wave --verify results/observer_native/cpu-layout-windows.json.gz --measure-output ../cpu-layout-replay.json.gz
```

`--verify` recreates the exact deterministic records and recomputes the
archived timing summaries. `--measure-output` records a fresh timing
sample on the current host. The Linux archive can also be passed to
`--verify`.
