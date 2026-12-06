"""Tests for Session 6: causal hypothesis registry, influence delta import, and lagged association tests."""

from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from analysis.hypothesis_tests import run_hypothesis_association_test
from database.database import Database
from database.repositories.hypothesis_repository import (
    HypothesisImmutabilityError,
    HypothesisRepository,
    HypothesisValidationError,
)
from database.repositories.indicator_repository import IndicatorRepository
from interface import open_services
from interface.hypotheses_view import load_hypotheses_overview
from main import main as cli_main
from parameter_engine.evidence_generator import (
    _ALIGNMENT_DELTAS,
    EvidenceParameterGenerator,
)
from signal_intelligence.connectors.source_registry import SourceRegistry
from tools.import_influence_hypotheses import (
    extract_influence_model_assumptions,
    import_influence_hypotheses,
)


def _make_temp_db(tmp_path: Path) -> Database:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = Database(tmp_path / "hypotheses_test.db")
    db.migrate()
    SourceRegistry().sync_to_database(db)
    return db


def _seed_indicator(
    repo: IndicatorRepository,
    ind_id: str,
    values: list[float],
    *,
    start: date = date(2024, 1, 15),
) -> None:
    repo.register_indicator(
        indicator_id=ind_id,
        name=ind_id,
        definition=f"Synthetic {ind_id}",
        unit="units",
        source_id="arxiv",
        update_frequency="monthly",
        expected_next_update="2027-01-15",
        direction_note="Higher is larger.",
        licence_note="test",
    )
    for idx, val in enumerate(values):
        obs_dt = start + timedelta(days=idx * 30)
        repo.append_observation(
            indicator_id=ind_id,
            observed_at=obs_dt.isoformat(),
            period_start=obs_dt.replace(day=1).isoformat(),
            period_end=obs_dt.isoformat(),
            value=float(val),
            source_url="https://arxiv.org/",
        )


def test_import_creates_one_hypothesis_per_delta_and_leaves_deltas_unchanged(
    tmp_path: Path,
) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "import_test.db"
    db = Database(db_path)
    db.migrate()
    db.close()

    assumptions = extract_influence_model_assumptions()
    assert len(assumptions) == 22

    dry = import_influence_hypotheses(db_path, apply=False)
    assert dry["dry_run"] is True
    assert dry["to_insert"] == len(assumptions)
    assert dry["inserted"] == 0

    applied = import_influence_hypotheses(db_path, apply=True)
    assert applied["dry_run"] is False
    assert applied["inserted"] == len(assumptions)
    assert applied["backup_path"] is not None and Path(applied["backup_path"]).exists()

    # Idempotent second run
    second = import_influence_hypotheses(db_path, apply=True)
    assert second["inserted"] == 0

    db_chk = Database(db_path)
    repo = HypothesisRepository(db_chk)
    hyps = repo.list_hypotheses(latest_only=True)
    assert len(hyps) == len(assumptions)
    assert all(h["status"] == "proposed" for h in hyps)
    assert all(h["author"] == "unreviewed_import" for h in hyps)
    assert all(h["evidence_basis"] == "assumption" for h in hyps)
    assert all(
        len(h["links"]) == 1 and h["links"][0]["linked_type"] == "influence_delta"
        for h in hyps
    )
    db_chk.close()

    # Verify delta constant unchanged
    assert _ALIGNMENT_DELTAS[("alignment_and_control", "alignment_maturity")] == 0.14


def test_generation_byte_identical_before_and_after_migration_and_import(
    tmp_path: Path,
) -> None:
    sample_signals = [
        {
            "id": "s1",
            "title": "Alignment verification study",
            "classification": "alignment_safety",
            "relevance_score": 0.85,
            "confidence_score": 0.90,
        },
        {
            "id": "s2",
            "title": "Compute scaling report",
            "classification": "compute_hardware",
            "relevance_score": 0.80,
            "confidence_score": 0.85,
        },
    ]
    gen1 = EvidenceParameterGenerator()
    before_params = gen1.generate_parameters(random_seed=1001, signals=sample_signals)

    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "gen_invariance.db"
    db = Database(db_path)
    db.migrate()
    db.close()
    import_influence_hypotheses(db_path, apply=True)

    gen2 = EvidenceParameterGenerator()
    after_params = gen2.generate_parameters(random_seed=1001, signals=sample_signals)

    assert json.dumps(before_params, sort_keys=True) == json.dumps(
        after_params, sort_keys=True
    )


