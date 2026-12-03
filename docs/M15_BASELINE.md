# M15 baseline shard pack

The accepted M15 trajectory is preserved as three raw-byte shards. Concatenating
`part-0001.bin`, `part-0002.bin`, and `part-0003.bin` in numeric order restores
the original 146,421,610-byte gzip trace exactly. The manifest records each
shard's offset, size, and SHA-256 together with the whole-file digest.

| Shard | Bytes | MiB | SHA-256 |
|---|---:|---:|---|
| `m15_native_dataflow.ictrace.part-0001.bin` | 50,331,648 | 48 | `e88a4737a70d84ac641399f133a695ccfa135238fc944d01f1fb3f2ebf350e58` |
| `m15_native_dataflow.ictrace.part-0002.bin` | 50,331,648 | 48 | `3d76da851329f855130669ad7358756e9421f3cf8d366db528938b3e1a6dd5f8` |
| `m15_native_dataflow.ictrace.part-0003.bin` | 45,758,314 | 43.639 | `e8427b3994f0f1c867a85dd9262f34d5ff5927785a7a5f5aca4c7a82df12722b` |

The original trace SHA-256 is
`4e2f4d4aa4c5ce04f3a5c24c5c41d1a56a4a5bc4e2ba25145adbc6addfc18b63`.
The manifest is [m15_native_dataflow.ictrace.baseline.json](../results/m15_native_dataflow.ictrace.baseline.json).
Its shard limit is 50,331,648 bytes, exactly 48 MiB. These are raw compressed
byte ranges and need not align with deflate or pair-record boundaries. The
final shard is shorter.

## Verify and restore

Run these commands from `ic-research-docs` in a clean checkout.

```sh
python ic_m15_baseline.py --verify
python ic_m15_baseline.py --restore results/m15_native_dataflow.ictrace.gz
python -m ic_m15_evidence --verify-report results/m15_native_dataflow.json.gz
python -m ic_m15_evidence --verify-report results/m15_native_dataflow.json.gz --replay-trace results/m15_native_dataflow.ictrace.gz
```

`--verify` checks every shard digest, extent, and the concatenated whole-file
digest. `--restore` writes the original bytes only to a new path and refuses to
overwrite an existing trace. `--replay` verifies the pack and uses an existing
byte-identical canonical trace if one is present. Otherwise it restores the
trace temporarily for the existing M15 verifier and removes it afterwards.
The full test suite uses the same verified restoration for its archived
report checks and its primitive replay. Those steps share a process lock
while the canonical trace path is in use.

The flat `results/m15_native_dataflow.ictrace.gz` is ignored so the pack remains
the reproducible source of the large artifact. Removing it after a successful
`--pack --replace` does not change the report or any M15 semantic evidence.

The accepted reports bind source files by their exact bytes. The repository's
`.gitattributes` rules check out the bound Python files without text conversion
so their SHA-256 values survive a clean checkout. The baseline test and the M16
report verification cover that source binding.

## Integrity checks

```sh
python -m unittest tests.m15_baseline_integrity -v
```

The focused tests exercise multi-shard restoration, exact original-byte
comparison, per-shard size and digest validation, path rejection, and rollback
of parts when manifest publication fails. The full M15 matrix and M16
comparison remain in their existing guides.
