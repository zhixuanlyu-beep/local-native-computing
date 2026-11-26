# M21 internal observer

M21 tests how a native interaction-net observer can distinguish four
stateless component behaviors with the six primitive Interaction Combinator
rules fixed. Each probe addresses an independent copy of the same component.
The observer exposes a common `DONE` signal and retains an ordered
`(probe, reply)` record. The passive observer receives only `DONE` and
records no probes.

| Hidden rule | Q0 | Q1 | Q2 |
| --- | ---: | ---: | ---: |
| H00 | 0 | 0 | 0 |
| H01 | 0 | 1 | 0 |
| H10 | 1 | 0 | 0 |
| H11 | 1 | 0 | 1 |

The adaptive observer sends Q0 first. Its first reply releases Q1 for 0
or Q2 for 1. The two reply bits form its recognition label, so the ordered
bits `0,1` identify `H01`. The verifier groups rules from the frozen table
and compares those groups with the native records.

Each request carries an encapsulated three-way selector. The component's
native menu selects the reply, and the observer pairs its retained probe
tag with the reply bit. The selector in the first adaptive reply releases
the chosen continuation and erases its sibling. The completion gate
releases `DONE` after the final reply. Each strategy has the same observer
graph digest across all four rules and schedules.

## Reproduce

Run from the research repository root, `ic-research-docs`.

```sh
python -m ic_m21 --smoke
python -m ic_m21 --matrix
python -m ic_m21 --verify-report --rerun
python -m ic_m21 --verify-report results/m21_smoke.json.gz --rerun
```

The four FIFO smoke cases cover both adaptive branches and the Q1+Q2
collision between H00 and H10. The matrix starts after the four smoke
executions and fresh replays pass. It covers four rules, nine strategies,
and FIFO, LIFO, and seeded selection with seed 17. Each case has a budget of
10,000 primitive interactions and 512 live cells.

Each accepted case includes its initial and complete terminal graphs,
probe and reply events, and resource ledger. The compressed trace holds
the ordered primitive pairs. The verifier follows that stream with the
literal reducer and checks the resource arithmetic and complete terminal.
With `--rerun`, it constructs new graphs and schedules them again,
checking the ordered pairs against those of the original candidate.
The live-cell peak counts the initial graph and cells after each atomic
interaction. Cumulative allocation includes the initial graph and every
cell created by a primitive rule.

Incomplete cases retain their report entries and partial traces. The
matrix also archives three negative controls with their failure reasons.
It tests the adaptive observer with its two branches crossed, imposes a
one-interaction budget, and checks a rehashed trace that repeats an
already-consumed pair.
Use `--report PATH` with `--max-interactions` or `--max-live-cells` to
exercise a lower limit and keep its evidence beside the named report.

## Distinguishable groups

All four smoke executions and fresh replays passed. H01 selected Q1 and
retained `[(Q0, 0), (Q1, 1)]`. H11 selected Q2 and retained
`[(Q0, 1), (Q2, 1)]`. The fixed Q1+Q2 observer retained
`[(Q1, 0), (Q2, 0)]` for both H00 and H10.

All 108 matrix executions and all 108 fresh replays passed. The matrix
executions used 5,280 primitive interactions and allocated 11,580 cells
in total. The largest single execution used 94 interactions, and the
highest live-cell peak was 132. The three schedules produced the same
distinguishable groups.

| Strategy | Groups | Shared groups |
| --- | ---: | --- |
| Passive | 1 | H00/H01/H10/H11 |
| Q0 | 2 | H00/H01, H10/H11 |
| Q1 | 2 | H00/H10/H11 |
| Q2 | 2 | H00/H01/H10 |
| Q0+Q1 | 3 | H10/H11 |
| Q0+Q2 | 3 | H00/H01 |
| Q1+Q2 | 3 | H00/H10 |
| Q0+Q1+Q2 | 4 | None |
| Adaptive Q0 followed by Q1 or Q2 | 4 | None |

The frozen table accounts for every ordered fixed sequence of length at
most two. Reversing two probes permutes their replies because the
specimen has no state across requests. Repeating a probe repeats its reply.
Thus each fixed sequence of length two has a collision, including all
reversed and repeated sequences.

The findings apply to the four declared component rules, the `DONE` and
ordered-record observation interface, and the three verified schedules.
The complete graph, hidden rule label, primitive counts, and event step
numbers belong to the verifier. Learning the underlying primitive
rewrite rules remains future work.

## Evidence

- [Smoke report](../results/m21_smoke.json.gz),
  [ordered trace](../results/m21_smoke_trace.json.gz), and
  [failure ledger](../results/m21_smoke_failures.json)
- [Matrix report](../results/m21_observer_rules.json.gz),
  [ordered trace](../results/m21_observer_rules_trace.json.gz), and
  [failure ledger](../results/m21_observer_rules_failures.json)
