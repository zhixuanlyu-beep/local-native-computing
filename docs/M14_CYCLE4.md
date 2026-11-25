# M14 full-domain cycle4 FIFO proof

M14 recompiles all 770 frozen candidates and partitions them by exact ordered
IR. It checks the 32 classes that tie in M11 on the 262,144 Boolean vectors of
`cycle4`, ordered lexicographically with false first. The independently
replayed M11 certificate establishes a 266-interaction lower bound on this
larger domain. [M14 freeze](M14_FREEZE.json) · [M11 proof](M11_EXACT_PROOF.md)

If a class reaches the correct terminal on every vector and attains a
maximum of 266, the strictly excluded M11 classes remain excluded. If the
optimum rises, the first fully correct class supplies an upper bound and the
search revisits every class. The archive uses evidence at the final upper
bound. An over-bound prefix must strictly exceed that bound. A class with
insufficient evidence at a resource cutoff remains unresolved.

## Reproduction

Run from the source tree with Python 3.11 or later.

```sh
python -m ic_m14 --freeze
python -m ic_m14 --measure
python -m ic_m14 --build-proof
python -m ic_m14 --verify-proof
python tests/m14_integrity.py
```

The commands use four workers by default. The optional build engine
`--engine native-c` uses the existing C backend. Set
`IC_M9_NATIVE_LIBRARY` to the platform library built from
`ic_m9_native.c`. The `--constructor template` build option requires M13
acceptance evidence with identical replay and lower end-to-end wall time
for the selected engine and worker count.
Independent acceptance uses default Python and literally
reconstructs each initial graph in a source tree containing the M11
freeze and proof, with the M10 result archive absent.

Each class records contiguous batches of 256 inputs. For every batch the
proof binds the replay records by digest and records their maximum and its
first input index. A decisive failure records its input and replay evidence.
The verifier regenerates the class membership and each replay record before
comparing the batch evidence. Ties expand to raw IDs in frozen order.

Build and verifier checkpoints use separate SQLite trees. The verifier also
keys its checkpoint to the proof digest. If a run pauses or is interrupted,
repeat the same command with the same `--checkpoint-path` to reuse committed
batches. Use a new verifier checkpoint directory for acceptance from an
empty state. Each run reports newly executed and resumed input counts,
completed scans and witnesses.

## Evidence scope

The minimum worst-case FIFO cost is **266 interactions**, with
**64 tied raw candidates** among the 770 frozen candidates. Independent
default-Python verification began at an empty checkpoint in a source tree
without the M10 results archive. Each winning ordered-IR class reached the
correct terminal on all 262,144 inputs and attained a maximum of 266.
[Compressed proof and full tie set](../results/m14_cycle4_proof.json.gz) ·
[Measured replay report](../results/m14_cycle4_measurement.json)

The independent verifier accounted for all 770 raw
IDs and replayed 8,388,608 correct complete
cases in 32 classes, using
2,229,023,968 FIFO interactions. Build and independent
replay took 37,580.228 and 35,418.659
wall seconds across their resumable four-worker segments. The verified claim
applies to the frozen catalog, Boolean domain, FIFO schedule, and resource budget.

The full tied ID set in frozen order is Q154, Q155, Q156, Q157, Q158, Q159, Q160, Q161, Q178, Q179, Q180, Q181, Q182, Q183, Q184, Q185, Q186, Q187, Q188, Q189, Q190, Q191, Q192, Q193, Q250, Q251, Q252, Q253, Q254, Q255, Q256, Q257, Q282, Q283, Q284, Q285, Q286, Q287, Q288, Q289, Q338, Q339, Q340, Q341, Q342, Q343, Q344, Q345, Q346, Q347, Q348, Q349, Q350, Q351, Q352, Q353, Q378, Q379, Q380, Q381, Q382, Q383, Q384, Q385.

[Four-worker calibration and template admission](../results/m14_cycle4_calibration.json)
