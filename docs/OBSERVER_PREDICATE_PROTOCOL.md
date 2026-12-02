# Coordinate tests for native prefix observations

The [compact-address observer](OBSERVER_COMPACT_RESULTS.md) saves request
selector cells and still copies a complete reply table for every issued
probe. At depth 10 those copies account for 237,394 of the approximately
285,000 initial cells. The prefix contract gives a structured reply
function. It accepts a hidden word `h` exactly when `h` starts with `p1`
for a requested prefix `p`.

This protocol replaces the copied table with one component per active
request slot. A request chooses one test at each coordinate from
equal to 0, equal to 1, and wildcard. Its first `|p|+1` tests specify
`p1`, and all later tests are wildcards. Each hidden coordinate supplies
its own fixed menu. The component conjoins the selected Boolean values
by primitive rewrites and returns the existing reply packet. The
observer builds the request from its prefix alone. The host encodes
the hidden bits once per slot and schedules the resulting net.

The [frozen cases](../observer_native/predicate_protocol.json) compare this
network with the compact-address archive at depths 3, 7, and 10. They
also test the three-round optimum at depth 11, and both the three-round
and four-round optima at depth 12. The words at these two depths give
all-zero, mixed, and all-one cases. Each case is paired with FIFO, LIFO,
and seeded reduction with seed 17. The matrix contains 126 cases,
including 90 reference pairs.

The first testable claim is exact agreement on query IDs, replies,
the identified word, `DONE`, and the whole terminal graph. A changed
query token and a prematurely released reply must be detected. A
second claim predicts linear hidden-component size in depth for each
slot. Report the observer's request cells separately. It still
prewires the admissible prefixes. The paired runs measure all initial
cells and native work, including erasure of unused alternatives.

The third claim is feasibility at depths 11 and 12 under 500,000 live
cells and 2,000,000 completed interactions. A 45-second host cutoff is
recorded separately. An incorrect result or a primitive resource
cutoff refutes the corresponding claim on this inventory. A host
cutoff leaves symbolic feasibility unresolved. Requests still
serialize inside a logical round. The comparison concerns the
structured prefix family and the two declared native implementations.
