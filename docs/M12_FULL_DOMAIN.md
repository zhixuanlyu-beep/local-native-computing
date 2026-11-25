# M12 exact `star4` optimization over the full input domain

The minimum worst-case FIFO cost over all **16,384** Boolean vectors of
`star4` is **82 interactions**, attained by **96** of the 770 frozen
candidates. The complete tie set consists of `Q146-Q161`, `Q178-Q193`,
`Q242-Q257`, `Q274-Q289`, `Q338-Q353`, and `Q370-Q385`.
[Freeze manifest](M12_FREEZE.json) | [Proof archive](../results/m12_full_domain.json.gz)

Construction and independent replay first verify M11. Its 64 search vectors
are a subset of the full domain, so its **82-step lower bound** applies to
`star4` over all 16,384 inputs. The isolated acceptance environment used the
bound M11 artifacts without the M10 results archive.
[M11 freeze](M11_FREEZE.json) | [M11 proof](../results/m11_exact_proof.json.gz)

## Classes and evidence

The runtime compiles every candidate with the frozen compiler. It groups
candidates by topology, representation, the full ordered instruction and
argument sequence, and output index. These fields and the input vector fix
the initial graph and its construction order. The runtime replays the
lexicographically smallest canonical candidate description in each class.
The `star4` catalog has **242** classes, including **48** composed of M11 ties.

Each class replay is divided into contiguous batches of 256 inputs. A batch
record includes its covered input range, a digest of the normalized complete
replay records, the maximum FIFO cost, and the first input index attaining
that cost. The verifier rebuilds the classes, reruns each batch from the
freeze, and checks every terminal graph against the Boolean reference.

Search starts at 82 and records the first strict over-bound prefix or
incorrect terminal for a class. When a class attains 82 on the full domain,
the verified M11 exclusions cover the other 194 classes. If the optimum
rises, the first fully correct class establishes an incumbent and
branch-and-bound checks all classes at the resulting optimum. Any class
with a budget cutoff and insufficient exclusion evidence remains unresolved,
giving a `best-known` result. The archive expands ties in frozen raw-ID order.

## Commands

Run from `ic-research-docs` with Python 3.11 or later.

```sh
python -m ic_m12 --freeze
python -m ic_m12 --build-proof
python -m ic_m12 --verify-proof
python -m ic_m12 --pilot-cycle
python tests/m12_integrity.py
```

`--build-proof` resumes completed class scans from a checkpoint indexed by
freeze digest and execution backend. `--checkpoint-path` selects the
checkpoint directory. `--verify-proof` reconstructs the classes and
independently re-executes the evidence. Both commands default to Python and
four workers. `--engine native-c` uses the existing C backend, with the
shared library selectable through `IC_M9_NATIVE_LIBRARY`.

Routine CI checks class construction, small-domain search, and evidence
tampering. An exhaustive cross-check over the all-false and all-true vectors
replayed every member of all 242 classes and matched the grouped search's
82-step optimum and 96 raw ties. The full 16,384-input replay runs separately
for milestone acceptance.

## Measured results

The build used the C executor with eight workers. Independent verification
passed with the default Python executor and four workers. Both wall times
include M11 verification. Work counts in the table cover the M12 phase of
each run. The archive size is the compressed report size.

| Quantity | Result |
| --- | ---: |
| Exact worst FIFO steps | 82 |
| Tied raw candidates | 96 |
| IR classes | 242 |
| M11 winner classes | 48 |
| M11-excluded classes | 194 |
| Replayed classes | 48 |
| Complete class-input replays | 786,432 |
| Candidate compilations | 770 |
| Initial graph constructions | 786,432 |
| FIFO steps | 64,190,640 |
| M12 prefix steps | 0 |
| Compressed archive bytes | 143,236 |
| Build wall seconds | 631.139 |
| Verification wall seconds | 1,395.536 |

Each winning class attained 82 and reached the correct Boolean reference
terminal on every input. All 770 candidates are accounted for by the 48
winning classes and 194 strictly excluded classes. Summed worker times for
construction and execution were 2,952.299 and 1,458.089 seconds in the C build,
and 1,645.267 and 3,396.152 seconds in the Python verification. Resuming all
48 completed class scans reproduced the compressed archive byte for byte.

## `cycle4` pilot

The pilot selected 4,096 vectors by the frozen SHA-256 ordering after
excluding the M11 search and holdout vectors. It replayed all **131,072**
cases across the 32 rebuilt M11 winner classes. Every case reached the
correct terminal, and each class attained a maximum of 266 interactions.
[Pilot archive](../results/m12_cycle4_pilot.json.gz)

The four-worker C run measured 770 compilations, 131,072 graph constructions
and complete replays, 34,830,176 FIFO interactions, and zero prefix steps.
The archive is 23,875 bytes. The replay took 374.099 wall seconds under
concurrent load and 446.222 seconds including M11 verification and setup.
The measured throughput projects to about 6.65 hours for the 8,388,608 cases
required if all 32 classes are retained over the full domain.

Graph construction accounted for 1,030.519 summed worker seconds and replay
accounted for 429.090. The next feasibility check is whether construction
templates can preserve the initial graph and FIFO behavior case by case
before committing to the full-domain `cycle4` run.

## Scope

The exact optimum and complete tie set apply to `star4` under the frozen
candidate grammar, 16,384-vector input domain, FIFO policy, and resource
budget. The `cycle4` measurements cover its 4,096-input pilot sample.
