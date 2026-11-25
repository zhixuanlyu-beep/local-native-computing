"""Focused M17 runner checks against the archived M15 evidence."""

from copy import deepcopy
import unittest

from ic_coherent_feedback import read_json, spec_digest
from ic_m15 import cases, schedule_for
from ic_m15_evidence import REPORT
import ic_m17


class ProfileRunner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        report = read_json(REPORT)
        cls.canonical = {row["case"]["name"]: row for row in report["cases"]}

    def first_case(self):
        case = cases()[0]
        return case, self.canonical[case["name"]]

    def test_single_stage_profile_matches_canonical_evidence(self):
        case, canonical = self.first_case()
        trace = ic_m17.CanonicalTrace(
            1e30, canonical["record"]["trace"], canonical["record"]["trace_summary"])
        record, profile = ic_m17.profile_case(
            case["numbers"][0], case["length"], schedule_for(case),
            compiler=ic_m17.CoherentICCompiler(),
            library=ic_m17.load_control_library(ic_m17.LIBRARY),
            budget=ic_m17.BUDGET, trace=trace)
        record["profile"] = profile
        self.assertTrue(ic_m17._validate_native_run(
            case, record, canonical, ic_m17.CoherentICCompiler(), trace))
        compact = ic_m17._compact_case(
            case, record, canonical, profile, trace.complete_digest.hexdigest(),
            ic_m17._case_classes(case, canonical["record"]))
        self.assertTrue(ic_m17._validate_compact(
            case, compact, canonical, ic_m17.CoherentICCompiler()))
        self.assertEqual(compact["pair_stream_sha256"],
                         canonical["record"]["trace_summary"]["sha256_of_pair_records"])

    def test_compact_checkpoint_rejects_a_changed_profile_count(self):
        case, canonical = self.first_case()
        trace = ic_m17.CanonicalTrace(
            1e30, canonical["record"]["trace"], canonical["record"]["trace_summary"])
        record, profile = ic_m17.profile_case(
            case["numbers"][0], case["length"], schedule_for(case),
            compiler=ic_m17.CoherentICCompiler(),
            library=ic_m17.load_control_library(ic_m17.LIBRARY),
            budget=ic_m17.BUDGET, trace=trace)
        record["profile"] = profile
        compact = ic_m17._compact_case(
            case, record, canonical, profile, trace.complete_digest.hexdigest(),
            ic_m17._case_classes(case, canonical["record"]))
        changed = deepcopy(compact)
        changed["profile"]["categories"][ic_m17.CROSS]["primitive_interactions"] += 1
        with self.assertRaisesRegex(ValueError, "do not partition"):
            ic_m17._validate_compact(case, changed, canonical,
                                     ic_m17.CoherentICCompiler())

    def test_group_definitions_match_the_accepted_totals(self):
        rows = [(case, self.canonical[case["name"]]["record"])
                for case in cases()]
        classes = [ic_m17._case_classes(case, record) for case, record in rows]
        self.assertEqual(sum(values["single_stage"] for values in classes), 18)
        self.assertEqual(sum(values["actual_sq_handoff"] for values in classes), 24)
        self.assertEqual(sum(values["br_cleanup"] for values in classes), 18)
        self.assertEqual(sum(values["actual_sq_handoff"] and values["br_cleanup"]
                             for values in classes), 6)
        self.assertEqual(sum(record["resources"]["primitive_interactions"]
                             for _, record in rows), 34_635_123)


if __name__ == "__main__":
    unittest.main()

