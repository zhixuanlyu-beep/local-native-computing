# Native block transfer for prefix observation

The [structured predicate observer](OBSERVER_PREDICATE_RESULTS.md) compiles
each prefix reply using coordinate tests. It prepares a separate observer
packet for every admissible prefix. This experiment tests a different
observer layout with the same hidden component and query interface.

The observer prepares the serial positions of each logical block. A slot
contains the fixed local suffix and accepts earlier prefix coordinates at
input ports. A completed block selects one local bit bundle. The bundle
supplies copies of those coordinates to later argument and query-record
ports. Only a block's own possible words are compiled into alternatives.
A bundle is selected, connected and erased by primitive interactions. A
ready cell from its reader releases the next block. The host builds the
observer independently of the hidden word and runs the reducer.

The first claim is that the whole terminal graph, ordered query and reply
record, and identified word agree with the prefix contract. The verifier
must also check that a selected bundle contains the recorded block's bits
and is consumed after that block's last reply and before the next block's
first request. Native tags must contain the actual supplied bits.

The second claim is that the observer can compile a fixed block-width
family without enumerating the full prefix set. For block widths `b_i`,
and `Q_i` requests in subsequent blocks, count both the `O(dq)` request
and record wiring and the `O(Σ_i 2^b_i b_i Q_i)` local bundle wiring.
The counts include unused alternatives and their cleanup. The resulting
growth should be quadratic in depth for bounded widths. Derive the cell
count from literal macro sizes and check it against the recorded graphs.

The [registered matrix](../observer_native/stream_protocol.json) contains
126 cases, including 90 paired against the archived coordinate-predicate
observer at depths 3, 7, and 12. Depths 16 and 24 each have three words,
two round budgets, and three schedules. Test all-zero, mixed, and all-one
words, using FIFO, LIFO, and seeded reduction with seed 17. The larger
cases must fit the existing limits of 500,000 live cells and 2,000,000
interactions. A host-time cutoff at 45 seconds remains a separate outcome.
Logical rounds still issue serial requests. All resource claims refer to
the compiled primitive graph and its named accounting conventions.
