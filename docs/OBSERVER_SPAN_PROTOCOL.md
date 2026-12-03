# Registered primitive span and balanced-transfer experiment

The [native batch observer](OBSERVER_BATCH_RESULTS.md) shows that
all requests of a block can be active together. Here the unit of
parallel time is one wave of already-active primitive pairs. A
wave may contract any cell-disjoint subset of active pairs. Pairs
that form during it may first run in the following wave. The work
measure still counts individual interactions. Span ends at the
whole terminal graph, including erasure after the last reply.

One policy takes every active pair in each wave. Demonstrate that
its wave count is minimal in this model, check replay against a
literal reducer in the pilot, and check the minimum by enumerating
partial waves on small nets. Record complete wave widths, terminal
and trace digests, individual costs, and the boundary anchor waves.
Reversing the order of pair dispatch inside a wave must preserve
the wave counts and widths on the same graph.

Three compiled layouts use the same deterministic prefix oracle.
The serial and batch layouts are the frozen reference compilers.
The balanced layout changes only the selected-prefix bundle trees
and their mirrored readers in the batch observer, reusing the same
cells, payloads, and boundary anchors. If a block of width `b` has
`Q` later requests, its bundle has `L = 1+2bQ` leaves. The first leaf
is a ready token. The prediction for the wave difference between
the bundle-root interaction and consumption of that token by the
next launch gate is `L−1` for the original left comb and
`floor(log2(L))` for recursive halving. The corresponding local
bound for any leaf in the balanced frame is `ceil(log2(L))`.

All three layouts must produce the same full terminal record and
match the scalar contract. The balanced layout should preserve the
batch initial cells, peak, and primitive work. The depth-24 span
prediction is that balanced transfer lowers whole-graph span for
both plans and all three registered words relative to the batch
observer. A missed span prediction is reported as such. The serial
to batch contrast tests how much readiness alone changes span.

The [matrix](../observer_native/span_protocol.json) fixes 42 hidden
word and block-plan combinations across five depths and three
layouts, for 126 trials. The unchanged budgets are 500,000 live
cells and 2,000,000 interactions, with a separate 45-second cutoff.
An ideal wave is an abstract dependency-time unit. It assigns no
wall-clock cost to scheduling or physical communication.
