# Registered CPU frontier execution experiment

The [ideal wave experiments](OBSERVER_LOGIC_SPAN_RESULTS.md) count
frontiers of active interactions. They leave wire concatenation and
synchronization uncharged. This experiment implements simultaneous
gamma/epsilon frontier contraction on a CPU. Gamma–gamma adds two
cross-splices. Gamma–epsilon replaces the gamma's auxiliaries with
fresh eraser principals. Epsilon–epsilon has no remaining interface.
Within a frontier the old matching and the local replacements define
paths and cycles. Multiple threads may resolve these paths from an
immutable snapshot. Commit happens after all threads finish.

The correctness test compares the exact ordered frontier pair list,
cycle count at each wave, and all surviving typed cells and wires with
the reference schedule. It uses deterministic numeric cell order for
fresh eraser names and ascending frontier order in the sequential
reference. Semantic equivalence is also checked against the frozen
predicate transcript, wave widths, work, and whole target graph.
Synthetic cases include long concatenation, an erased chain, and a
closed component. The fixed CPU report includes longest path and the
number of waves actually dispatched to the workers.

The [registered inventory](../observer_native/cpu_wave_protocol.json)
uses 13 graphs for correctness, including five larger workload
graphs at depths 24 and 48. Every workload is timed on the same host
with one, two, and four threads, counting the coordinating thread.
Use one untimed calibration run per configuration. Use six timed
passes in the specified order, one pass per permutation of thread
counts. Record every measurement, with host and compiler context.
The timer starts after input decoding and worker creation, and stops
after full normalization. It includes thread dispatch, path search,
cycle detection, frontier discovery, and commit. It excludes graph
construction, process startup, trace serialization, and comparison.
Only waves with at least 32 terminal paths per configured thread may
use the worker pool.

The speed prediction is that four threads improve on one by at
least 10% using the median of within-pass elapsed-time ratios for
each larger workload. Report every miss. Timing evidence is specific
to the recorded host and implementation. Independent platform replay
compares correctness and reproduces the measurement procedure. It
allows wall times and speed ratios to vary.
