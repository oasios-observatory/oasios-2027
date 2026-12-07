"""Tests for Session 22: Multi-ASI composition from parent scenarios."""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase

from analysis.multi_asi_exploration import (
    COMPOSED_INDEPENDENCE_LINE,
    THREE_WAY_LABEL,
    MultiAsiComparisonError,
    compare_three_way_methods,
)
from analysis.wildcard_stress import apply_perturbation, load_wildcards
from composition.composer import (
    check_compatibility,
    compose_scenario_parameters,
    plan_composition_dry_run,
    validate_composed_narrative,
)
from composition.config_guard import (
    CompositionApprovalError,
    compute_composition_config_hash,
    load_composition_config,
    require_composition_approval,
)
from composition.parent_selection import (
    extract_emergence_timing,
    select_parent_sets,
    validate_parent_group,
)
from composition.profile import build_system_profiles
from database.database import Database
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def _approved_config(method: str = "conservative_combination") -> dict:
    cfg = load_composition_config("config/composition.yaml")
    cfg["approval_status"] = "approved"
    cfg["approved_by"] = "tester"
    cfg["approved_at"] = "2026-12-07T00:00:00Z"
    cfg["world_level_rule"] = {
        "method": method,
        "designated_parent_index": 0,
        "justification": "test justification",
        "bias_warning_acknowledged": True,
    }
    cfg["parameter_classification"] = {
        "ai_capability_progression.pace": "per_system",
        "ai_capability_progression.recursive_self_improvement_rate": "per_system",
        "ai_capability_progression.horizon_years": "per_system",
        "technological_development.compute_scaling": "world_level",
        "technological_development.algorithmic_efficiency_gain": "per_system",
        "technological_development.hardware_bottleneck": "world_level",
        "ai_architecture.paradigm": "per_system",
        "ai_architecture.agentic_autonomy": "per_system",
        "ai_architecture.interpretability_level": "per_system",
        "economic_transformation.automation_displacement": "world_level",
        "economic_transformation.productivity_multiplier": "world_level",
        "economic_transformation.distribution_model": "world_level",
        "governance_regime.regulatory_model": "world_level",
        "governance_regime.enforcement_capacity": "world_level",
        "governance_regime.international_coordination": "world_level",
        "alignment_and_control.alignment_maturity": "per_system",
        "alignment_and_control.corrigibility": "per_system",
        "alignment_and_control.deception_risk": "per_system",
        "geopolitical_competition.race_intensity": "world_level",
        "geopolitical_competition.polarity": "world_level",
        "geopolitical_competition.espionage_and_proliferation": "world_level",
        "human_ai_relationship.integration_mode": "world_level",
        "human_ai_relationship.human_agency_preservation": "world_level",
        "human_ai_relationship.societal_trust": "world_level",
        "technological_concentration.market_structure": "world_level",
        "technological_concentration.open_source_viability": "world_level",
        "technological_concentration.frontier_actor_count": "derived",
        "asi_emergence.emergence_mode": "per_system",
        "asi_emergence.takeoff_speed": "per_system",
        "asi_emergence.strategic_decisiveness": "per_system",
    }
    cfg["approved_config_hash"] = compute_composition_config_hash(cfg)
    return cfg


def _parent_sc(
    sid: str,
    *,
    seed: int,
    horizon: int = 12,
    schema_version: str = "1.0",
    model_digest: str = "sha256:pinned123",
    signal_ids: list[str] | None = None,
    narrative: str = "A frontier system emerged.",
    market_structure: str = "oligopoly",
    num_asi: str | None = None,
) -> dict:
    p = SpeculativeParameterGenerator().generate_parameters(random_seed=seed)
    p["ai_capability_progression"]["horizon_years"] = horizon
    p["technological_concentration"]["market_structure"] = market_structure
    if num_asi is not None:
        p["multi_asi"] = {
            "number_of_asis": num_asi,
            "capability_distribution": "not_applicable",
            "inter_asi_alignment": "not_applicable",
            "inter_asi_interaction": "not_applicable",
            "control_structure": "not_applicable",
        }
    return {
        "id": sid,
        "title": f"Parent {sid}",
        "narrative": narrative,
        "status": "well-formed",
        "schema_version": schema_version,
        "model_digest": model_digest,
        "linked_signal_ids": signal_ids or [f"sig-{sid}-1", f"sig-{sid}-2"],
        "structured_data": p,
    }


