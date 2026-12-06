"""Tests for Session 17: Quantitative simulation models, provenance, sensitivity, and indicator linking."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from database.database import Database
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.simulation_repository import SimulationRepository
from simulation import (
    SimulationValidationError,
    audit_hypothesis_links,
    audit_parameter_provenance,
    compare_trajectory_to_indicators,
    compute_config_hash,
    extract_default_params,
    load_simulation_config,
    map_scenario_params_to_model_inputs,
    morris_sensitivity,
    one_at_a_time_sensitivity,
    run_agent_race,
    run_system_dynamics,
)
from simulation.system_dynamics import validate_trajectory_outputs


def test_deterministic_runs_for_same_seed_and_config() -> None:
    cfg = load_simulation_config("config/simulation_models.yaml")
    h1 = compute_config_hash(cfg)
    h2 = compute_config_hash(cfg)
    assert h1 == h2

    sd_params = extract_default_params(cfg["system_dynamics"]["parameters"])
    t1 = run_system_dynamics(sd_params, seed=42)
    t2 = run_system_dynamics(sd_params, seed=42)
    assert t1 == t2

    abm_params = extract_default_params(cfg["agent_race"]["parameters"])
    a1 = run_agent_race(abm_params, seed=99)
    a2 = run_agent_race(abm_params, seed=99)
    assert a1 == a2


def test_output_units_and_ranges_checked() -> None:
    cfg = load_simulation_config("config/simulation_models.yaml")
    sd_params = extract_default_params(cfg["system_dynamics"]["parameters"])
    traj = run_system_dynamics(sd_params, seed=42)
    assert traj["units"]["compute_log10_flops"] == "log10_FLOPs"
    assert traj["units"]["capability_index"] == "index_0_to_100"
    assert all(0.0 <= c <= 100.0 for c in traj["capability_index"])

    # Negative tests: invalid inputs & out-of-range outputs
    try:
        run_system_dynamics({**sd_params, "horizon_years": 0.0}, seed=42)
        raise AssertionError("Expected SimulationValidationError")
    except SimulationValidationError:
        pass

    abm_params = extract_default_params(cfg["agent_race"]["parameters"])
    try:
        run_agent_race({**abm_params, "n_actors": 1}, seed=42)
        raise AssertionError("Expected SimulationValidationError")
    except SimulationValidationError:
        pass

    bad_traj = {**traj, "capability_index": [105.0]}
    try:
        validate_trajectory_outputs(bad_traj)
        raise AssertionError("Expected SimulationValidationError")
    except SimulationValidationError:
        pass


def test_parameter_without_source_note_flagged() -> None:
    cfg = load_simulation_config("config/simulation_models.yaml")
    assert audit_parameter_provenance(cfg["system_dynamics"]["parameters"]) == []
    assert audit_parameter_provenance(cfg["agent_race"]["parameters"]) == []

    incomplete_specs = {
        "good_param": {"value": 1.0, "source_note": "assumption", "author": "Mike"},
        "missing_note": {"value": 2.0, "author": "Mike"},
        "missing_author": {"value": 3.0, "source_note": "Epoch AI"},
    }
    flagged = audit_parameter_provenance(incomplete_specs)
    assert flagged == ["missing_author", "missing_note"]


def test_calibrated_and_uncalibrated_runs_labeled_differently(tmp_path: Path) -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        with db.transaction():
            db.execute(
                """
                INSERT OR IGNORE INTO source_registry (
                    source_id, display_name, access_class, reviewed
                ) VALUES ('src_sim', 'Sim Source', 'OPEN', 1)
                """
            )
            db.execute(
                """
                INSERT INTO indicators (
                    id, name, definition, unit, source_id, update_frequency,
                    direction_note, licence_note, active, status
                ) VALUES
                    ('training_compute_notable_models', 'Compute', 'FLOPs', 'log10_FLOPs', 'src_sim', 'quarterly', 'Up', 'CC-BY', 1, 'active'),
                    ('data_centre_electricity_demand', 'Power', 'TWh', 'TWh/year', 'src_sim', 'quarterly', 'Up', 'CC-BY', 1, 'active')
                """
            )
            # Adequate indicator with observations
            db.execute(
                """
                INSERT INTO indicator_adequacy (
                    id, indicator_id, n_observations, history_days, expected_interval_days, noise_level,
                    mdc_value, mdc_method, mdc_alpha, mdc_power, mdc_runs, mdc_seed, adequacy_status
                ) VALUES ('ad_1', 'training_compute_notable_models', 20, 1825, 90.0, 0.2, 0.3, 'bootstrap', 0.05, 0.8, 100, 42, 'adequate')
                """
            )
            # Insufficient indicator (must be skipped!)
            db.execute(
                """
                INSERT INTO indicator_adequacy (
                    id, indicator_id, n_observations, history_days, expected_interval_days, noise_level,
                    mdc_value, mdc_method, mdc_alpha, mdc_power, mdc_runs, mdc_seed, adequacy_status
                ) VALUES ('ad_2', 'data_centre_electricity_demand', 2, 180, 90.0, 1.0, 5.0, 'bootstrap', 0.05, 0.8, 100, 42, 'insufficient')
                """
            )
            for i in range(4):
                oid = str(uuid.uuid4())
                db.execute(
                    """
                    INSERT INTO indicator_observations (
                        id, indicator_id, observed_at, period_start, period_end,
                        value, source_url, fetched_at, content_hash
                    ) VALUES (?, 'training_compute_notable_models', ?, ?, ?, ?, 'https://x.org', '2026-01-01T00:00:00Z', ?)
                    """,
                    (
                        oid,
                        f"2025-0{i+1}-01",
                        f"2025-0{i+1}-01",
                        f"2025-0{i+1}-28",
                        25.5 + 0.1 * i,
                        f"h_{oid}",
                    ),
                )

        cfg = load_simulation_config("config/simulation_models.yaml")
        sd_params = extract_default_params(cfg["system_dynamics"]["parameters"])
        traj = run_system_dynamics(sd_params, seed=42)

        ind_repo = IndicatorRepository(db)
        comp_uncal = compare_trajectory_to_indicators(
            traj, ind_repo, calibrated=False, plot_dir=tmp_path
        )
        comp_cal = compare_trajectory_to_indicators(
            traj, ind_repo, calibrated=True, plot_dir=tmp_path
        )
        assert comp_uncal["calibration_label"] == "uncalibrated"
        assert comp_cal["calibration_label"] == "calibrated"
        assert len(comp_uncal["comparisons"]) == 1
        assert (
            comp_uncal["comparisons"][0]["indicator_id"]
            == "training_compute_notable_models"
        )
        assert comp_uncal["comparisons"][0]["n"] == 4
        assert Path(comp_uncal["comparisons"][0]["plot_path"]).exists()
        assert len(comp_uncal["skipped_inadequate"]) == 1
        assert (
            comp_uncal["skipped_inadequate"][0]["indicator_id"]
            == "data_centre_electricity_demand"
        )

        sim_repo = SimulationRepository(db)
        r_uncal = sim_repo.save_simulation_run(
            model_name="system_dynamics",
            model_version="sd_v1.0",
            config_hash=compute_config_hash(cfg),
            random_seed=42,
            parameters=sd_params,
            trajectory=traj,
            calibrated=False,
            indicator_comparison=comp_uncal,
        )
        r_cal = sim_repo.save_simulation_run(
            model_name="system_dynamics",
            model_version="sd_v1.0",
            config_hash=compute_config_hash(cfg),
            random_seed=42,
            parameters=sd_params,
            trajectory=traj,
            calibrated=True,
            indicator_comparison=comp_cal,
        )
        assert r_uncal["calibration_label"] == "uncalibrated"
        assert r_cal["calibration_label"] == "calibrated"
    finally:
        db.close()


def test_hypothesis_links_and_sensitivity_analysis() -> None:
    db = Database(":memory:")
    db.initialize()
    try:
        with db.transaction():
            db.execute(
                """
                INSERT INTO causal_hypotheses (
                    id, hypothesis_key, version, title, cause_type, cause_ref,
                    effect_type, effect_ref, direction, evidence_basis, author, status
                ) VALUES (
                    'hyp_sim_1', 'hyp_compute_cap', 1, 'Compute drives capability',
                    'parameter', 'compute_growth_rate_per_year', 'indicator', 'training_compute_notable_models',
                    'increases', 'literature', 'Mike', 'active'
                )
                """
            )
            db.execute(
                """
                INSERT INTO hypothesis_links (id, hypothesis_id, linked_type, linked_ref, note)
                VALUES ('hl_sim_1', 'hyp_sim_1', 'simulation_parameter', 'compute_growth_rate_per_year', 'Core scaling link')
                """
            )

        cfg = load_simulation_config("config/simulation_models.yaml")
        specs = cfg["system_dynamics"]["parameters"]
        base_p = extract_default_params(specs)

        sim_repo = SimulationRepository(db)
        links = sim_repo.get_simulation_parameter_links()
        linked, unlinked = audit_hypothesis_links(specs, links)
        assert "compute_growth_rate_per_year" in linked
        assert "compute_growth_rate_per_year" not in unlinked
        assert len(unlinked) == len(specs) - 1

        mapped = map_scenario_params_to_model_inputs(
            {
                "ai_capability_progression": {"horizon_years": 15},
                "technological_development": {
                    "compute_scaling": "exponential",
                    "algorithmic_efficiency_gain": 0.5,
                },
            },
            base_p,
            model_name="system_dynamics",
        )
        assert mapped["horizon_years"] == 15.0
        assert mapped["compute_growth_rate_per_year"] == 0.55

        oat = one_at_a_time_sensitivity(run_system_dynamics, base_p, specs, seed=42)
        assert oat["n_parameters"] > 0 and oat["n_runs"] > 1
        morris = morris_sensitivity(
            run_system_dynamics, base_p, specs, n_trajectories=4, seed=42
        )
        assert morris["n_trajectories"] == 4
        assert morris["rankings"][0]["n"] == 4
    finally:
        db.close()


def test_no_banned_terms_in_simulation_modules() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in (
        "config/simulation_models.yaml",
        "docs/SIMULATION_ASSUMPTIONS.md",
        "database/migrations/020_simulation_runs.sql",
        "database/repositories/simulation_repository.py",
        "simulation/__init__.py",
        "simulation/config_loader.py",
        "simulation/system_dynamics.py",
        "simulation/agent_race.py",
        "simulation/linking.py",
        "simulation/sensitivity.py",
    ):
        text = Path(cf).read_text(encoding="utf-8")
        assert not banned.search(text), f"Banned term found in {cf}"
