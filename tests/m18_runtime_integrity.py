"""Check the construction contracts shared by both M18 native variants."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ic_m18_runtime import VARIANTS, build_dataflow
from ic_research_artifacts import GraphSpec
from ic_result_controlled_library import load_control_library
from source_ic_coherent_compiler import CoherentICCompiler


LIBRARY = Path(__file__).resolve().parents[1] / "results/structure_library.json.gz"


class ConstructionContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler = CoherentICCompiler()
        cls.library = load_control_library(LIBRARY)

    def test_both_variants_install_one_library_and_one_external_number(self):
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                built = build_dataflow(
                    9, 3, compiler=self.compiler, library=self.library,
                    variant=variant,
                )
                built.net.check()
                self.assertEqual(built.initial, 9)
                self.assertEqual(built.length, 3)
                self.assertEqual(len(built.stages), 3)
                self.assertEqual(
                    built.initial_categories["literal_program_cells"],
                    len(self.compiler.code.nodes),
                )
                self.assertEqual(
                    sum(map(len, built.stage_cells)),
                    built.initial_categories["stage_cells"],
                )

    def test_direct_first_removes_only_the_first_package_activation(self):
        built = build_dataflow(
            9, 3, compiler=self.compiler, library=self.library,
            variant="direct-first",
        )
        self.assertTrue(built.stages[0]["initial_activation"])
        self.assertIsNone(built.stages[0]["activation"])
        self.assertTrue(all(stage["activation"] is not None
                            for stage in built.stages[1:]))
        self.assertFalse(built.code_leaves)

    def test_prewired_code_has_a_distinct_leaf_for_each_stage_and_library(self):
        for length in (1, 2, 3):
            with self.subTest(length=length):
                built = build_dataflow(
                    9, length, compiler=self.compiler, library=self.library,
                    variant="prewired-code",
                )
                self.assertEqual(len(built.code_leaves), length + 1)
                self.assertEqual(len(set(built.code_leaves)), length + 1)
                self.assertTrue(all(stage["program_supply"] == "prewired"
                                    for stage in built.stages))

    def test_unknown_variant_and_invalid_shape_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown M18 variant"):
            build_dataflow(
                0, 1, compiler=self.compiler, library=self.library,
                variant="unknown",
            )
        for initial, length in ((-1, 1), (0, 0), (0, 4)):
            with self.subTest(initial=initial, length=length), \
                 self.assertRaises(ValueError):
                build_dataflow(
                    initial, length, compiler=self.compiler,
                    library=self.library,
                )


if __name__ == "__main__":
    unittest.main()
