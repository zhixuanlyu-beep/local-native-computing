# Compact addressing in the primitive prefix observer

The [native observer experiment](OBSERVER_NATIVE_RESULTS.md) prewires one
request packet for every binary prefix. Its selector for a query has almost
as many cells as there are possible queries, even though it chooses only one.
At depth 10 there are 1,023 packets, each with 2,044 selector cells. The
selectors alone require 2,091,012 initial cells, exceeding the existing
500,000-cell budget.

The compact experiment changes address representation and matching table
wiring. A balanced table addresses each reply by a binary word of length
`d`, with one unused leaf. A selector needs only its chosen path and one
eraser per sibling. The retained transcript, hidden reply table, batch
sizes, completion rule, and reducer budgets stay as in the native experiment.
Selection, erasure, and continuation must run in one graph. The host builds
the graph, encodes the hidden component and schedules enabled pairs.

The [fixed case inventory](../observer_native/compact_protocol.json) includes
every depth-3 word and four depth-7 words paired against the archived native
implementation. Depths 8 and 10 each have zero, mixed, and one-heavy inputs
and two query-optimal block orders. All cases use FIFO, LIFO, and seeded
reduction with seed 17. The three-round depth-10 plans both use 29 probes.

The structural claim predicts exactly `2d` cells in each standalone
selector, including the erasers, with one output wire. Every declared
depth-10 case must return the right transcript and a complete terminal
under 2,000,000 primitive interactions and 500,000 live cells. Report the
45-second case cutoff separately. A semantic error or an interaction or
live-cell cutoff refutes that feasibility claim on the fixed inventory.
A wall-time cutoff leaves symbolic feasibility unresolved for that case.

For the archived paired cases, compare all five resource measures, with
special attention to initial cells, work, and peak space. Strict reduction
in initial cells is expected for both paired depths. Work and peak can
respond differently because the shape of occupied and erased paths changes.
Depths 8 and 10 have a structural lower bound for the legacy layout and
fresh measurements for the compact layout. Physical latency and a general
lower bound across all compilers are outside the measured claims.
