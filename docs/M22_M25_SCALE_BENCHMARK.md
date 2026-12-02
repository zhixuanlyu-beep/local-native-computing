# M22–M25 scale benchmark

Run the benchmark from the `ic-research-docs` directory with Python 3.11 or later and the repository dependencies installed.

```sh
python -m ic_scale --smoke
python -m ic_scale --matrix
python -m ic_scale --holdout
python -m ic_scale --verify-report results/ic_scale/matrix/report.json.gz --rerun
python -m ic_scale --verify-report results/ic_scale/holdout/report.json.gz --rerun
python -m ic_scale --compare-holdout results/ic_scale/matrix/report.json.gz \
  --holdout-report results/ic_scale/holdout/report.json.gz \
  --output results/ic_scale/delivery.json
```

Each suite runs a measurement phase followed by reconstruction in fresh worker processes. Defaults are four workers, eight hours per phase, two million interactions per case, and 500,000 simultaneously live cells. `--output` selects a different report path. `--seconds`, `--max-interactions`, and `--max-live-cells` can lower the limits. Repeating a command at the same path with the same manifest reuses passed executions and matching replays. A cutoff or a missing case makes the suite incomplete. The delivery summary requires all 1,503 matrix cases and 231 holdout cases to match their fresh replays.

## Case design

| Family | Main matrix | Holdout | Main and holdout cases |
| --- | --- | --- | ---: |
| Observation | Depths 2 through 5, all bit strings | Eight frozen depth-6 strings | 720 / 96 |
| Reuse | `copy_A`, `Gamma_erase`, and balanced trees with 8, 32, 128, or 512 leaves. Counts 1, 2, 4, 8, 16, and 32 | 64 tasks per workload | 648 / 108 |
| Dataflow | Initial values 0, 2, and 9. Chain lengths 1, 2, 3, 4, and 8 | The same values at length 16 | 135 / 27 |

All cases use FIFO, LIFO, or the repository's seeded schedule with seed 17. The smoke suite covers the four M21 FIFO fixtures, the three M5 strategies at four Gamma erasures with one retained reserve, and three dataflow behaviors under M16 host reconstruction, M18 direct first stage, and M20 compiled first stage.

Observation queries are indexed by their binary prefix in breadth-first order. The fixed-depth strategy takes the first `d` prefixes. For each prefix `p`, the zero-padded hidden strings `p0` and `p1` can only be distinguished by `Q_p`. Full fixed identification therefore needs `2^d−1` queries. An adaptive observer follows its observed bit at each step and uses `d` queries. The dataset carries the actual probe record and the candidate set it identifies. Full identification can be compared across strategies with different probe transcripts.

The [round-complexity analysis](OBSERVER_ROUND_COMPLEXITY.md) gives the
exact worst-case query count for two batches and bounds at other round
budgets for this same observation contract.

## Accounting and replay

| Field | Meaning |
| --- | --- |
| `I` | Cells in the initial native graph, including prewired alternatives and cleanup consumers |
| `W` | Completed primitive interactions |
| `A` | Initial cells plus all cells allocated by completed interactions |
| `P` | Maximum live cells in the initial graph or after any complete primitive interaction |
| `F` | Cells in the final graph, including every surviving component |

The ledger checks `A = F + 2W` and the rule census for each graph. Host reconstruction retires each graph before constructing the next. Its reported `I`, `W`, `A`, and `F` sum over the stages, and `P` is the maximum stage peak. Host compilation, construction, encoding, readout, and reduction timings use separate elapsed-time fields and are excluded from replay equality.

Dataflow records the initial cells prewired for stages that execute and stages that are cleaned up. For native paths, a rule's new cells inherit the union of the two consumed cells' categories. The work breakdown counts interactions exclusive to executed-stage lineage, exclusive to cleanup-stage lineage, and interactions involving shared infrastructure or mixed lineage. The three counts sum to whole-graph `W`. The native constructors include encoding of their initial input in construction time.

