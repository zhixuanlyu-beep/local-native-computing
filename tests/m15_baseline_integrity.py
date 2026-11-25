"""Check raw-byte M15 baseline sharding, restoration, and tamper rejection."""

import gzip
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ic_m15_baseline as baseline


class BaselinePack(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self.trace = self.directory / baseline.TRACE.name
        header = b'{"format":"IC-PAIR-U32LE-1"}\n'
        pairs = bytes(range(64)) * 4
        self.original = gzip.compress(header + pairs, mtime=0)
        self.trace.write_bytes(self.original)
        self.manifest = self.directory / baseline.MANIFEST.name

    def tearDown(self):
        self.temporary.cleanup()

    def pack(self, byte_limit=64):
        summary = {
            "format": "IC-PAIR-U32LE-1",
            "steps": 32,
            "sha256_of_pair_records": hashlib.sha256(bytes(range(64)) * 4).hexdigest(),
        }
        binding = {"path": self.trace.name, "metadata": {}, "summary": summary}
        with patch.object(baseline, "_report_trace_identity",
                          return_value=({"status": "passed"}, binding)), \
             patch("ic_m15_evidence._scan_trace", return_value=summary):
            return baseline.pack(trace_path=self.trace,
                                 manifest_path=self.manifest,
                                 shard_bytes=byte_limit)

    def test_shards_restore_exact_bytes_and_respect_limit(self):
        manifest = self.pack()
        self.assertGreater(len(manifest["shards"]), 1)
        self.assertTrue(all(row["size"] <= 64 for row in manifest["shards"]))
        source, parts = baseline.verify_pack(manifest_path=self.manifest)
        self.assertEqual(source["sha256"], hashlib.sha256(self.original).hexdigest())
        restored = self.directory / "restored.gz"
        with baseline.restored_trace(manifest_path=self.manifest,
                                     destination=restored) as target:
            self.assertEqual(target.read_bytes(), self.original)

    def test_tampered_shard_and_manifest_are_rejected(self):
        manifest = self.pack()
        first = self.directory / manifest["shards"][0]["path"]
        original = first.read_bytes()
        first.write_bytes(original[:-1])
        with self.assertRaisesRegex(ValueError, "digest"):
            baseline.verify_pack(manifest_path=self.manifest)
        first.write_bytes(original)
        changed = json.loads(self.manifest.read_text(encoding="utf-8"))
        changed["shards"][0]["path"] = "../outside.bin"
        self.manifest.write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "path"):
            baseline.verify_pack(manifest_path=self.manifest)

    def test_replay_reuses_an_existing_flat_trace_only_if_it_matches(self):
        self.pack()
        with patch.object(baseline, "RESULTS", self.directory):
            with baseline._restore_for_existing_verifier(manifest_path=self.manifest) as target:
                self.assertEqual(target, self.trace)
            self.assertEqual(self.trace.read_bytes(), self.original)
            self.trace.write_bytes(self.original[:-1])
            with self.assertRaisesRegex(ValueError, "existing M15 flat trace differs"):
                with baseline._restore_for_existing_verifier(manifest_path=self.manifest):
                    self.fail("altered trace was accepted")
            self.assertEqual(self.trace.read_bytes(), self.original[:-1])

    def test_failed_publication_leaves_no_manifest(self):
        with patch.object(baseline, "_write_atomic", side_effect=OSError("publication")), \
             self.assertRaises(OSError):
            self.pack()
        self.assertFalse(self.manifest.exists())
        self.assertEqual(list(self.directory.glob("*.part-*.bin")), [])
        self.assertEqual(self.trace.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
