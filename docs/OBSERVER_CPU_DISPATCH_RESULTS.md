# Empty-dispatch control for the CPU wave reducer

The [previous CPU experiment](OBSERVER_CPU_WAVE_RESULTS.md) found
four-thread slowdown on the same five observer graphs on two hosts.
The resolution phase combined dispatch, traversal, collection and
waiting. The [new protocol](OBSERVER_CPU_DISPATCH_PROTOCOL.md) tests
whether retaining dispatch while returning path work to the coordinator
is sufficient to reproduce a substantial part of the penalty.
The [protocol commit](https://github.com/zhixuanlyu-beep/local-native-computing/commit/6c4f5c7efb24301ba8cc19bca8e2bfec92834809)
and [runner commit](https://github.com/zhixuanlyu-beep/local-native-computing/commit/d1d321ac3ab01da5a5428c9d8d87f1b12ebc9a76)
precede the Windows measurements.

## Three arms

The serial arm resolves paths on the coordinator. The parallel arm uses
the original four-thread allocation. The empty-dispatch arm gives the
same three background workers empty ranges and the coordinator the full
range. It sends and receives using the same channels and uses the same
eligibility threshold as the parallel arm. This retains the round trips
while changing where the paths are traversed and their overlap with the
thread wait. All three arms use one generated binary. Its source is
materialized by applying explicit small substitutions to the archived
reducer after validating the frozen source and evidence hashes.

Before timing, each arm must match the original full frontier trace,
closed-wire counts, exact terminal matching and work. The two four-thread
arms must dispatch on exactly the same waves by the common eligibility
rule. The experiment checks their dispatch counts and confirms that the
empty-dispatch workers visit zero path endpoints. The timed repetitions
recheck work, waves, worker counts and the complete terminal matching.

The recovered fraction is the empty arm's median resolution time minus
the serial median, divided by the parallel median minus the serial
median. A nonpositive denominator leaves the fraction undefined. The
fraction can exceed one because serial traversal, dispatch and waiting
can overlap differently in the two multi-threaded arms. It gives a
comparison of observed costs under the intervention. It has no additive
interpretation as a breakdown of the parallel run.

## Windows measurement

All 15 workload-arm pairs matched the frozen traces. In each workload
the parallel and empty-dispatch arms issued the same number of worker
round trips. The parallel workers visited 138,802–403,039 endpoints per
workload. The empty-dispatch workers visited zero.

| Workload | Serial resolution (ms) | Parallel resolution (ms) | Empty-dispatch resolution (ms) | Recovered fraction |
| --- | ---: | ---: | ---: | ---: |
| Depth 24, six rounds, frame | 3.880 | 8.085 | 5.391 | 35.9% |
| Depth 24, six rounds, strict | 5.379 | 21.580 | 8.646 | 20.2% |
| Depth 24, eight rounds, frame | 1.306 | 8.308 | 3.629 | 33.2% |
| Depth 24, eight rounds, strict | 1.918 | 14.731 | 7.282 | 41.9% |
| Depth 48, twenty-four rounds, strict | 4.319 | 19.929 | 12.059 | 49.6% |

The primary prediction misses. The control reproduces a positive
fraction of the resolution penalty on every workload, and reaches
the registered 50% threshold on zero of five. Thus the tested
empty-dispatch intervention leaves a substantial cost difference from
parallel traversal on this host. The contributions of memory traffic,
partition imbalance and result collection remain open. The timing
archive includes all 90 runs and the binary digest.
[Windows archive](../results/observer_native/cpu-dispatch-windows.json.gz)

The archive SHA-256 is
`8dc198ad0da6d6bba97d1a83d9fd6935f1f1ab51d67c11793f39b26f10dc9011`.

## Linux transfer test

The Ubuntu GitHub Actions runner reconstructed the same deterministic
records and repeated all 90 timings. All five cases exceed the same
50% threshold on this runner. Every workload has the same order of
median resolution times on both hosts, from serial through empty
dispatch to parallel, and the size of the recovered fraction is
host-dependent in this experiment.

| Workload | Serial resolution (ms) | Parallel resolution (ms) | Empty-dispatch resolution (ms) | Recovered fraction |
| --- | ---: | ---: | ---: | ---: |
| Depth 24, six rounds, frame | 2.714 | 5.336 | 5.032 | 88.4% |
| Depth 24, six rounds, strict | 3.678 | 8.944 | 8.096 | 83.9% |
| Depth 24, eight rounds, frame | 1.156 | 4.640 | 4.027 | 82.4% |
| Depth 24, eight rounds, strict | 1.740 | 7.176 | 5.783 | 74.4% |
| Depth 48, twenty-four rounds, strict | 3.799 | 19.206 | 16.628 | 83.3% |

These two runs differ in operating system, CPU environment and Rust
toolchain. Their separate effects on dispatch and traversal timing
remain unresolved. The Linux archive SHA-256 is
`b776d4ad4bd7abbed117ba9edde6024974c5576a27f51fbc467622a2c0cc1792`.
[Linux replay](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47971769794/job/147159345915)
· [Linux archive](../results/observer_native/cpu-dispatch-linux.json.gz)

## Reproduce

From the repository root with Python 3.11 or later and a Rust toolchain,
prepare the experimental crate in a scratch directory. On Windows,
use an MSVC developer shell and append `.exe` to the binary path.

```sh
python -m pip install -r requirements.txt
python -m observer_native.cpu_dispatch --prepare ../dispatch-replay
cargo build --locked --offline --release --manifest-path ../dispatch-replay/Cargo.toml
python -m observer_native.cpu_dispatch --binary ../dispatch-replay/target/release/observer-wave --verify results/observer_native/cpu-dispatch-windows.json.gz --measure-output ../dispatch-replay.json.gz
```

The verifier reconstructs the deterministic records exactly. A repeat
with `--measure-output` keeps fresh timing samples for all six arm
orders, while retaining the archived samples and prediction outcome.

The [one-walk experiment](OBSERVER_CPU_PATHS_RESULTS.md) tests a
separate change to path traversal with one thread in both arms.
