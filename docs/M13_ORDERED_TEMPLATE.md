# M13 ordered-IR construction templates

M13 tests whether exact ordered-IR graph construction can be accelerated
without changing the graph or FIFO schedule. The candidate is compiled once.
The template retains the ordered cell kinds, boundary labels, base wires, and
the local wire replacements that change when each Boolean input bit changes.
Every case receives a fresh `GraphSpec` with the same construction order as
the literal path. [Acceptance archive](../results/m13_construction_template.json.gz)
| [Cost breakdown](../results/m13_cost_breakdown.json.gz)

## API

The M14 build entry point is:

```python
from ic_m13_runtime import template_replay

replay = template_replay("cycle4", budget, engine="python", use_templates=True)
prepared = replay.prepare(candidate)
case = replay.build(candidate, prepared, bits, index)
```

`TemplateReplay` preserves the M12 `prepare`, `build`, `full`, and `prefix`
interfaces and `Case` records. `build_ordered_template(candidate, prepared,
topology)` constructs and validates a template. `template_supported` returns
`None` when a compiled layout cannot be represented this way, allowing the
caller to use the literal builder.

## Reproduction

Run from `ic-research-docs` with the default Python environment.

```sh
python tests/m13_integrity.py
python -m ic_m13_accept --run --workers 4 --engine python
python -m ic_m13_accept --verify
python -m ic_m13_boundary --run
python -m ic_m13_boundary --verify
python -m ic_m13_cost --run
python -m ic_m13_cost --verify
```

M14 accepts the measured configuration only when this returns `True`:

```python
from ic_m13_accept import require_adoption
require_adoption("python", 4)
```

## Measured results

The matched four-worker Python run covered all **32** M11 `cycle4` tied
classes over the **4,096** M12 pilot vectors, for **131,072** cases. The
literal and template paths produced identical normalized replay records in
all 512 batches. Every complete case reached the correct terminal graph and
each class attained a maximum of **266** FIFO interactions.

| Quantity | Literal | Template |
| --- | ---: | ---: |
| End-to-end wall seconds | 653.602 | 542.936 |
| Relative wall time | 1.000 | 0.831 |
| Median construction seconds, 32-case sample | 0.1172 | 0.0262 |
| Median graph digest seconds, 32-case sample | 0.0187 | 0.0171 |
| Median execution seconds, 32-case sample | 0.5504 | 0.5200 |
| Median summary seconds, 32-case sample | 0.000991 | 0.001004 |

The sample times are separate phase measurements from the dedicated cost
artifact (`M13-cost-v2`). Construction excludes graph digest, digest is
timed by `core.graph_digest`, execution covers the complete FIFO replay,
and summary covers record normalization, serialization digest, and maximum
selection. The split builder is compared with `TemplateReplay.build`
before execution. The phase sample was collected while the M14 build was
using the machine, so its absolute times include that load. End-to-end
wall time is the adoption criterion. The four-worker template run was
16.93% shorter than literal construction.

## Representation and boundary coverage

All 121 S-representation classes have a fixed cell layout for these inputs
and use the template. Each of Q178's templates contains 239 cells, 307 base
wires, and 36 input-dependent wire replacements. All 121 P-representation
classes change ordered layout across input values, so they retain the literal
builder. This fallback preserves correctness and is reported as
`literal_layout_fallbacks` in replay metrics.

The acceptance archive checks graph syntax for four boundary vectors across
all **242** exact IR classes and both representations. The separate
[boundary FIFO archive](../results/m13_boundary_fifo.json.gz) replays those
**968** cases through both paths. Every case reached the correct complete
terminal, and the complete terminal records matched. This adds execution and
terminal evidence beyond graph-syntax equality.

## Scope

The timing result applies to the frozen 770-candidate catalog, the 32 tied
`cycle4` classes, the 4,096-vector M12 pilot, FIFO scheduling, the frozen
resource budget, Python 3.13.3 on this machine, and four worker processes.
The graph equivalence checks are bounded to the stated input vectors. The
template accelerates host construction. It does not alter primitive rules,
FIFO selection, or the independently verified literal construction path.
