"""Tests for Session 7: morphological consistency matrix, sampler, coverage, and diversity metrics."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from analysis.diversity import (
    compare_matrix_before_and_after,
    compute_diversity_metrics,
)
from genetic_algorithm.fitness import FitnessEvaluator
from interface import open_services
from interface.consistency_view import load_consistency_overview
from main import main as cli_main
from parameter_engine.consistency_matrix import (
    ConsistencyMatrixError,
    load_consistency_matrix,
)
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def test_sampler_never_returns_inconsistent_combination() -> None:
    matrix = load_consistency_matrix("config/consistency_matrix.yaml")
    gen = SpeculativeParameterGenerator()
    for seed in range(500, 525):
        params = gen.generate_parameters(
            random_seed=seed,
            consistency_matrix="config/consistency_matrix.yaml",
        )
        ev = matrix.evaluate_parameters(params)
        assert ev["is_consistent"] is True
        assert ev["inconsistent_pairs"] == []


def test_matrix_rejects_unrated_pair_missing_pair_and_missing_rater(
    tmp_path: Path,
) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)

    # 1. Unrated template must fail
    failed_tpl = False
    try:
        load_consistency_matrix("config/consistency_matrix_template.yaml")
    except ConsistencyMatrixError:
        failed_tpl = True
    assert failed_tpl

    # 2. Missing rated_by must fail
    base_txt = Path("config/consistency_matrix.yaml").read_text(encoding="utf-8")
    no_rater = tmp_path / "no_rater.yaml"
    no_rater.write_text(
        base_txt.replace('rated_by: "example_template"', 'rated_by: ""', 1),
        encoding="utf-8",
    )
    failed_rater = False
    try:
        load_consistency_matrix(no_rater)
    except ConsistencyMatrixError:
        failed_rater = True
    assert failed_rater

    # 3. Inconsistent pair without reason must fail
    no_reason = tmp_path / "no_reason.yaml"
    no_reason.write_text(
        base_txt.replace(
            'reason: "Example incompatibility: discontinuous capability jump conflicts with multi-decade soft takeoff."',
            'reason: ""',
            1,
        ),
        encoding="utf-8",
    )
    failed_reason = False
    try:
        load_consistency_matrix(no_reason)
    except ConsistencyMatrixError:
        failed_reason = True
    assert failed_reason


def test_generation_byte_identical_when_matrix_option_is_off() -> None:
    gen1 = SpeculativeParameterGenerator()
    gen2 = SpeculativeParameterGenerator()
    p1 = gen1.generate_parameters(random_seed=42)
    p2 = gen2.generate_parameters(random_seed=42, consistency_matrix=None)
    assert json.dumps(p1, sort_keys=True) == json.dumps(p2, sort_keys=True)
    assert gen1.build_generation_metadata(
        random_seed=42
    ) == gen2.build_generation_metadata(random_seed=42)

    ev_default = FitnessEvaluator().evaluate(p1)
    assert "matrix_consistency_score" not in ev_default


def test_matrix_version_recorded_in_generation_metadata() -> None:
    gen = SpeculativeParameterGenerator()
    gen.generate_parameters(
        random_seed=10,
        consistency_matrix="config/consistency_matrix.yaml",
    )
    meta = gen.build_generation_metadata(random_seed=10)
    assert meta["consistency_matrix_version"] == "example-0.1"


def test_diversity_metrics_deterministic_and_identical_vs_varied_bounds() -> None:
    gen = SpeculativeParameterGenerator()
    p0 = gen.generate_parameters(random_seed=100)
    identical = [
        {
            "title": "Same Title",
            "summary": "Identical summary text here.",
            "parameters": p0,
        }
        for _ in range(6)
    ]
    div_same_1 = compute_diversity_metrics(identical, n_bootstrap=30, seed=42)
    div_same_2 = compute_diversity_metrics(identical, n_bootstrap=30, seed=42)
    assert div_same_1 == div_same_2
    assert div_same_1["metrics"]["mean_pairwise_gower"] == 0.0
    assert div_same_1["metrics"]["pc_grid_occupied"] == 1
    assert div_same_1["metrics"]["effective_archetypes"] == 1.0

    varied = [
        {
            "title": f"Trajectory {i} Variant Alpha",
            "summary": f"Unique narrative summary number {i} covering domain {i * 7}.",
            "parameters": gen.generate_parameters(random_seed=200 + i),
        }
        for i in range(10)
    ]
    div_var = compute_diversity_metrics(varied, n_bootstrap=30, seed=42)
    assert div_var["metrics"]["mean_pairwise_gower"] > 0.25
    assert div_var["metrics"]["pc_grid_occupied"] > 1
    assert div_var["metrics"]["effective_archetypes"] > 1.5


def test_before_and_after_report_shows_both_conditions_and_cli_analyze(
    tmp_path: Path, capsys
) -> None:
    comp = compare_matrix_before_and_after(
        list(range(1000, 1012)),
        matrix_path="config/consistency_matrix.yaml",
        n_bootstrap=30,
        seed=42,
    )
    assert comp["without_matrix"]["n"] == 12
    assert comp["with_matrix"]["n"] == 12
    for key in ("mean_pairwise_gower", "pc_grid_occupied", "effective_archetypes"):
        assert "ci_low" in comp["without_matrix"]["confidence_intervals"][key]
        assert "ci_high" in comp["with_matrix"]["confidence_intervals"][key]
    assert (
        "without judging" in comp["tradeoff_note"].lower()
        or "without" in comp["tradeoff_note"].lower()
    )

    real_db = Path("data/oasios.db")
    if real_db.exists():
        tmp_path.mkdir(parents=True, exist_ok=True)
        copy_db = tmp_path / "oasios_copy_s7.db"
        shutil.copy2(real_db, copy_db)

        ctx = open_services(db_path=str(copy_db), with_ollama=False)
        try:
            ov = load_consistency_overview(ctx)
            assert ov["coverage"] is not None
            assert ov["coverage"]["existing_scenarios_checked"] > 0
        finally:
            ctx.close()

        rc = cli_main(["analyze", "--db-path", str(copy_db)])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert "matrix_coverage" in out
        assert "diversity_before_after" in out


def test_diversity_ci_bounds_contain_estimate_and_suppress_small_n() -> None:
    # When n >= 20 (default min_ci_n=20), every reported interval satisfies lo <= estimate <= hi
    comp_large = compare_matrix_before_and_after(
        list(range(1000, 1025)),
        matrix_path="config/consistency_matrix.yaml",
        n_bootstrap=40,
        seed=42,
    )
    assert comp_large["without_matrix"]["ci_suppressed"] is False
    assert comp_large["with_matrix"]["ci_suppressed"] is False
    for cond in ("without_matrix", "with_matrix"):
        for mk, entry in comp_large[cond]["confidence_intervals"].items():
            assert entry["suppressed"] is False, f"{cond}.{mk} should not be suppressed"
            assert (
                entry["ci_low"] <= entry["mean"] <= entry["ci_high"]
            ), f"{cond}.{mk}: {entry['mean']} outside [{entry['ci_low']}, {entry['ci_high']}]"

    # When n < min_ci_n (default 20), intervals are suppressed with reason
    comp_small = compare_matrix_before_and_after(
        list(range(1000, 1012)),
        matrix_path="config/consistency_matrix.yaml",
        n_bootstrap=40,
        seed=42,
    )
    assert comp_small["without_matrix"]["ci_suppressed"] is True
    for mk, entry in comp_small["without_matrix"]["confidence_intervals"].items():
        assert entry["suppressed"] is True
        assert entry["ci_low"] is None
        assert entry["ci_high"] is None
        assert entry["suppression_reason"] == "n too small for an interval"

    # Configurable min_ci_n allows intervals when n >= min_ci_n and still enforces lo <= mean <= hi
    comp_custom = compare_matrix_before_and_after(
        list(range(1000, 1012)),
        matrix_path="config/consistency_matrix.yaml",
        n_bootstrap=40,
        seed=42,
        min_ci_n=10,
    )
    for cond in ("without_matrix", "with_matrix"):
        for mk, entry in comp_custom[cond]["confidence_intervals"].items():
            assert entry["ci_low"] <= entry["mean"] <= entry["ci_high"]
