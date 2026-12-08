# Rechecking the published CPU replications

The one-walk control and the matched layout experiment each have a
Windows timing record and a hosted Linux replication. The Linux jobs
rebuilt the reducers, recreated the deterministic evidence in the
published Windows reports, and repeated the registered timing order.
Here are the source revisions and artifact records for the hosted runs.

| Study | Linux source revision | Run and artifact |
| --- | --- | --- |
| One walk | `eab5a731cf75da7ca94d7db59e470603b2bb46de` | [Job](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47973708082/job/147165814214) · [Artifact 16132832835](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47973708082/artifacts/16132832835) |
| Layout | `926d392c755902f19f2f596442d7372ac21b9279` | [Job](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47976907433/job/147176420124) · [Artifact 16133336182](https://github.com/zhixuanlyu-beep/local-native-computing/actions/runs/47976907433/artifacts/16133336182) |

The repository preserves each Linux report byte for byte from its
artifact ZIP. The source inventory records the SHA-256 digests reported
by GitHub for both ZIP files, the digests of all four compressed
reports, and the original Windows publication commits. The report
hashes cover the recorded host and executable fingerprints as well
as the raw samples. The Windows archives came from their published
commits. The Linux artifacts contained the reports; access to the
original Linux executables would require separate artifacts.
[Source inventory](../results/observer_native/cpu-replication-sources.json)
· [One-walk results](OBSERVER_CPU_PATHS_RESULTS.md)
· [Layout results](OBSERVER_CPU_LAYOUT_RESULTS.md)

From a checkout of this publication, verify the report hashes, recompute
the timings from the raw passes, and compare the deterministic records
across hosts.

```sh
python -m observer_native.cpu_replication
```

If you also have the GitHub ZIP files, save them as
`cpu-paths-linux.zip` and `cpu-layout-linux.zip` in one directory.
The additional check verifies the original ZIP digests and that each
archive contains exactly the corresponding committed report.

```sh
python -m observer_native.cpu_replication --artifacts ../downloads
```

The individual study commands rebuild the native reducers and reconstruct
the deterministic records. Their `--measure-output` option runs the
timings again on the current host. The byte check identifies the
published observations and recorded environment. Fresh timing samples
support a new empirical comparison on the recorded replication host.
