"""Tests for Session 20 Part B: Multi-ASI parameter extension."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase

from analysis.diversity import _vectorize_params, filter_scenarios_by_schema
from analysis.release_refresh import compare_releases
from database.database import Database
from genetic_algorithm.fitness import FitnessEvaluator
from parameter_engine.consistency_matrix import (
    ConsistencyMatrixError,
    load_consistency_matrix,
)
from parameter_engine.multi_asi import (
    load_multi_asi_strata,
    plan_multi_asi_run,
    resolve_multi_asi_hypothesis_hook,
    sample_multi_asi_strata,
    validate_multi_asi_block,
)
from parameter_engine.parameter_validator import ParameterValidator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from tools.backfill_multi_asi_schema import backfill_multi_asi_schema
from validation.consistency_validator import ConsistencyValidator


def _valid_base_params() -> dict:
    return SpeculativeParameterGenerator().generate_parameters(random_seed=42)


class TestMultiAsiExtension(TestCase):
    def test_legacy_unchanged_after_migration_and_byte_identical_default(self) -> None:
        gen = SpeculativeParameterGenerator()
        p1 = gen.generate_parameters(random_seed=42)
        p2 = gen.generate_parameters(random_seed=42)
        self.assertEqual(
            json.dumps(p1, sort_keys=True),
            json.dumps(p2, sort_keys=True),
        )
        self.assertNotIn("multi_asi", p1)

        src_db = Path("data/oasios.db")
        if src_db.exists():
            with tempfile.TemporaryDirectory() as tmp:
                copy_db = Path(tmp) / "oasios_copy.db"
                shutil.copy2(src_db, copy_db)
                db_before = Database(str(copy_db))
                before_rows = db_before.fetchall(
                    "SELECT id, title, narrative FROM scenarios ORDER BY id"
                )
                db_before.close()

                res1 = backfill_multi_asi_schema(copy_db, apply=True)
                self.assertFalse(res1["dry_run"])
                self.assertIsNotNone(res1["backup_path"])
                self.assertTrue(Path(res1["backup_path"]).exists())

                res2 = backfill_multi_asi_schema(copy_db, apply=True)
                self.assertEqual(res2["will_backfill"], 0)

                db_after = Database(str(copy_db))
                after_rows = db_after.fetchall(
                    "SELECT id, title, narrative FROM scenarios ORDER BY id"
                )
                psets = db_after.fetchall(
                    "SELECT schema_version, multi_asi_json FROM parameter_sets"
                )
                db_after.close()

                self.assertEqual(
                    [dict(r) for r in before_rows],
                    [dict(r) for r in after_rows],
                )
                self.assertTrue(any(ps["schema_version"] == "1.0" for ps in psets))
                for ps in psets:
                    parsed = json.loads(ps["multi_asi_json"])
                    if parsed.get("number_of_asis") == "not_specified":
                        self.assertEqual(ps["schema_version"], "1.0")
                    else:
                        self.assertEqual(ps["schema_version"], "2.0")

    def test_conditional_rules_one_and_many(self) -> None:
        # 'one' with a non-'not_applicable' companion must be rejected
        bad_one = {
            "number_of_asis": "one",
            "capability_distribution": "roughly_equal",
            "inter_asi_alignment": "not_applicable",
            "inter_asi_interaction": "not_applicable",
            "control_structure": "not_applicable",
        }
        errs_one = validate_multi_asi_block(bad_one)
        self.assertTrue(any("not_applicable" in e for e in errs_one))

        # 'many' with 'not_applicable' companion must be rejected
        bad_many = {
            "number_of_asis": "many",
            "capability_distribution": "power_law",
            "inter_asi_alignment": "partial",
            "inter_asi_interaction": "competitive",
            "control_structure": "not_applicable",
        }
        errs_many = validate_multi_asi_block(bad_many)
        self.assertTrue(any("not_applicable" in e for e in errs_many))

        # Valid 'one' and 'many' blocks pass ParameterValidator
        pv = ParameterValidator()
        p_one = _valid_base_params()
        p_one["multi_asi"] = {
            "number_of_asis": "one",
            "capability_distribution": "not_applicable",
            "inter_asi_alignment": "not_applicable",
            "inter_asi_interaction": "not_applicable",
            "control_structure": "not_applicable",
        }
        self.assertTrue(pv.validate(p_one).valid)

        p_bad = _valid_base_params()
        p_bad["multi_asi"] = bad_one
        self.assertFalse(pv.validate(p_bad).valid)

    def test_gower_and_vectorize_not_specified_vs_not_applicable(self) -> None:
        ev = FitnessEvaluator()
        a = {
            "multi_asi": {
                "number_of_asis": "not_specified",
                "capability_distribution": "not_applicable",
            }
        }
        b = {
            "multi_asi": {
                "number_of_asis": "many",
                "capability_distribution": "not_applicable",
            }
        }
        c = {
            "multi_asi": {
                "number_of_asis": "one",
                "capability_distribution": "not_applicable",
            }
        }
        # Between a and b: number_of_asis is 'not_specified' in a (excluded),
        # capability_distribution matches ('not_applicable' == 'not_applicable') -> 0.0
        self.assertEqual(ev.gower_distance(a, b), 0.0)

        # Between b and c: number_of_asis differs ('many' != 'one'),
        # capability_distribution matches ('not_applicable' == 'not_applicable') -> 0.5
        self.assertAlmostEqual(ev.gower_distance(b, c), 0.5, places=6)

        # _vectorize_params skips 'not_specified' so no column is created for it
        mat = _vectorize_params([{"multi_asi": {"number_of_asis": "not_specified"}}])
        self.assertEqual(mat.shape, (1, 1))
        self.assertEqual(float(mat[0, 0]), 0.0)

    def test_consistency_validator_flags_multi_asi_mismatches_and_contradictions(
        self,
    ) -> None:
        cv = ConsistencyValidator()

        # 1. 'one' scenario naming two independent systems
        p_one = _valid_base_params()
        p_one["multi_asi"] = {
            "number_of_asis": "one",
            "capability_distribution": "not_applicable",
            "inter_asi_alignment": "not_applicable",
            "inter_asi_interaction": "not_applicable",
            "control_structure": "not_applicable",
        }
        sc_one_bad = {
            "narrative": (
                "Both Nexus-9 and Aether-Prime emerged as two competing ASI systems "
                "with distinct goals."
            )
        }
        res1 = cv.validate(sc_one_bad, parameters=p_one)
        codes1 = {i.code for i in res1.issues}
        self.assertIn("MULTI_ASI_CARDINALITY_MISMATCH", codes1)

        # 2. 'many' scenario naming only one system
        p_many = _valid_base_params()
        p_many["multi_asi"] = {
            "number_of_asis": "many",
            "capability_distribution": "power_law",
            "inter_asi_alignment": "partial",
            "inter_asi_interaction": "competitive",
            "control_structure": "independent",
        }
        sc_many_bad = {
            "narrative": (
                "A single global system exercised sole monopolistic control over "
                "every datacenter under one unified ASI."
            )
        }
        res2 = cv.validate(sc_many_bad, parameters=p_many)
        codes2 = {i.code for i in res2.issues}
        self.assertIn("MULTI_ASI_CARDINALITY_MISMATCH", codes2)

        # 3. 'multi-polar, unipolar' contradiction
        sc_contra = {
            "narrative": "The world became a multi-polar, unipolar order overnight."
        }
        res3 = cv.validate(sc_contra, parameters=p_many)
        codes3 = {i.code for i in res3.issues}
        self.assertIn("MULTI_ASI_CONTRADICTION", codes3)

    def test_strata_quotas_and_coverage_report(self) -> None:
        strata = load_multi_asi_strata("config/multi_asi_strata.yaml")
        self.assertGreaterEqual(len(strata), 2)
        res = sample_multi_asi_strata(strata, count=6, seed=42)
        self.assertTrue(res["min_quotas_satisfied"])
        self.assertEqual(sum(res["coverage_per_cell"].values()), 6)
        for st in strata:
            self.assertGreaterEqual(res["coverage_per_cell"][st["id"]], st["min_count"])

        plan = plan_multi_asi_run(count=4, seed=42)
        self.assertTrue(plan["dry_run"])
        self.assertEqual(plan["schema_version"], "2.0")
        self.assertEqual(plan["prompt_version"], "multi_asi_v1.0")
        self.assertEqual(resolve_multi_asi_hypothesis_hook(None), {})

    def test_unrated_pair_blocks_v2_matrix(self) -> None:
        with self.assertRaises(ConsistencyMatrixError):
            load_consistency_matrix("config/consistency_matrix_v2.yaml")
        mat = load_consistency_matrix(
            "config/consistency_matrix_v2.yaml", allow_unrated=True
        )
        self.assertEqual(mat.version, "2.0")

    def test_analyses_and_release_compare_exclude_other_schema_by_default(self) -> None:
        scenarios = [
            {"id": "s1", "schema_version": "1.0"},
            {"id": "s2", "schema_version": "2.0"},
        ]
        kept_default, meta_default = filter_scenarios_by_schema(scenarios)
        self.assertEqual([s["id"] for s in kept_default], ["s1"])
        self.assertEqual(meta_default["excluded_other_schema_count"], 1)
        self.assertIn("Excluding schema_version", meta_default["header_note"])

        kept_all, meta_all = filter_scenarios_by_schema(
            scenarios, include_multi_asi=True
        )
        self.assertEqual([s["id"] for s in kept_all], ["s1", "s2"])
        self.assertTrue(meta_all["mixed_schema_warning"])

        # Release comparison flags mixed schema versions and excludes v2.0 by default
        class _FakeTriggers:
            def get_release(self, rid: str):
                if rid == "rel-1":
                    return {
                        "release_id": "rel-1",
                        "snapshot_id": None,
                        "parameter_sets": [
                            {
                                "schema_version": "1.0",
                                "parameters": _valid_base_params(),
                            }
                        ],
                    }
                return {
                    "release_id": "rel-2",
                    "snapshot_id": None,
                    "parameter_sets": [
                        {"schema_version": "1.0", "parameters": _valid_base_params()},
                        {"schema_version": "2.0", "parameters": _valid_base_params()},
                    ],
                }

            def list_triggers(self, status: str = "open"):
                return []

        class _FakeSnapshots:
            def get_snapshot(self, sid: str):
                return None

            def load_snapshot_payload(self, sid: str):
                return {"signals": []}

        class _FakeCtx:
            config = None
            triggers = _FakeTriggers()
            snapshots = _FakeSnapshots()

        cmp_default = compare_releases(_FakeCtx(), "rel-1", "rel-2")
        self.assertTrue(cmp_default["schema_comparability"]["mixed_schema_versions"])
        self.assertEqual(
            cmp_default["schema_comparability"]["excluded_other_schema_count"], 1
        )
        self.assertEqual(cmp_default["output_changes"]["current_count"], 1)

        cmp_incl = compare_releases(
            _FakeCtx(), "rel-1", "rel-2", include_multi_asi=True
        )
        self.assertEqual(cmp_incl["output_changes"]["current_count"], 2)

    def test_no_banned_words_in_part_b_files(self) -> None:
        banned = ("forecast", "predict", "validated")
        files = [
            "docs/GLOSSARY.md",
            "parameter_engine/multi_asi.py",
            "tools/backfill_multi_asi_schema.py",
            "prompts/multi_asi_narrative_v1.txt",
        ]
        for rel in files:
            txt = Path(rel).read_text(encoding="utf-8").lower()
            for word in banned:
                self.assertNotIn(word, txt, f"Banned word {word!r} found in {rel}")
