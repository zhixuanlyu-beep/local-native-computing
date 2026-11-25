# M16 native result transfer and independent host reconstruction

M16 compares two complete paths over the frozen M15 matrix of 54 cases. The native path installs only the first numeral and carries the actual `SQ` result into the next prewired stage. A `BR` result selects cleanup and leaves later stages unactivated. The host baseline executes the ordinary feedback program separately for every enabled stage, decodes its terminal graph, and constructs the next stage from that decoded number.

## Commands and evidence

Run the independent host baseline:

    python -m ic_m16 --host-only --workers 4

Run the native matrix and construct the comparison:

    python -m ic_m16 --workers 4

Verify the saved report and compact interaction archive without rerunning:

    python -m ic_m16 --verify-report results/m16_end_to_end.json.gz

Independently rerun both paths and compare normalized evidence:

    python -m ic_m16 --verify-report results/m16_end_to_end.json.gz --rerun --workers 4

The end-to-end report is 14,284,067 bytes with SHA-256
`c06b43e2bde4ee6190696ed0e5ed6b4da60180ee8d95530c2fb495b9779e549c`.
The trace archive is 447,055 bytes with SHA-256
`bf3e0963fb9a56eac7c3b59be25d609f85bc8829cc04d9f8810f181628afa872`.
Atomic per-case checkpoints under `results/m16_host_checkpoint` and
`results/m16_native_checkpoint` bind the matrix, source files, budget,
case identity, and result digest. A source revision change triggers replay.
[End-to-end report](../results/m16_end_to_end.json.gz) ·
[Host-only report](../results/m16_host.json.gz) ·
[Replay trace archive](../results/m16_replay_trace.json.gz)

The trace archive records deterministic per-batch SHA-256 digests for host primitive interactions and the compact ordered interaction batches, native events, and handoffs for each native case. It retains no full pair stream. The archive binds the normalized report body with its own reciprocal `trace_archive_sha256` field omitted, and the report binds the archive core. Changing a protected report field or the archive core invalidates the corresponding link. Replay reconstructs the streams through the commands above and compares normalized graph, result, resource, event, and trace evidence while excluding wall-clock measurements.

## Validation

The host path uses the case's FIFO, LIFO, or seeded schedule. It feeds decoded zero unchanged, checks the complete expected result prefix rather than truncating to what ran, and records each stage's initial and terminal graph digests. A terminal is accepted only when `port_graph_isomorphic` matches an independently compiled graph for the decoded `SQ` or `BR` result.

The native path checks the complete final graph against an independently constructed terminal reference, checks the initial graph digest, and verifies ordered activation, completion, cleanup, and handoff events. It retains exact graph syntax in the case checkpoints. Resource totals come from `ScheduledNet`'s audit: initial cells, peak live cells, runtime allocations, and cumulative symbolic allocations.

The focused tests are in [m16_integrity.py](../tests/m16_integrity.py). Run them with:

    python -m unittest tests.m16_integrity -v

## Measured results

All 54 cases passed on both paths and all observable comparisons agreed.
The following counts aggregate the frozen matrix.

| Measure | Host per-stage baseline | Native result dataflow |
|---|---:|---:|
| Cases | 54 | 54 |
| Primitive interactions | 27,681,252 | 34,635,123 |
| Sum of case initial cells | 1,034,172 | 541,008 |
| Sum of case peak live cells | 2,723,004 | 3,491,298 |
| Cumulative symbolic allocations | 56,640,090 | 70,722,438 |
| Native handoffs | not applicable | 30 |
| Native events | not applicable | 345 |
| Sum of measured case wall time | 2,738.87 s | 3,381.31 s |

Each 18-case schedule group used 11,545,041 native interactions and
23,574,146 symbolic allocations. The sums of per-case native live-cell
peaks were 992,372 for FIFO, 1,470,616 for LIFO, and 1,028,310 for seeded.
The time figures sum individual end-to-end case wall times across the
four-worker runs.

The native path uses more primitive interactions and cumulative symbolic
allocations on this matrix. It starts with fewer initial cells in aggregate
and transfers the numeral within the IC graph. The cost and equivalence
claims apply to the frozen 54-case matrix.

Both paths were independently executed again from empty checkpoints with
four workers on the delivered sources. The host stage digests agreed with
the prior M16 replay. Every native terminal, event, resource and interaction
batch matched the independently replayed M15 evidence. The assembled
report and trace passed `--verify-report`. The bound host source digest is
`34ec4a57ea5a53e8f20f19899e9bf4e3a1830dcd5529a70e28f7e3d6d527668c`.
The bound native source digest is
`47ac8f1c132d1d8285a4e510eaa637e5f2bfda41bc55042c0648ddb1401793f2`.
