# Registered single-traversal splice experiment

The existing CPU reducer starts a traversal from each of the two ends
of an open splice path. In a single thread its internal marks can also
tell whether the path has already been visited. Compare the original
two-ended walk with a walk that skips every marked start and emits the
edge from the first visit. Both modes run with one thread, the same
compiled graph, and the same wave and cycle rules.

Predict exactly half as many bridge traversals on open paths in the
single-traversal mode, in every wave of every registered graph. Cyclic
components are measured by exact cycle counts and remain outside the
open-path counter. Both modes must preserve the full ordered frontier
trace, cumulative closed-wire counts and complete terminal graph.
Reconstruct all 18 registered graphs from the frozen CPU wave archive.
The synthetic fixtures include fresh erasers, a cycle, and a long path.

Time the same five larger all-one workloads as the original CPU
experiment. Run one untimed calibration per arm and workload, followed
by six paired passes in the registered order. Record all normalization
and phase timings. Predict a resolution-time speed ratio of at least
`1.05` in at least four workloads on Windows, using the ratio of medians
for each workload. Run the same protocol on Linux. Whole-normalization
time and transfer across hosts are reported independently of the
prediction about the resolution phase.
