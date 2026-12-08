# One traversal per open splice path

The [prior CPU study](OBSERVER_CPU_DISPATCH_RESULTS.md) found that the
resolution penalty under dispatch depends strongly on the host. The
[registered one-walk experiment](OBSERVER_CPU_PATHS_PROTOCOL.md) tests
a property of the matching itself and measures the time to realize it.
It uses one thread in both arms.
The [protocol commit](https://github.com/zhixuanlyu-beep/local-native-computing/commit/209a7391b69d3b95689778155f8241f708820a47)
and [runner commit](https://github.com/zhixuanlyu-beep/local-native-computing/commit/7c292c79272a5edb2dea1c1434a30cc4b2842845)
precede the registered timing.

## Exact bridge count

At a wave boundary, the current port matching and rule bridges form
alternating paths and cycles on the affected ports. An internal port
has one old wire and one bridge. An open path has two terminals. They
can be surviving ports or fresh eraser principals. Distinct paths have
disjoint internal ports.

The two-ended reducer starts at both terminals. In either direction it
traverses all of the path's rule bridges, then the lower terminal's walk
emits its wire. The one-walk reducer uses the same per-wave marks as the
cycle pass. On the first visit it marks every internal port and emits
the wire between the two terminals. The other terminal's inward port
is marked, so its walk is skipped. Open paths therefore contribute
exactly one bridge traversal per bridge, compared with two in the
two-ended reducer. Unmarked closed components still contribute one
closed wire each. The timing counter measures open bridges only.

Both modes produce the same matching and cycles after each wave. Their
fresh eraser names and active pair ordering are fixed by the same code,
so induction gives identical complete frontier traces. The proof uses
sequential processing of terminals. An endpoint test alone cannot
establish single ownership when both endpoints are processed concurrently.

## Windows results

All 18 graphs match the frozen frontiers and typed terminal graphs in
both arms. Every one of the 2,966 waves matches the exact bridge ratio,
including the waves with no open bridge visits. The counts below sum
only the one-walk visits. For instance, the depth-48 run drops from
599,112 to 299,556 visits and retains the same primitive work.

| Workload | One-walk bridge visits | Resolution speed ratio | Normalization, two walks (ms) | Normalization, one walk (ms) |
| --- | ---: | ---: | ---: | ---: |
| Depth 24, six rounds, frame | 238,752 | 1.102× | 39.588 | 39.338 |
| Depth 24, six rounds, strict | 299,952 | 1.344× | 38.398 | 34.632 |
| Depth 24, eight rounds, frame | 101,508 | 0.857× | 10.661 | 13.290 |
| Depth 24, eight rounds, strict | 139,588 | 1.008× | 14.642 | 15.310 |
| Depth 48, twenty-four rounds, strict | 299,556 | 1.160× | 35.027 | 33.627 |

The registered Windows speed prediction misses. Three of the five
workloads reach `1.05×`, against a target of four. The structural result
is exact. The measured resolution and normalization gains vary by
workload. The one-walk arm still checks both terminals for each path, and
frontier construction, cycle detection and commit are also charged by
the normalization timer. [Windows raw samples and evidence](../results/observer_native/cpu-paths-windows.json.gz)

An exploratory within-pass comparison finds that only the depth-24
six-round strict case finishes normalization faster in all six one-walk
runs. In the six-round frame case, the resolution median ratio is
1.102×, and one-walk resolution is faster in three of six individual
pairs. The predeclared decision uses the ratio of medians.

The Windows archive SHA-256 is
`2b9950e211efe5d4601b718bb03f4040e83f9af673803c2d465ab8f4613c3c31`.

The clean-checkout run independently rebuilt the executable and
matched all 18 archived records. A supplemental literal-reference
check enumerated every perfect port matching of the cell lists
`ggee`, `ggeeee`, and `ggge`, with 105, 945 and 945 matchings. It
reduced each list's disjoint union in both modes and checked identical
frontier and terminal records and the exact bridge ratio on every wave
of each union. These three unions had no boundary ports.

## Linux replication

The hosted Linux run reconstructed all 18 exact records. Both arms
preserved the frontier and typed terminal matching. All 2,966 waves
again gave exactly half as many open bridge visits in the one-walk arm.
The run repeated the six paired passes on each of the five workloads.
[Successful Linux job](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47973708082/job/147165814214)
· [Linux raw samples](../results/observer_native/cpu-paths-linux.json.gz)

| Workload | Resolution speed ratio | Normalization, two walks (ms) | Normalization, one walk (ms) |
| --- | ---: | ---: | ---: |
| Depth 24, six rounds, frame | 1.062× | 14.081 | 13.996 |
| Depth 24, six rounds, strict | 1.085× | 17.414 | 17.279 |
| Depth 24, eight rounds, frame | 1.053× | 5.519 | 5.512 |
| Depth 24, eight rounds, strict | 1.141× | 7.628 | 7.453 |
| Depth 48, twenty-four rounds, strict | 1.142× | 15.834 | 15.566 |

Using the same numerical cutoff for comparison, all five Linux
workloads reach the `1.05×` resolution ratio. The registered decision
about Windows remains three of five. The Linux whole-normalization
medians give speed ratios of 1.001× to 1.024×. The two hosts differ in
environment and build toolchain. These data give two observations of
the workload-dependent timing gain from the same exact reduction in
bridge visits. [Published byte and timing-summary checks](OBSERVER_CPU_REPLICATION.md)

## Reconstruction

The crate generator verifies the frozen reference hashes before making
the experimental changes. One binary runs both modes. The verifier checks
each wave's bridge count, every frontier pair and cumulative closed-wire
count, the exact typed terminal graph, and the frozen predicate record.
Synthetic controls include a 129-bridge open path, a closed component,
and paths that join new erasers. The five larger workloads have six
paired timings after an untimed calibration of each arm.

```sh
python -m pip install -r requirements.txt
python -m observer_native.cpu_paths --prepare ../one-walk-replay
cargo build --locked --offline --release --manifest-path ../one-walk-replay/Cargo.toml
python -m observer_native.cpu_paths --binary ../one-walk-replay/target/release/observer-wave --verify results/observer_native/cpu-paths-windows.json.gz --measure-output ../one-walk-replay.json.gz
```

On Windows use an MSVC developer shell and append `.exe` to the binary
path. `--verify` reconstructs deterministic evidence and recomputes the
archived timing summaries. `--measure-output` runs the registered timing
order again and keeps the new host's raw samples. The Linux archive can
also be passed to `--verify`.
