# CPU execution of simultaneous gamma/epsilon waves

The [registered protocol](OBSERVER_CPU_WAVE_PROTOCOL.md) measures
the eager frontier model on a CPU. The executable accepts the
gamma/epsilon fragment of the compiled predicate graphs. The
[ideal span experiment](OBSERVER_LOGIC_SPAN_RESULTS.md) supplies
frozen inputs and independent semantic expectations.
The [protocol](https://github.com/zhixuanlyu-beep/local-native-computing/commit/f299c2775eaf84d31aafe7cb7eb2bc9673a1d5ab)
and [implementation with its pilot](https://github.com/zhixuanlyu-beep/local-native-computing/commit/f035c59b9159900023b0d6a579c9ab8c59e9d8ad)
were published before the larger cases were timed.

## Simultaneous contraction

Each active principal pair contributes its local replacement.
A gamma–gamma pair connects opposite auxiliaries in two bridges.
A gamma–epsilon pair attaches a fresh eraser principal to each
of the gamma's auxiliaries. An epsilon–epsilon pair has no
remaining ports. The active principal links themselves disappear.

The old matching restricted to the affected wires and the new
bridges form a disjoint union of paths and cycles. An old auxiliary
port being removed has one incident old wire and one new bridge.
A surviving endpoint and a newly allocated eraser have degree one.
Each open component therefore produces the wire between its two
ends, and each closed component contributes one cyclic wire.
Sequential primitive contraction composes the same connections
in a different order. Counting closed components and retaining
every open endpoint gives the same graph after the whole wave.
[Lafont, *Interaction Combinators*, Proposition 1](https://doi.org/10.1006/inco.1997.2643)

The runtime assigns fresh IDs in numeric frontier order. Its
workers read the same immutable graph and trace the paths from their
assigned endpoints. Each path is walked from both ends, and the
lower-numbered end emits its edge. Both walks stamp internal ports
with the same wave index. After every worker returns, the coordinator
counts the unmarked cycles and commits the new wires. Only new
principal–principal wires can seed the next frontier. Worker threads
are persistent, and waves below the registered threshold use the
coordinator alone.

This implementation deliberately keeps frontier preparation,
cycle detection and edge publication on the coordinating thread.
Resolving paths measures dispatch, local wire traversal and the
wait for workers. Speed comparisons apply to this implementation
and the recorded machine. Earlier parallel interaction-net
implementations investigate different synchronization and execution
strategies. [Kahl, *A Simple Parallel Implementation of Interaction Nets in Haskell*](https://arxiv.org/abs/1504.02603)

## Verification and measurement

The audit uses a sequential Python reducer with numeric frontier
ordering as an independent reference. It compares every frontier's
cell pairs and cumulative cycle count, then compares all surviving
typed cells and edges. The depth-three cases use literal rules.
The synthetic fixtures include a 129-bridge open path, an erased
path, auxiliary feedback, fresh erasers wired to each other, and
160 paths that force the worker pool to dispatch. The audit checks
terminal matching and work for every timed repetition. Phase timers
record preparation, resolution and commit within normalization time.

## Registered results

All 18 graphs, including 13 observer graphs and five synthetic
fixtures, match the reference at every tested thread count. The
54 exact comparisons check ordered frontier pairs, cumulative
wire cycles at every frontier, and the full typed terminal matching.
For observer graphs they also recover the archived work, widths and
query record. [Raw correctness and timing evidence](../results/observer_native/cpu-wave-matrix.json.gz)

| All-one workload | 1 thread (ms) | 2 threads (ms) | 4 threads (ms) | Paired 4-thread speedup | 4-thread dispatches / waves | Longest open splice path |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Depth 24, six rounds, frame | 55.25 | 76.01 | 61.70 | 0.808× | 124 / 165 | 17 |
| Depth 24, six rounds, strict | 42.57 | 51.20 | 54.64 | 0.779× | 224 / 339 | 9 |
| Depth 24, eight rounds, frame | 10.16 | 14.97 | 14.42 | 0.696× | 144 / 202 | 17 |
| Depth 24, eight rounds, strict | 15.83 | 26.12 | 33.91 | 0.486× | 216 / 434 | 5 |
| Depth 48, twenty-four rounds, strict | 40.14 | 71.74 | 75.91 | 0.507× | 589 / 1,463 | 3 |

The elapsed columns are medians of six runs on the recorded Windows
host with eight reported logical CPUs. Paired speedup is the median
of the six within-pass elapsed-time ratios. The 90 raw samples include
all three phase timers and the archive identifies the compiled binary.

Every workload missed the preregistered four-thread speedup target
of 1.10×. On the depth-48 graph the median resolution phase increased
from 6.11 ms with one thread to 39.15 ms with four. That phase includes
worker dispatch and joining, so the timing does not isolate their costs
from path traversal. In the depth-24 six-round plan the frame layout
has fewer waves and a higher single-thread median than the strict
layout. These comparisons show why the abstract wave count alone
does not predict normalization time on this reducer and host.

The Windows archive SHA-256 is
`190ab1b6765f48cc6a027d27b43d39528405d92cf5ecff084a6086b4ff6d4364`.

## Independent platform replay

GitHub Actions rebuilt the reducer on an Ubuntu runner with four
reported and available logical CPUs. It reconstructed all 18 graphs
and the 54 exact comparisons, and repeated the full set of 90 elapsed
samples. The deterministic records match the Windows archive.
Linux four-thread paired ratios range from 0.445× to 0.724×.
All five predictions miss on this runner as well. The depth-48 median
resolution phase rises from 2.88 ms to 14.96 ms. The machines have
different hardware and Rust toolchains, so this replay supports a
qualitative replication for this implementation and workload set.
[Linux job](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47970049229/job/147153544496)
· [Linux raw samples](../results/observer_native/cpu-wave-linux.json.gz)

The Linux archive SHA-256 is
`fb03db22312fc78b60b776a2d44b054990b63d953d77ce61727e4f22263d909f`.

## Reproduction

From the repository root, with a Rust toolchain and Python 3.11 or
later, build the dependency-free crate in release mode. On Windows,
run the build from an MSVC developer shell and append `.exe` to the
binary path below.

```sh
python -m pip install -r requirements.txt
cargo build --release --locked --manifest-path native/observer_wave/Cargo.toml
python -m observer_native.cpu_wave --binary native/observer_wave/target/release/observer-wave --verify results/observer_native/cpu-wave-matrix.json.gz --measure-output cpu-wave-local.json.gz
```

With `--verify`, topology, frontier and terminal evidence must
reconstruct exactly. `--measure-output` runs the same timing schedule
on the local host and preserves all elapsed samples. Clock values
are host measurements and vary across reruns.

The [subsequent empty-dispatch experiment](OBSERVER_CPU_DISPATCH_RESULTS.md)
tests a controlled change to the resolution phase on the same five inputs.
