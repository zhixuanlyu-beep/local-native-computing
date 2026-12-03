# Native co-enablement and an all-reply barrier

This experiment keeps the [prefix contract and serial block-transfer reference](OBSERVER_STREAM_RESULTS.md).
The new observer should issue a block without waiting for individual
replies and require all replies before enabling any request in the next
block. It uses a balanced request distributor and a balanced tree of
ready-token joins. A query issues when its request root and the hidden
component's reader contract as an active principal pair.

For each request record the number of completed primitive interactions
when that pair first becomes active, and the interaction at which it
contracts. Because other active pairs in an interaction net cannot
consume its cells, a pair with activation cut `a` and contraction at
step `t` is active on cuts `a, …, t−1`. A block has a simultaneous
readiness witness exactly when these intervals share a cut. The witness
scheduler contracts only already-active pairs. It holds the next
block's request pairs while reducing other pairs and then releases the
whole block once they are active together. A stall counts as a failure.
The ordinary FIFO, LIFO, and seeded schedules impose no such hold.

For each trial the full native terminal graph and all replies must agree
with the scalar contract. Every newly enabled request after the first
block must appear after the previous block's last reply and its bundle
transfer. Every block must exhibit simultaneous readiness under the
witness scheduler. Inspect the literal reducer on the depth-three
pilot. A mutation that electrically bypasses a launch barrier must be
rejected even if a scheduler can defer the prematurely enabled pair.
The serial reference is a negative control for simultaneous readiness
of every block with more than one request.

The [matrix](../observer_native/batch_protocol.json) fixes 42 combinations
of hidden word and block plan, each with four schedules, for 168 trials.
These include the 126 same-schedule comparisons with the archived
serial observer and 42 witness trials. The limits are 500,000 live
cells, 2,000,000 primitive interactions, and a separate 45 second host
cutoff. For block probe counts `n_i=2^b_i−1`, the cell prediction is an
increase of `2 Σ_{i>1}(n_i−1)` over the serial compiler. The joins reuse
the cell budget of the serial progression gates. The added cells form
the matched request distributor frames for rounds after the first.

The evidence concerns simultaneous readiness of native redexes and
strict cross-round gating. Metrics use primitive reductions and live
cells. The witness scheduler still executes one rewrite at a time.