The report records the frozen source and input digests and indexes its compressed case archives. Each archive carries the initial graph digest, full final port graph including disconnected components and cycles, initial category ledger, ordered events, and rule counts. Each reduction saves contiguous 4,096-interaction SHA-256 batches over ordered little-endian cell ID pairs. Reductions of at most 8,192 interactions also store the full pair stream inside the compressed archive. `--verify-report PATH` checks the saved archive bindings and ledgers. `--rerun` additionally builds fresh graphs and compares the output, terminal graphs, ordered events, resources, and every interaction batch against the saved evidence.

## Strategy selection

```sh
python -m ic_scale --select results/ic_scale/matrix/report.json.gz \
  --where family=reuse --where workload=Gamma_erase --where tasks=4 \
  --where disposition=retain1 --where schedule=fifo \
  --max-interactions 40000 --max-live-cells 6000
```

The report's `.analysis.json.gz` companion contains the measured Pareto table, paired resource differences, scale curves, and adjacent-scale ranking changes. Each comparison groups independently replayed rows with equivalent outputs at the same workload, scale, disposition or input, and schedule. Ties remain in the Pareto set. Curves give the observed range and mean with the number of measured inputs. The holdout comparison records whether the sign of each main-matrix crossover's later endpoint persists at the measured holdout scale. A missing holdout pair leaves the direction unmeasured.

## Smoke result

All 16 smoke executions matched their independent replays. The four-task FIFO `Gamma_erase` comparison retained one reserve. Literal reconstruction used 19,902 interactions and peaked at 15,073 live cells. Fanout and the retained chain each used 36,102 interactions, with peaks of 5,477 and 5,029 cells respectively. At a budget of 40,000 interactions and 6,000 live cells, both native strategies are feasible and the retained chain is on the Pareto front. [Smoke report](../results/ic_scale/smoke/report.json.gz)

## Observation results

At depths 2–5, adaptive and full fixed probing both identified every hidden string. Adaptive saved interactions and peak live cells in all 180 input and schedule pairs. The depth-6 holdout covers the eight frozen hidden strings under all three schedules and shows the same direction in every pair.

| Depth | Replayed pairs | Adaptive probes | Full fixed probes | Interactions saved | Peak live cells saved |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 12 | 2 | 3 | 21–23 | 40 |
| 3 | 24 | 3 | 7 | 198–210 | 282 |
| 4 | 48 | 4 | 15 | 1,216–1,260 | 1,472 |
| 5 | 96 | 5 | 31 | 6,131–6,261 | 6,798 |
| 6, holdout | 24 | 6 | 63 | 27,883–28,225 | 29,484 |

## Reuse and dataflow results

For LIFO `Gamma_erase` with one reserve retained, both native reuse strategies peaked at 82 cells above literal reconstruction at two tasks and 154 cells below it at four tasks. The crossover interval is `[2, 4]`. At 64 tasks, both native strategies peaked 7,234 cells below literal reconstruction. Across the full matrix there were 27 peak-ranking crossovers for reuse and eight for dataflow. The later endpoint's direction persisted in 27 holdout comparisons, reversed in seven, and tied in one. [Crossover and holdout comparison](../results/ic_scale/delivery.json)

Compiled-first dataflow used fewer interactions than direct-first in all 45 main comparisons and all nine holdout comparisons across inputs `0`, `2`, and `9` and the three schedules. Its peak was lower in 21 main comparisons, higher in 13, and tied in 11. In the holdout the respective counts were four, three, and two. Host reconstruction used fewer interactions and fewer live cells than either native path in all measured groups for the common `SQ/BR` result contract. The native paths also verified the complete terminal, including retained continuation code.

## Replayed datasets

| Suite | Independent matches | Maximum interactions | Maximum live cells |
| --- | ---: | ---: | ---: |
| Main matrix | 1,503 / 1,503 | 1,541,957 | 141,841 |
| Holdout | 231 / 231 | 1,630,749 | 191,708 |

Both failure ledgers are empty. Keep the case archives beside their parent reports to reproduce or inspect the ordered traces. [Main report](../results/ic_scale/matrix/report.json.gz) · [Main Pareto table, paired differences, and scale curves](../results/ic_scale/matrix/report.json.gz.analysis.json.gz) · [Holdout report](../results/ic_scale/holdout/report.json.gz) · [Holdout analysis](../results/ic_scale/holdout/report.json.gz.analysis.json.gz)
