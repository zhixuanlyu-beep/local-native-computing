# Registered empty-dispatch CPU control

The [CPU wave experiment](OBSERVER_CPU_WAVE_RESULTS.md) measured slower
four-thread normalization on five observer graphs on Windows and Linux.
Its resolution timer covers path traversal, worker dispatch and waiting.
The new experiment asks whether dispatch can reproduce a material part
of that resolution penalty even when workers traverse no paths.

Use the same five all-one workloads from the frozen Windows archive.
Build three arms from the frozen Rust reducer. Serial uses one thread.
Parallel uses the existing four-thread execution. Empty dispatch uses
four threads and the same wave eligibility, channels, dispatch count,
and join. The three background jobs receive empty ranges. The coordinator
resolves all paths itself. All arms must match the frozen complete
frontier traces, terminal matching, work and wave count. The empty and
parallel arms must dispatch on the same number of waves.

For each workload run one untimed calibration per arm, then six timed
passes covering the six orders in the protocol. Measure the same three
phases as in the CPU archive. For each arm `x`, let `R_x` be its median
resolution time across the six passes. Define the recovered fraction
as `(R_empty − R_serial)/(R_parallel − R_serial)` when the denominator
is positive. Predict that the fraction is defined and at least `0.5`
in at least four of the five workloads on the primary Windows run.
Report all workloads, including undefined fractions and misses.

Run the same experiment on Linux as an independent transfer test.
Preserve each platform's measurements and verify the deterministic
evidence across both. The empty-dispatch arm changes where computation
happens and how it overlaps with waiting, so the fraction is a controlled
contrast between these arms. It is not an additive estimate of how much
time the original algorithm spent in synchronization.