def test_active_hypothesis_requires_human_author_mechanism_and_rationale(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    repo = HypothesisRepository(db)

    bad_cases = [
        dict(
            author="unreviewed_import",
            mechanism="Valid mechanism text",
            rationale="Valid rationale text",
        ),
        dict(author="mike", mechanism="", rationale="Valid rationale text"),
        dict(author="mike", mechanism="Valid mechanism text", rationale=""),
    ]
    for idx, kw in enumerate(bad_cases):
        failed = False
        try:
            repo.create_hypothesis(
                hypothesis_key=f"bad_active_{idx}",
                title="Bad active test",
                cause_type="indicator",
                cause_ref="ind_a",
                effect_type="indicator",
                effect_ref="ind_b",
                direction="increases",
                evidence_basis="assumption",
                status="active",
                **kw,
            )
        except HypothesisValidationError:
            failed = True
        assert failed

    v1 = repo.create_hypothesis(
        hypothesis_key="good_hyp",
        title="Compute drives capability",
        cause_type="indicator",
        cause_ref="training_compute_notable_models",
        effect_type="indicator",
        effect_ref="benchmark_scores",
        direction="increases",
        evidence_basis="literature",
        author="unreviewed_import",
        status="proposed",
    )
    act_blocked = False
    try:
        repo.activate_hypothesis(
            v1["hypothesis_key"],
            author="unreviewed_import",
            mechanism="Some mech",
            rationale="Some rat",
        )
    except HypothesisValidationError:
        act_blocked = True
    assert act_blocked

    v2 = repo.activate_hypothesis(
        v1["hypothesis_key"],
        author="mike",
        mechanism="Higher pre-training FLOPs improve downstream benchmark performance.",
        rationale="Observed across scaling law studies.",
    )
    assert v2["version"] == 2
    assert v2["status"] == "active"
    assert v2["supersedes_id"] == v1["id"]
    db.close()


def test_hypothesis_versions_and_test_rows_are_append_only(tmp_path: Path) -> None:
    db = _make_temp_db(tmp_path)
    repo = HypothesisRepository(db)
    h = repo.create_hypothesis(
        hypothesis_key="imm_hyp",
        title="Immutable hypothesis test",
        cause_type="indicator",
        cause_ref="a",
        effect_type="indicator",
        effect_ref="b",
        direction="increases",
        evidence_basis="assumption",
        author="mike",
        status="proposed",
    )
    t = repo.record_test_result(
        hypothesis_id=h["id"],
        method="lagged_spearman_permutation",
        lag=1,
        n=20,
        statistic=0.5,
        interval_low=0.1,
        interval_high=0.8,
        p_value_raw=0.02,
        p_value_adjusted=0.04,
        null_model="permutation",
        adequacy_cause_status="adequate",
        adequacy_effect_status="adequate",
        result_label="consistent",
        notes="association, not causation",
    )

    for fn in (
        lambda: repo.update_hypothesis(h["id"], title="edited"),
        lambda: repo.delete_hypothesis(h["id"]),
        lambda: repo.update_test_result(t["id"], result_label="not_consistent"),
        lambda: repo.delete_test_result(t["id"]),
    ):
        blocked = False
        try:
            fn()
        except HypothesisImmutabilityError:
            blocked = True
        assert blocked

    for sql in (
        ("UPDATE causal_hypotheses SET title = 'edited' WHERE id = ?", (h["id"],)),
        ("DELETE FROM causal_hypotheses WHERE id = ?", (h["id"],)),
        (
            "UPDATE hypothesis_tests SET result_label = 'not_consistent' WHERE id = ?",
            (t["id"],),
        ),
        ("DELETE FROM hypothesis_tests WHERE id = ?", (t["id"],)),
    ):
        sql_blocked = False
        try:
            db.execute(*sql)
        except Exception as exc:
            if "append-only" in str(exc).lower() or isinstance(
                exc, sqlite3.DatabaseError
            ):
                sql_blocked = True
        assert sql_blocked
    db.close()


def test_association_test_refuses_inadequate_indicator_and_returns_insufficient_data(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    ind_repo = IndicatorRepository(db)
    hyp_repo = HypothesisRepository(db)

    _seed_indicator(ind_repo, "short_cause", [1.0, 2.0, 3.0, 4.0, 5.0])
    _seed_indicator(ind_repo, "short_effect", [2.0, 4.0, 6.0, 8.0, 10.0])

    h = hyp_repo.create_hypothesis(
        hypothesis_key="short_ind_hyp",
        title="Short cause -> short effect",
        cause_type="indicator",
        cause_ref="short_cause",
        effect_type="indicator",
        effect_ref="short_effect",
        direction="increases",
        evidence_basis="assumption",
        author="mike",
        status="active",
        mechanism="Test mechanism",
        rationale="Test rationale",
    )

    res = run_hypothesis_association_test(hyp_repo, ind_repo, h["hypothesis_key"])
    assert len(res) == 1
    assert res[0]["result_label"] == "insufficient_data"
    assert "association, not causation" in (res[0]["notes"] or "")
    db.close()


def test_association_test_shuffled_vs_planted_lagged_relationship(
    tmp_path: Path,
) -> None:
    db = _make_temp_db(tmp_path)
    ind_repo = IndicatorRepository(db)
    hyp_repo = HypothesisRepository(db)

    rng = np.random.default_rng(77)
    x_vals = [float(i) + float(rng.normal(0.0, 0.3)) for i in range(28)]
    # Planted lag=1 relationship: y[t+1] strongly follows x[t]
    y_planted = [0.0] + [
        2.0 * x_vals[i] + float(rng.normal(0.0, 0.4)) for i in range(27)
    ]
    # Independent shuffled series
    y_shuffled = list(rng.permutation(y_planted))

    _seed_indicator(ind_repo, "cause_adq", x_vals)
    _seed_indicator(ind_repo, "effect_planted", y_planted)
    _seed_indicator(ind_repo, "effect_shuffled", y_shuffled)

    h_planted = hyp_repo.create_hypothesis(
        hypothesis_key="planted_hyp",
        title="Planted lag-1 relationship",
        cause_type="indicator",
        cause_ref="cause_adq",
        effect_type="indicator",
        effect_ref="effect_planted",
        direction="increases",
        evidence_basis="empirical_association",
        author="mike",
        status="active",
        mechanism="Lagged mechanism",
        rationale="Synthetic test",
    )
    res_planted = run_hypothesis_association_test(
        hyp_repo,
        ind_repo,
        h_planted["hypothesis_key"],
        lags=(0, 1, 2),
        n_permutations=300,
        seed=42,
    )
    lag1 = next(r for r in res_planted if r["lag"] == 1)
    assert lag1["result_label"] == "consistent"
    assert lag1["p_value_adjusted"] <= 0.05
    assert "association, not causation" in (lag1["notes"] or "")

    h_shuf = hyp_repo.create_hypothesis(
        hypothesis_key="shuffled_hyp",
        title="Shuffled null relationship",
        cause_type="indicator",
        cause_ref="cause_adq",
        effect_type="indicator",
        effect_ref="effect_shuffled",
        direction="increases",
        evidence_basis="assumption",
        author="mike",
        status="active",
        mechanism="Null mechanism",
        rationale="Synthetic null",
    )
    res_shuf = run_hypothesis_association_test(
        hyp_repo,
        ind_repo,
        h_shuf["hypothesis_key"],
        lags=(0, 1, 2),
        n_permutations=300,
        seed=42,
    )
    assert all(r["result_label"] == "not_consistent" for r in res_shuf)
    db.close()


def test_migration_011_runs_on_copy_of_real_db_and_cli_hypotheses(
    tmp_path: Path, capsys
) -> None:
    real_db = Path("data/oasios.db")
    if real_db.exists():
        tmp_path.mkdir(parents=True, exist_ok=True)
        copy_db = tmp_path / "oasios_copy_011.db"
        shutil.copy2(real_db, copy_db)
        db = Database(copy_db)
        applied = db.migrate()
        assert (
            11 in applied
            or db.fetchone(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='causal_hypotheses'"
            )
            is not None
        )
        db.close()

        rc_add = cli_main(
            [
                "hypotheses",
                "add",
                "--key",
                "cli_h1",
                "--title",
                "CLI Hypothesis",
                "--cause-type",
                "indicator",
                "--cause-ref",
                "a",
                "--effect-type",
                "indicator",
                "--effect-ref",
                "b",
                "--direction",
                "increases",
                "--evidence-basis",
                "assumption",
                "--author",
                "mike",
                "--mechanism",
                "Test mechanism",
                "--rationale",
                "Test rationale",
                "--db-path",
                str(copy_db),
            ]
        )
        assert rc_add == 0
        capsys.readouterr()

        rc_act = cli_main(
            [
                "hypotheses",
                "activate",
                "cli_h1",
                "--author",
                "mike",
                "--db-path",
                str(copy_db),
            ]
        )
        assert rc_act == 0
        capsys.readouterr()

        rc_list = cli_main(
            ["hypotheses", "list", "--status", "active", "--db-path", str(copy_db)]
        )
        assert rc_list == 0
        listed = json.loads(capsys.readouterr().out)
        assert listed["count"] == 1

        ctx = open_services(db_path=str(copy_db), with_ollama=False)
        try:
            ov = load_hypotheses_overview(ctx)
            assert len(ov["unreviewed_deltas"]) == 22
        finally:
            ctx.close()
