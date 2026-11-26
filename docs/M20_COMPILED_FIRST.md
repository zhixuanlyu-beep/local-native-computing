# M20 compiled-first native dataflow

M19 measured the cost of supplying the program to each source extension
through interaction-net duplication. M20 uses the existing compiler to
install the first program with a code copy for each extension. Its `OUT`
feeds the M18 native reader. The continuation carries one `!Gamma` directly
into the outgoing frame. Later stages use it through the M18 protocol, and
the terminal retains it at `LIBRARY`.

The execution accounts for all initial cells, including every compiled code
copy, in both cumulative symbolic allocation and the live-cell peak. Each
case checks the complete terminal against an independently constructed graph,
including `LIBRARY`, `NEXT_ENABLE`, `DONE`, and the cleanup of skipped stages.
Native events record completion and advancement, the actual `SQ` values
passed to later stages, and their activation order.

## Reproduce

Run from the research repository root.

```sh
python -m ic_m19 --verify-report
python -m ic_m20 --smoke
python -m ic_m20 --matrix
python -m ic_m20 --verify-report
python -m ic_m20 --verify-report results/m20_compiled_first.json.gz --rerun
```

M19 is sealed in local commit `1fa9628`. M20 compares each case to the
`direct-first` row in the verified [M18 report](M17_M18_NATIVE_COST.md).

The smoke run measures and independently replays five cases. It runs
`(0,1)`, `(0,3)`, `(2,3)`, and `(9,3)` under FIFO and `(9,3)` under
LIFO. The matrix starts after all five replays pass. Its 54 executions and
54 independent replays cover six inputs, three chain lengths, and FIFO,
LIFO, and seeded scheduling.

The runner defaults to four workers. Each case is limited to 2,000,000
interactions and 250,000 live cells, with an eight-hour cap for each phase.
Checkpoints bind source and input bytes, the frozen cases, budgets, and
baseline evidence. Use `--fresh` to ignore successful checkpoints and
`--seconds` to lower the phase limit. The verifier checks the report,
compact trace, and failure ledger. With `--rerun`, it reconstructs each
recorded execution in separate worker phases and checks the ordered pair
batches and complete resource ledger.

## Acceptance

A complete matrix qualifies with fewer than 34,632,117 interactions, at most
70,716,426 cumulative symbolic allocations, and a worst-case live-cell peak
of at most 123,580. A failed case, budget cutoff, or failed replay produces
`incomplete`. A complete matrix that misses a cost threshold is `rejected`.

All five smoke executions and independent replays passed. The three-stage
zero-input case transferred two zero values. The three-stage input-2 case
produced `BR` at the first stage and cleaned up the other two stages. The
three-stage input-9 LIFO case peaked at 122,714 live cells.

All 54 matrix executions and all 54 independent replays passed. The
failure ledger is empty. All three cost gates passed, so the campaign
recommends `compiled-first`.

| Metric | M18 direct-first | M20 compiled-first | M20 minus M18 |
| --- | ---: | ---: | ---: |
| Primitive interactions | 34,632,117 | 31,749,462 | −2,882,655 |
| Cumulative symbolic allocations | 70,716,426 | 64,951,116 | −5,765,310 |
| Worst live-cell peak | 123,580 | 122,714 | −866 |

Each group below contains 18 cases. Peak deltas compare the highest peak
within the same group.

| Group | Interactions | Symbolic allocations | Live-cell peak | Peak delta |
| --- | ---: | ---: | ---: | ---: |
| Length 1 | 7,451,460 | 15,245,040 | 115,536 | −866 |
| Length 2 | 11,659,614 | 23,847,324 | 119,125 | −866 |
| Length 3 | 12,638,388 | 25,858,752 | 122,714 | −866 |
| FIFO | 10,583,154 | 21,650,372 | 88,052 | 0 |
| LIFO | 10,583,154 | 21,650,372 | 122,714 | −866 |
| Seeded | 10,583,154 | 21,650,372 | 90,790 | +1,056 |

- [Smoke report](../results/m20_smoke.json.gz),
  [compact trace](../results/m20_smoke_trace.json.gz), and
  [failure ledger](../results/m20_smoke_failures.json)
- [Matrix report](../results/m20_compiled_first.json.gz),
  [compact trace](../results/m20_replay_trace.json.gz), and
  [failure ledger](../results/m20_failures.json)
