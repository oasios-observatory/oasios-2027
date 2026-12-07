"""Tests for Session 21: Multi-ASI exploration, archetype split, simulation, and templates."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest import TestCase

from analysis.archetype_analysis import analyze_archetypes
from analysis.multi_asi_exploration import (
    EXPLORATION_LABEL,
    SAMPLING_QUOTA_LINE,
    MultiAsiComparisonError,
    compare_multi_asi_cells,
)
from analysis.pdf_report import REPORT_SECTIONS
from analysis.wildcard_stress import (
    apply_perturbation,
    evaluate_perturbed_coherence,
    load_wildcards,
)
from database.database import Database
from database.repositories.indicator_repository import IndicatorRepository
from parameter_engine.consistency_matrix import load_consistency_matrix
from parameter_engine.parameter_validator import ParameterValidator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator
from signal_intelligence.indicator_collector import collect_indicators
from simulation.agent_race import (
    actor_count_sensitivity,
    run_agent_race,
    run_multi_asi_simulation_batch,
)


def _make_scenario(
    sid: str,
    *,
    num_asi: str,
    seed: int,
    snapshot_id: str = "snap-1",
    model_digest: str = "sha256:abc123",
    stratum_id: str | None = None,
) -> dict:
    p = SpeculativeParameterGenerator().generate_parameters(random_seed=seed)
    if num_asi == "one":
        p["multi_asi"] = {
            "number_of_asis": "one",
            "capability_distribution": "not_applicable",
            "inter_asi_alignment": "not_applicable",
            "inter_asi_interaction": "not_applicable",
            "control_structure": "not_applicable",
        }
        narr = "One unified ASI system emerged and governed infrastructure."
    else:
        p["multi_asi"] = {
            "number_of_asis": num_asi,
            "capability_distribution": "roughly_equal",
            "inter_asi_alignment": "partial",
            "inter_asi_interaction": "competitive",
            "control_structure": "independent",
        }
        narr = "Nexus-1 and Aether-2 emerged as two competing ASI systems with distinct goals."
    return {
        "id": sid,
        "title": f"Scenario {sid}",
        "narrative": narr,
        "snapshot_id": snapshot_id,
        "model_digest": model_digest,
        "random_seed": seed,
        "stratum_id": stratum_id or f"cell_{num_asi}",
        "schema_version": "2.0",
        "structured_data": p,
    }


class TestMultiAsiExploration(TestCase):
    def test_comparison_refuses_mismatched_controls_or_small_n(self) -> None:
        base_a = [
            _make_scenario(f"a{i}", num_asi="one", seed=100 + i) for i in range(3)
        ]
        base_b = [
            _make_scenario(f"b{i}", num_asi="two_to_three", seed=100 + i)
            for i in range(3)
        ]

        # Too few scenarios when min_per_cell=30
        with self.assertRaises(MultiAsiComparisonError) as ctx_n:
            compare_multi_asi_cells(base_a + base_b, min_per_cell=30)
        self.assertIn("below minimum 30", str(ctx_n.exception))

        # Mismatched snapshot_id
        diff_snap = [
            _make_scenario(
                f"b{i}", num_asi="two_to_three", seed=100 + i, snapshot_id="snap-2"
            )
            for i in range(3)
        ]
        with self.assertRaises(MultiAsiComparisonError) as ctx_s:
            compare_multi_asi_cells(base_a + diff_snap, min_per_cell=3)
        self.assertIn("Snapshot mismatch", str(ctx_s.exception))

        # Mismatched model_digest
        diff_dig = [
            _make_scenario(
                f"b{i}",
                num_asi="two_to_three",
                seed=100 + i,
                model_digest="sha256:other",
            )
            for i in range(3)
        ]
        with self.assertRaises(MultiAsiComparisonError) as ctx_d:
            compare_multi_asi_cells(base_a + diff_dig, min_per_cell=3)
        self.assertIn("Model digest mismatch", str(ctx_d.exception))

        # Mismatched seeds
        diff_seed = [
            _make_scenario(f"b{i}", num_asi="two_to_three", seed=900 + i)
            for i in range(3)
        ]
        with self.assertRaises(MultiAsiComparisonError) as ctx_seed:
            compare_multi_asi_cells(base_a + diff_seed, min_per_cell=3)
        self.assertIn("Seed mismatch", str(ctx_seed.exception))

        # Valid small test set runs cleanly
        res = compare_multi_asi_cells(base_a + base_b, min_per_cell=3, n_bootstrap=40)
        self.assertEqual(res["epistemic_label"], EXPLORATION_LABEL)
        self.assertEqual(res["sampling_note"], SAMPLING_QUOTA_LINE)
        self.assertEqual(len(res["cells"]), 2)
        self.assertEqual(len(res["pairwise_comparisons"]), 1)

    def test_archetype_split_excludes_legacy_and_adds_labels(self) -> None:
        legacy_p = SpeculativeParameterGenerator().generate_parameters(random_seed=1)
        legacy_sc = {
            "id": "leg-1",
            "title": "Legacy",
            "generation_method": "speculative",
            "structured_data": legacy_p,
        }
        m_one = _make_scenario("m1", num_asi="one", seed=10)
        m_two = _make_scenario("m2", num_asi="two_to_three", seed=11)
        m_many = _make_scenario("m3", num_asi="many", seed=12)

        res = analyze_archetypes([legacy_sc, m_one, m_two, m_many], [], k=2, seed=42)
        self.assertEqual(res["cluster_count"], 1)  # legacy cohort
        multi = res["multi_asi_clustering"]
        self.assertEqual(multi["excluded_legacy_count"], 1)
        self.assertEqual(multi["excluded_legacy_ids"], ["leg-1"])
        labels = " | ".join(a["label"] for a in multi["archetypes"])
        self.assertTrue(
            "unified" in labels or "multiple independent systems" in labels,
            f"Expected unified/multiple label in {labels!r}",
        )

    def test_simulation_determinism_config_hash_and_unsourced_flag(self) -> None:
        p = {
            "n_actors": 3,
            "capability_distribution": "roughly_equal",
            "inter_actor_alignment": "partial",
            "interaction_regime": "competitive",
        }
        r1 = run_agent_race(p, seed=77)
        r2 = run_agent_race(p, seed=77)
        self.assertEqual(r1["config_hash"], r2["config_hash"])
        self.assertEqual(r1["final_actor_capabilities"], r2["final_actor_capabilities"])
        self.assertEqual(r1["epistemic_label"], "model output under assumptions")
        self.assertIn(
            r1["outcome_regime"],
            ("one_dominant", "stable_multiple", "no_stable_outcome"),
        )

        # Unsourced parameters are flagged
        unsourced_specs = {"n_actors": {"value": 3, "source_note": "", "author": ""}}
        r_warn = run_agent_race(p, seed=77, param_specs=unsourced_specs)
        self.assertTrue(len(r_warn["provenance_warnings"]) >= 1)

        batch = run_multi_asi_simulation_batch(
            [{"id": "c1", "label": "3 actors", "params": p}],
            seeds=(42, 43),
        )
        self.assertEqual(batch["epistemic_label"], "model output under assumptions")
        sens = actor_count_sensitivity(p, actor_counts=(1, 3, 5), seeds=(42,))
        self.assertEqual(len(sens["sweep"]), 3)

    def test_no_probability_or_likelihood_claims_in_outputs(self) -> None:
        base_a = [
            _make_scenario(f"a{i}", num_asi="one", seed=100 + i) for i in range(3)
        ]
        base_b = [
            _make_scenario(f"b{i}", num_asi="two_to_three", seed=100 + i)
            for i in range(3)
        ]
        comp = compare_multi_asi_cells(base_a + base_b, min_per_cell=3, n_bootstrap=20)
        arch = analyze_archetypes(base_a + base_b, [], k=2, seed=42)
        sim = run_multi_asi_simulation_batch(
            [{"id": "c1", "label": "one", "params": {"n_actors": 1}}], seeds=(42,)
        )
        blob = json.dumps({"comp": comp, "arch": arch, "sim": sim}).lower()
        # Strip the mandatory disclaimer phrase "not likelihood" before checking
        blob_cleaned = blob.replace("not likelihood", "")
        self.assertNotIn("probability", blob_cleaned)
        self.assertNotIn("likelihood", blob_cleaned)
        self.assertFalse(re.search(r"\b(more|less) likely\b", blob_cleaned))

    def test_indicators_wildcards_signposts_and_report_section(self) -> None:
        ind_txt = Path("config/indicators.yaml").read_text(encoding="utf-8")
        for cid in (
            "frontier_lab_capability_gap",
            "organizations_near_frontier_count",
            "largest_cluster_compute_concentration",
            "open_weights_frontier_lag",
        ):
            self.assertIn(f"id: {cid}", ind_txt)
        self.assertEqual(ind_txt.count("defined_by: pending"), 4)
        self.assertGreaterEqual(ind_txt.count("status: blocked_until_reviewed"), 12)

        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(str(Path(tmp) / "t.db"))
            db.migrate()
            repo = IndicatorRepository(db)
            repo.sync_from_config("config/indicators.yaml")
            synced = repo.get_indicator("frontier_lab_capability_gap")
            self.assertIsNotNone(synced)
            self.assertEqual(synced["status"], "blocked_until_reviewed")
            with self.assertRaises(ValueError):
                collect_indicators(
                    indicator_repository=repo,
                    indicator_ids=["frontier_lab_capability_gap"],
                )
            db.close()

        # 3 clearly marked multi-ASI wildcard examples + coherence check
        wcs = load_wildcards("config/wildcards.yaml", section="multi_asi_wildcards")
        self.assertEqual(len(wcs), 3)
        base_p = SpeculativeParameterGenerator().generate_parameters(random_seed=42)
        base_p["multi_asi"] = {
            "number_of_asis": "two_to_three",
            "capability_distribution": "one_dominant",
            "inter_asi_alignment": "partial",
            "inter_asi_interaction": "mixed",
            "control_structure": "independent",
        }
        mat = load_consistency_matrix("config/consistency_matrix.yaml")
        pv = ParameterValidator()
        for wc in wcs:
            _, pert = apply_perturbation(base_p, wc)
            coh = evaluate_perturbed_coherence(pert, matrix=mat, validator=pv)
            self.assertIn(
                coh["coherence_status"], ("coherent", "conditional", "incoherent")
            )

        # Signpost template has 1 clearly marked example
        sp_txt = Path("config/signposts.yaml").read_text(encoding="utf-8")
        self.assertIn("example_multi_asi_frontier_orgs", sp_txt)
        self.assertIn("example_only_draft", sp_txt)

        # Report section registered
        self.assertIn("multi_asi_exploration", REPORT_SECTIONS)
