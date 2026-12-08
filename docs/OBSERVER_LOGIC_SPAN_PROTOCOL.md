# Registered balanced-predicate span experiment

The [balanced-transfer experiment](OBSERVER_SPAN_RESULTS.md) retained a
quadratic worst-case span because its predicate unpacks coordinates
and folds its controls along a comb. This experiment replaces both
paths in the hidden component. It retains the batched observer,
ordered query tags, balanced transfer, and noiseless oracle.

The frame layout rebalances only the request pack and its mirrored
reader. The strict layout also computes conjunction in a recursively
halved tree. At an internal node, the output must wait for both child
packets. A Boolean result may select a branch early, but retirement of
an unused choice must stay local to the finite packet interface. This
condition is tested on the whole normal form, including erasure and
collection after the final reply. Predict `O(d log d)` whole-graph
span and `O(d²)` work for bounded block width, subject to a proof of
the retirements and surrounding observer dependencies.

Measure the unchanged query transcript, full terminal equivalence,
the first and last coordinate handshake waves for each probe, request
to reply latency, total waves, and literal work and space. Record
matched differences against the frozen balanced-transfer archive.
Use exhaustive Boolean truth tables at small nonuniform depths,
literal scheduling at depth three, and a control that detects a
short-circuited external reply before all coordinate handshakes.
The depth-24 prediction is that the strict layout improves total
span for all six cases against the frame-only ablation. Report any
regressions against the frozen baseline along with the extra work.

The [matrix](../observer_native/logic_span_protocol.json) fixes 84
matched trials through depth 24 and six strict-only trials at depths
36 and 48. Each deeper case uses width-two blocks. Its three words
are all zero, all one, and the specified periodic string repeated
and truncated to the required depth. All cases use the eager
unit-wave policy, a budget of 500,000 live cells and 2,000,000
interactions, and a separate 75-second host cutoff. The pilot uses
both depth-three plans and both layouts on hidden word `010`.
The metric measures abstract dependency time with unbounded wave
width under primitive interaction semantics.
