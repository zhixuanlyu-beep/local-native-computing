# M11 independently verifiable FIFO optima

M11 certifies the minimum worst-case FIFO interaction count over the 770 raw
candidate descriptions and 64 frozen search inputs for each four-variable
topology. It covers every candidate in the order defined by M10.

| Topology | Exact worst FIFO steps | Tied candidates | Holdout candidate | Correct holdouts | Worst holdout FIFO steps |
| --- | ---: | ---: | --- | ---: | ---: |
| `star4` | 82 | 96 | `Q146` | 256 / 256 | 82 |
| `cycle4` | 266 | 64 | `Q178` | 256 / 256 | 266 |

- `star4` ties are `Q146–Q161`, `Q178–Q193`, `Q242–Q257`, `Q274–Q289`,
  `Q338–Q353`, and `Q370–Q385`.
- `cycle4` ties are `Q154–Q161`, `Q178–Q193`, `Q250–Q257`, `Q282–Q289`,
  `Q338–Q353`, and `Q378–Q385`.

## What the proof checks

The [freeze manifest](M11_FREEZE.json) binds the M10 candidate descriptions,
topology and slot definitions, input vectors, FIFO budget, source hashes,
and baseline archive digests. The [proof archive](../results/m11_exact_proof.json.gz)
binds that manifest and carries one row per candidate per topology. The
builder uses the [M10 archive](../results/m10_topology.json.gz) to retain the
complete tie and holdout records and to select the first qualifying static
witness for each excluded candidate. When no input qualifies for a static
witness, it takes the first archived FIFO cost above the final upper bound
and runs that graph in Python through step `U + 1`.

The verifier rebuilds the candidates and inputs from the frozen definitions.
It first replays every attributed tie on all 64 cases and compares the
complete execution records. Each replay must reach a whole terminal graph
matching the Boolean reference value obtained by direct assignment
enumeration. Every tied candidate must attain a maximum of exactly `U`.

The verifier then reconstructs each remaining candidate's witness graph
and checks its digest. A static witness proves a lower bound of
`ceil(max(N0 - N*, 0) / 2)`, where `N0` is the initial live-cell count and
`N*` is the reference terminal count. Each primitive rewrite removes exactly
two cells and may add cells, so any correct completion requires at least
that many rewrites. A static exclusion requires a bound strictly above `U`.
A FIFO witness must reach step `U + 1` within the frozen cell and step limits.
Reaching the requested cap with pending work establishes the prefix length.
Each excluded candidate therefore has a frozen case that cannot complete
correctly in `U` interactions. The tie replays and exclusions establish the
exact optimum and full tie set on each search domain.

After the search proof, the verifier chooses the lexicographically smallest
canonical description in each verified tie set. It replays the 256 frozen
holdout inputs for each representative and checks the individual records
and worst cost. These input vectors are disjoint from the corresponding
search domain. The exact optimality claim is scoped to the 64 search inputs
per topology.

## Verification and measurements

All 19 M11 integrity tests passed. They exercise candidate omission, substitution and duplication,
changed graph digests and step counts, a static bound equal to `U`, budget
cutoffs presented as success, and holdout vectors substituted into the search
evidence. All 11 M10 integrity tests also passed with the C reducer enabled.
The exhaustive M10 archive replay and final acceptance check passed.

Default Python verification passed in an isolated directory populated with
the 34 bound source files, the M11 freeze, and the M11 proof. The directory
contained no M10 result archive. The run checked 10,240 complete search
replays, 1,380 exclusions, and 512 complete holdout replays in 100.961 wall
seconds. Both exact costs and all tied candidate IDs matched the M10 archive.

The matched comparison runs the original M10 full archive verifier and the M11
verifier on the same Windows machine under CPython 3.13.3. Each run uses two
topology worker processes. Both use the same DLL built from `ic_m9_native.c`
with MSVC 14.44 for complete replays and Python for prefixes. Compilation counts
refer to candidate transform compilations. Graph counts refer to initial
candidate graphs. Wall time includes loading and validating the input evidence
and running both topology workers. The table gives one observation per
verifier. A diagnostic process briefly overlapped the start of the M10 run.

| Work measured | M10 full archive | M11 proof | Change |
| --- | ---: | ---: | ---: |
| Candidate compilations | 3,270 | 1,540 | 52.91% fewer |
| Initial graph constructions | 100,800 | 12,132 | 87.96% fewer |
| Complete replays, including holdouts | 99,072 | 10,752 | 89.15% fewer |
| Python prefix replays | 582 | 681 | 17.01% more |
| Python prefix interactions | 148,298 | 168,579 | 13.68% more |
| Total FIFO interactions | 43,111,986 | 1,846,363 | 95.72% fewer |
| Compressed archive bytes | 6,317,893 | 567,637 | 91.02% smaller |
| Verification wall seconds | 454.348 | 43.776 | 90.37% lower |

| M11 topology | Complete search replays | Static witnesses | FIFO witnesses | Prefix interactions | Complete holdout replays |
| --- | ---: | ---: | ---: | ---: | ---: |
| `star4` | 6,144 | 602 | 72 | 5,976 | 256 |
| `cycle4` | 4,096 | 97 | 609 | 162,603 | 256 |
| Total | 10,240 | 699 | 681 | 168,579 | 512 |

Building the M11 proof took 23.913 wall seconds. It compiled 1,380 candidates,
constructed 1,380 witness graphs, and executed 168,579 Python prefix
interactions. Complete search and holdout records came from the bound M10
archive during construction and were replayed during verification.

## Reproduce

Run from `ic-research-docs`. Freezing and building need the M10 archive.
Independent verification needs the M11 freeze, proof archive, and source
tree. The default verifier runs all complete replays and prefixes in Python.

```sh
python -m ic_m11 --freeze
python -m ic_m11 --build-proof
python -m ic_m11 --verify-proof
python tests/m11_integrity.py
```

For the matched M10 and M11 comparison, build `ic_m9_native.c` and set
`IC_M9_NATIVE_LIBRARY` to the shared library's absolute path. Both verifiers
use Python for FIFO prefixes. The M10 command below instruments the same
full archive replay as `python -m ic_m10 --verify-report --workers 2`.

```sh
python -c "import ic_m10, ic_m11_runtime, json; print(json.dumps(ic_m11_runtime.benchmark_m10_report(ic_m10.REPORT), indent=2))"
python -m ic_m11 --verify-proof --engine native-c --workers 2
```