class TestComposition(TestCase):
    def test_refuses_unapproved_config_and_unclear_classification(self) -> None:
        # Default shipped config/composition.yaml must be refused
        with self.assertRaises(CompositionApprovalError):
            require_composition_approval("config/composition.yaml")

        # Classification with 'unclear' must be refused
        cfg = _approved_config()
        cfg["parameter_classification"]["ai_capability_progression.pace"] = "unclear"
        cfg["approved_config_hash"] = compute_composition_config_hash(cfg)
        with self.assertRaises(CompositionApprovalError) as ctx:
            require_composition_approval(cfg)
        self.assertIn("unclear", str(ctx.exception))

    def test_parent_selection_filters_and_reuse_cap(self) -> None:
        cfg = _approved_config()
        p1 = _parent_sc("p1", seed=1, horizon=10, signal_ids=["s1", "s2"])
        p_far = _parent_sc("p_far", seed=2, horizon=20, signal_ids=["s3", "s4"])
        p_schema = _parent_sc(
            "p_sch", seed=3, horizon=11, schema_version="2.0", signal_ids=["s5", "s6"]
        )
        p_dig = _parent_sc(
            "p_dig", seed=4, horizon=11, model_digest="latest", signal_ids=["s7", "s8"]
        )
        p_ovl = _parent_sc("p_ovl", seed=5, horizon=11, signal_ids=["s1", "s2"])

        ok_far, r_far, _ = validate_parent_group([p1, p_far], {}, config=cfg)
        self.assertFalse(ok_far)
        self.assertTrue(any("Horizon gap" in r for r in r_far))

        ok_sch, r_sch, _ = validate_parent_group([p1, p_schema], {}, config=cfg)
        self.assertFalse(ok_sch)
        self.assertTrue(any("schema_versions" in r for r in r_sch))

        ok_dig, r_dig, _ = validate_parent_group([p1, p_dig], {}, config=cfg)
        self.assertFalse(ok_dig)
        self.assertTrue(any("pinned model_digest" in r for r in r_dig))

        ok_ovl, r_ovl, _ = validate_parent_group([p1, p_ovl], {}, config=cfg)
        self.assertFalse(ok_ovl)
        self.assertTrue(any("Signal overlap" in r for r in r_ovl))

        # Reuse cap enforcement (max_parent_reuse=3)
        p2 = _parent_sc("p2", seed=6, horizon=11, signal_ids=["s10"])
        p3 = _parent_sc("p3", seed=7, horizon=11, signal_ids=["s11"])
        p4 = _parent_sc("p4", seed=8, horizon=11, signal_ids=["s12"])
        p5 = _parent_sc("p5", seed=9, horizon=11, signal_ids=["s13"])
        sel = select_parent_sets([p1, p2, p3, p4, p5], [], config=cfg, arity=2)
        # p1 can appear in at most 3 accepted pairs
        p1_uses = sum(1 for a in sel["accepted"] if "p1" in a["parent_ids"])
        self.assertLessEqual(p1_uses, 3)
        self.assertTrue(
            any(
                any("reuse cap" in r for r in rej["reasons"]) for rej in sel["rejected"]
            )
        )

    def test_exclusions_and_name_collision_and_determinism(self) -> None:
        cfg = _approved_config()
        p_one = _parent_sc("p_one", seed=10, num_asi="one")
        p_mono = _parent_sc("p_mono", seed=11, market_structure="monopoly")
        p_a = _parent_sc(
            "pa",
            seed=12,
            horizon=10,
            signal_ids=["sa1"],
            narrative="Aether and Hyperion led the research push.",
        )
        p_b = _parent_sc(
            "pb",
            seed=13,
            horizon=11,
            signal_ids=["sb1"],
            narrative="Standalone lab pursued independent capability.",
        )

        # Exclusion checks
        c_one = check_compatibility(
            p_a["structured_data"],
            [p_one, p_b],
            exclusions_path="config/composition_exclusions.yaml",
        )
        self.assertFalse(c_one["compatible"])
        self.assertTrue(any("number_of_asis" in r for r in c_one["rejection_reasons"]))

        c_mono = check_compatibility(
            p_a["structured_data"],
            [p_mono, p_b],
            exclusions_path="config/composition_exclusions.yaml",
        )
        self.assertFalse(c_mono["compatible"])
        self.assertTrue(
            any("market_structure" in r for r in c_mono["rejection_reasons"])
        )

        # Name collision detection ('Aether' is in p_a's narrative and system_names[0])
        prof = build_system_profiles(
            [p_a, p_b], cfg["parameter_classification"], cfg["system_names"]
        )
        self.assertTrue(prof["has_collision"])
        self.assertEqual(prof["name_collisions"][0]["system_name"], "Aether")

        # Determinism & non-evidence_based label
        inter = {
            "inter_asi_alignment": "partial",
            "inter_asi_interaction": "competitive",
            "control_structure": "independent",
        }
        r1 = compose_scenario_parameters(
            [p_a, p_b], config=cfg, interaction_choice=inter, seed=42
        )
        r2 = compose_scenario_parameters(
            [p_a, p_b], config=cfg, interaction_choice=inter, seed=42
        )
        self.assertEqual(
            r1["composition"]["config_hash"], r2["composition"]["config_hash"]
        )
        self.assertEqual(r1["epistemic_label"], "composed from parents")
        self.assertNotEqual(r1["epistemic_label"], "evidence_based")
        self.assertEqual(r1["linked_signal_ids"], ["sa1", "sb1"])
        self.assertEqual(r1["composition"]["parent_ids"], ["pa", "pb"])

        # Narrative check
        nav_ok = validate_composed_narrative(
            "Aether and Borealis emerged as two competing ASI systems with distinct goals.",
            r1["parameters"],
            r1["composition"]["assigned_names"],
            [p_a["narrative"], p_b["narrative"]],
        )
        self.assertTrue(nav_ok["valid"])

    def test_emergence_timing_deterministic_vs_llm_tagged(self) -> None:
        p1 = _parent_sc("t1", seed=1, horizon=10)
        p2 = _parent_sc("t2", seed=2, horizon=15)
        t_det = extract_emergence_timing([p1, p2], narrative_extraction_enabled=False)
        self.assertEqual(t_det["timing_label"], "leader_follower")
        self.assertEqual(t_det["assessed_by"], "deterministic")

        # Missing structured horizon -> unknown when narrative extraction is off
        p_miss = _parent_sc("tm", seed=3, horizon=10, narrative="Emergence in 2036.")
        del p_miss["structured_data"]["ai_capability_progression"]["horizon_years"]
        t_unk = extract_emergence_timing(
            [p1, p_miss], narrative_extraction_enabled=False
        )
        self.assertEqual(t_unk["timing_label"], "unknown")

        t_llm = extract_emergence_timing(
            [p1, p_miss],
            narrative_extraction_enabled=True,
            model_digest="sha256:llm1",
            prompt_hash="phash1",
        )
        self.assertEqual(t_llm["assessed_by"], "llm")
        self.assertEqual(t_llm["model_digest"], "sha256:llm1")
        self.assertEqual(t_llm["prompt_hash"], "phash1")

    def test_migration_023_and_dry_run_on_db_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_copy = Path(tmp) / "test.db"
            src = Path("data/oasios.db")
            if src.exists():
                shutil.copy2(src, db_copy)
            db = Database(str(db_copy))
            db.migrate()
            tables = {
                r["name"]
                for r in db.fetchall(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertIn("composition_attempts", tables)
            self.assertIn("composed_scenarios", tables)
            db.close()

            # Dry run refuses unapproved config/composition.yaml
            with self.assertRaises(CompositionApprovalError):
                plan_composition_dry_run(db_copy, model_digest="sha256:pinned123")

            # Dry run with approved temporary config succeeds
            cfg_path = Path(tmp) / "comp_approved.yaml"
            cfg_path.write_text(json.dumps(_approved_config()), encoding="utf-8")
            plan = plan_composition_dry_run(
                db_copy, model_digest="sha256:pinned123", config_path=cfg_path, limit=3
            )
            self.assertTrue(plan["dry_run"])
            self.assertIn("rejections", plan)

    def test_three_way_comparison_and_no_probability_wording(self) -> None:
        # Legacy generation remains byte-identical
        g = SpeculativeParameterGenerator()
        self.assertEqual(
            json.dumps(g.generate_parameters(random_seed=42), sort_keys=True),
            json.dumps(g.generate_parameters(random_seed=42), sort_keys=True),
        )

        # Build small test set of 3 scenarios per method (direct, perturbed, composed)
        wcs = load_wildcards("config/wildcards.yaml", section="composition_wildcards")
        self.assertEqual(len(wcs), 1)
        scenarios: list[dict] = []
        for method in ("direct", "perturbed", "composed"):
            for i in range(3):
                p = g.generate_parameters(random_seed=200 + i)
                if method == "perturbed":
                    _, p = apply_perturbation(p, wcs[0])
                else:
                    p["multi_asi"] = {
                        "number_of_asis": "two_to_three",
                        "capability_distribution": "roughly_equal",
                        "inter_asi_alignment": "partial",
                        "inter_asi_interaction": "competitive",
                        "control_structure": "independent",
                    }
                scenarios.append(
                    {
                        "id": f"{method}-{i}",
                        "generation_method": method,
                        "snapshot_id": "snap-1",
                        "model_digest": "sha256:pinned123",
                        "matrix_version": "2.0",
                        "prompt_version": "multi_asi_v1.0",
                        "random_seed": 200 + i,
                        "narrative": "Aether and Borealis are two competing ASI systems.",
                        "structured_data": p,
                        "composition": (
                            {"parent_ids": ["p1", "p2"], "overlap": 0.1}
                            if method == "composed"
                            else {}
                        ),
                    }
                )

        # Refuses when min_per_cell=30
        with self.assertRaises(MultiAsiComparisonError):
            compare_three_way_methods(scenarios, min_per_cell=30)

        # Refuses on seed mismatch
        bad = list(scenarios)
        bad[-1] = {**bad[-1], "random_seed": 999}
        with self.assertRaises(MultiAsiComparisonError):
            compare_three_way_methods(bad, min_per_cell=3)

        # Succeeds on small test set (min_per_cell=3)
        res = compare_three_way_methods(scenarios, min_per_cell=3, n_bootstrap=20)
        self.assertEqual(res["epistemic_label"], THREE_WAY_LABEL)
        self.assertEqual(res["independence_note"], COMPOSED_INDEPENDENCE_LINE)
        self.assertEqual(
            set(res["methods"].keys()), {"direct", "perturbed", "composed"}
        )

        blob = json.dumps(res).lower()
        self.assertNotIn("probability", blob)
        self.assertNotIn("likelihood", blob)
        self.assertFalse(re.search(r"\b(more|less) likely\b", blob))
