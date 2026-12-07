"""Tests for Session 23: setup checklist, governance audit, collection controls, claims import, and safeguards."""

from __future__ import annotations

import inspect
import json
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from database.repositories.claim_repository import ClaimImmutabilityError
from interface import (
    claims_view,
    governance_view,
    indicators_view,
    open_services,
    safeguards,
    setup_view,
    triggers_view,
)
from signal_intelligence.connectors.source_registry import SourceAccessError

ROOT = Path(__file__).resolve().parents[1]


def _copy_registry_files(tmp_path: Path) -> tuple[Path, Path]:
    j_path = tmp_path / "source_registry.json"
    y_path = tmp_path / "sources.yaml"
    shutil.copy2(ROOT / "config" / "source_registry.json", j_path)
    shutil.copy2(ROOT / "config" / "sources.yaml", y_path)
    return j_path, y_path


def test_governance_requires_terms_url_and_warns_on_contradictory_license(
    tmp_path: Path,
):
    j_path, y_path = _copy_registry_files(tmp_path)
    # Strip terms_url from a source in temp copy to test missing terms_url
    data = json.loads(j_path.read_text(encoding="utf-8"))
    data["sources"]["arxiv"]["terms_url"] = ""
    j_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    ctx = open_services(db_path=tmp_path / "gov_test.db", with_ollama=False)
    try:
        # Missing terms_url fails
        with pytest.raises(ValueError, match="terms_url"):
            governance_view.submit_human_source_review(
                ctx,
                "arxiv",
                reviewer_name="Alice",
                access_class="OPEN",
                tos_checked=True,
                scope_checked=True,
                rate_checked=True,
                terms_url="",
                license="CC-BY-4.0",
                rate_limit_seconds=3.0,
                notes="Checked.",
                json_path=j_path,
                yaml_path=y_path,
            )

        # Non-http terms_url fails
        with pytest.raises(ValueError, match="http"):
            governance_view.submit_human_source_review(
                ctx,
                "arxiv",
                reviewer_name="Alice",
                access_class="OPEN",
                tos_checked=True,
                scope_checked=True,
                rate_checked=True,
                terms_url="ftp://example.com/terms",
                license="CC-BY-4.0",
                rate_limit_seconds=3.0,
                notes="Checked.",
                json_path=j_path,
                yaml_path=y_path,
            )

        # Missing notes fails
        with pytest.raises(ValueError, match="notes"):
            governance_view.submit_human_source_review(
                ctx,
                "arxiv",
                reviewer_name="Alice",
                access_class="OPEN",
                tos_checked=True,
                scope_checked=True,
                rate_checked=True,
                terms_url="https://info.arxiv.org/help/api/tou.html",
                license="CC-BY-4.0",
                rate_limit_seconds=3.0,
                notes="",
                json_path=j_path,
                yaml_path=y_path,
            )

        # Contradictory license + OPEN produces a warning
        for lic in (
            "Conditional-Terms-Review",
            "Non-Commercial-API",
            "Terms-Review-Only",
        ):
            warn = governance_view.check_license_access_warning("OPEN", lic)
            assert warn is not None
            assert "OPEN" in warn

        saved = governance_view.submit_human_source_review(
            ctx,
            "arxiv",
            reviewer_name="Alice",
            access_class="OPEN",
            tos_checked=True,
            scope_checked=True,
            rate_checked=True,
            terms_url="https://info.arxiv.org/help/api/tou.html",
            license="Conditional-Non-Commercial",
            rate_limit_seconds=3.0,
            notes="Verified terms.",
            json_path=j_path,
            yaml_path=y_path,
        )
        assert saved["reviewed"] is True
        assert len(saved["warnings"]) == 1
        assert "OPEN" in saved["warnings"][0]

        # 6-month stale review flag
        today = date(2026, 12, 7)
        assert governance_view.is_review_stale("2026-05-01", as_of=today) is True
        assert governance_view.is_review_stale("2026-11-01", as_of=today) is False
    finally:
        ctx.close()


def test_audit_panel_lists_exact_sources_with_missing_evidence_in_fixture_db(
    tmp_path: Path,
):
    db_path = tmp_path / "fixture_audit.db"
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        with ctx.database.transaction():
            # 1. Clean reviewed source (should NOT appear in audit)
            ctx.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "clean_open",
                    "Clean Open",
                    "OPEN",
                    1,
                    "2026-12-01",
                    "Alice",
                    "CC0",
                    "Clean",
                    "https://example.org/tos",
                    1,
                    0,
                    1.0,
                    "Verified CC0.",
                ),
            )
            # 2. Reviewed source missing terms_url
            ctx.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "missing_url",
                    "Missing URL",
                    "OPEN",
                    1,
                    "2026-12-01",
                    "Alice",
                    "CC0",
                    "Missing",
                    "",
                    1,
                    0,
                    1.0,
                    "Has notes.",
                ),
            )
            # 3. Reviewed source with empty notes
            ctx.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "empty_notes",
                    "Empty Notes",
                    "OPEN",
                    1,
                    "2026-12-01",
                    "Alice",
                    "CC0",
                    "Empty",
                    "https://example.org/tos",
                    1,
                    0,
                    1.0,
                    "",
                ),
            )
            # 4. Reviewed source with contradictory OPEN + Non-Commercial license
            ctx.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "conflict_lic",
                    "Conflict Lic",
                    "OPEN",
                    1,
                    "2026-12-01",
                    "Alice",
                    "Non-Commercial-API",
                    "Conflict",
                    "https://example.org/tos",
                    1,
                    0,
                    1.0,
                    "Reviewed.",
                ),
            )
            # 5. Unreviewed source missing everything (should NOT appear in reviewed audit)
            ctx.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "unrev_src",
                    "Unreviewed",
                    "CONDITIONAL",
                    0,
                    None,
                    None,
                    "Conditional-Terms-Review",
                    "Unrev",
                    None,
                    0,
                    0,
                    1.0,
                    None,
                ),
            )

        audit = governance_view.build_registry_audit_rows(ctx)
        ids = [r["source_id"] for r in audit]
        assert ids == ["conflict_lic", "empty_notes", "missing_url"]
        by_id = {r["source_id"]: r for r in audit}
        assert "contradictory_license_access_class" in by_id["conflict_lic"]["issues"]
        assert "empty_notes" in by_id["empty_notes"]["issues"]
        assert "missing_terms_url" in by_id["missing_url"]["issues"]

        csv_text = governance_view.audit_rows_to_csv(audit)
        assert "conflict_lic" in csv_text
        assert "missing_url" in csv_text
        assert "clean_open" not in csv_text
    finally:
        ctx.close()


def test_collection_control_refuses_unreviewed_and_excluded_and_has_no_allow_unreviewed(
    tmp_path: Path,
):
    gov_text = (ROOT / "interface" / "governance_view.py").read_text(encoding="utf-8")
    assert "allow_unreviewed" not in gov_text
    sig = inspect.signature(governance_view.run_all_reviewed_collection)
    assert "allow_unreviewed" not in sig.parameters

    from signal_intelligence.connectors.source_registry import SourceRegistry

    j_path, _ = _copy_registry_files(tmp_path)
    data = json.loads(j_path.read_text(encoding="utf-8"))
    data["sources"]["github"]["reviewed"] = False
    data["sources"]["github"]["review_date"] = None
    data["sources"]["github"]["reviewer"] = None
    data["sources"]["excluded_test"] = {
        "display_name": "Excluded Test",
        "wave": 0,
        "access_class": "EXCLUDED",
        "reviewed": True,
        "review_date": "2026-12-01",
        "reviewer": "Alice",
        "license": "Proprietary",
        "attribution": "None",
        "metadata_allowed": False,
        "full_text_allowed": False,
        "evidence_type": "commentary",
        "credibility_score": 0.5,
        "rate_limit_seconds": 1.0,
    }
    j_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    test_reg = SourceRegistry(registry_path=j_path)

    ctx = open_services(db_path=tmp_path / "col_ctrl.db", with_ollama=False)
    try:
        # Unreviewed source refused
        with pytest.raises(SourceAccessError):
            governance_view.run_all_reviewed_collection(
                ctx,
                acting_person="Alice",
                confirmed=True,
                sources=["github"],
                registry=test_reg,
            )
        # Excluded source refused
        with pytest.raises(SourceAccessError):
            governance_view.run_all_reviewed_collection(
                ctx,
                acting_person="Alice",
                confirmed=True,
                sources=["excluded_test"],
                registry=test_reg,
            )

        # Stale banner after > 8 days without a run
        now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        stale_ts = (now - timedelta(days=10)).isoformat().replace("+00:00", "Z")
        ctx.collection.record_collection_run(
            source_id="arxiv",
            started_at=stale_ts,
            ended_at=stale_ts,
            items_fetched=5,
            items_kept=5,
        )
        ctrl_stale = governance_view.load_collection_control_status(ctx, as_of=now)
        assert ctrl_stale["overall_days_since_last_run"] == 10
        assert ctrl_stale["stale_banner"] is True

        fresh_ts = (now - timedelta(days=2)).isoformat().replace("+00:00", "Z")
        ctx.collection.record_collection_run(
            source_id="arxiv",
            started_at=fresh_ts,
            ended_at=fresh_ts,
            items_fetched=3,
            items_kept=3,
        )
        ctrl_fresh = governance_view.load_collection_control_status(ctx, as_of=now)
        assert ctrl_fresh["overall_days_since_last_run"] == 2
        assert ctrl_fresh["stale_banner"] is False

        cmds = governance_view.build_scheduler_commands(ROOT)
        assert "main.py collect --all-reviewed" in cmds["cron"]
        assert "schtasks /Create" in cmds["windows_task_scheduler"]
        assert str(ROOT) in cmds["cron"]
    finally:
        ctx.close()


def test_setup_checklist_statuses_across_stages(tmp_path: Path):
    j_path, _ = _copy_registry_files(tmp_path)
    # Set all sources unreviewed in temp registry for stage 1 ("not started")
    data = json.loads(j_path.read_text(encoding="utf-8"))
    for entry in data["sources"].values():
        entry["reviewed"] = False
        entry["review_date"] = None
        entry["reviewer"] = None
    j_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    # Stage 1: Empty DB -> everything "not started"
    ctx = open_services(db_path=tmp_path / "stage1.db", with_ollama=False)
    try:
        c1 = setup_view.load_setup_checklist(ctx, json_path=j_path)
        by_key1 = {i["key"]: i for i in c1["items"]}
        assert by_key1["reviewed_sources"]["status"] == "not started"
        assert by_key1["collection_runs"]["status"] == "not started"
        assert by_key1["snapshots"]["status"] == "not started"
        assert by_key1["indicators"]["status"] == "not started"
        assert by_key1["claims"]["status"] == "not started"
        assert by_key1["hypotheses"]["status"] == "not started"
        assert by_key1["signposts"]["status"] == "not started"
        assert by_key1["open_alerts"]["status"] == "not started"
        for item in c1["items"]:
            assert item["target_page"]
    finally:
        ctx.close()

    # Stage 2: Partial / in-progress DB
    ctx2 = open_services(db_path=tmp_path / "stage2.db", with_ollama=False)
    try:
        now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        # 1 reviewed source missing evidence -> in progress
        with ctx2.database.transaction():
            ctx2.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES ('arxiv', 'arXiv', 'OPEN', 1, '2026-12-01', 'Alice', 'CC0', 'arXiv', '', 1, 0, 3.0, '')
                """
            )
        # Old collection run (> 8 days) + 1 open alert -> both in progress
        old_ts = (now - timedelta(days=12)).isoformat().replace("+00:00", "Z")
        ctx2.collection.record_collection_run(
            source_id="arxiv", started_at=old_ts, ended_at=old_ts, items_kept=2
        )
        ctx2.collection.create_alert(
            source_id="arxiv", alert_type="coverage_anomaly", message="Drop alert"
        )
        # Open claim (0 resolved) -> in progress
        ctx2.claims.create_claim(
            title="Test claim open",
            indicator="Test indicator",
            threshold_value=10.0,
            threshold_unit="%",
            threshold_direction=">=",
            resolution_date=(now.date() + timedelta(days=30)).isoformat(),
            resolution_source="https://example.org",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            baseline_value=0.5,
            assessed_by="human_expert",
            created_by="Alice",
            as_of_date=now.date(),
        )
        # Proposed hypothesis -> in progress
        ctx2.hypotheses.create_hypothesis(
            hypothesis_key="hyp-1",
            title="Test hypothesis for setup checklist",
            cause_type="indicator",
            cause_ref="ind-1",
            effect_type="indicator",
            effect_ref="ind-2",
            direction="increases",
            evidence_basis="empirical_association",
            author="Alice",
            status="proposed",
        )
        # Signpost without status -> in progress
        ctx2.signposts.create_signpost(
            signpost_key="sp-1",
            archetype_id="arch-1",
            indicator_id="ind-1",
            direction="supports",
            threshold_operator=">=",
            threshold_value=10.0,
            defined_by="Alice",
            rationale="Test rationale",
        )
        # Indicator with 1 observation, no adequacy -> in progress
        ctx2.indicators.register_indicator(
            indicator_id="ind-1",
            name="Ind 1",
            definition="Def",
            unit="%",
            source_id="arxiv",
            update_frequency="weekly",
            expected_next_update="2026-12-14",
            direction_note="up",
            licence_note="CC0",
        )
        ctx2.indicators.append_observation(
            indicator_id="ind-1",
            observed_at="2026-12-01",
            period_start="2026-11-24",
            period_end="2026-12-01",
            value=1.5,
            source_url="https://example.org",
        )

        c2 = setup_view.load_setup_checklist(ctx2, as_of=now)
        by_key2 = {i["key"]: i for i in c2["items"]}
        assert by_key2["reviewed_sources"]["status"] == "in progress"
        assert by_key2["collection_runs"]["status"] == "in progress"
        assert by_key2["open_alerts"]["status"] == "in progress"
        assert by_key2["claims"]["status"] == "in progress"
        assert by_key2["hypotheses"]["status"] == "in progress"
        assert by_key2["signposts"]["status"] == "in progress"
        assert by_key2["indicators"]["status"] == "in progress"
        assert by_key2["snapshots"]["status"] == "not started"
    finally:
        ctx2.close()

    # Stage 3: Complete ("done") DB
    ctx3 = open_services(db_path=tmp_path / "stage3.db", with_ollama=False)
    try:
        now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        with ctx3.database.transaction():
            ctx3.database.execute(
                """
                INSERT INTO source_registry (
                    source_id, display_name, access_class, reviewed, review_date,
                    reviewer, license, attribution, terms_url, metadata_allowed,
                    full_text_allowed, rate_limit_seconds, notes
                ) VALUES ('arxiv', 'arXiv', 'OPEN', 1, '2026-12-01', 'Alice', 'arXiv-API-Terms', 'arXiv', 'https://info.arxiv.org/help/api/tou.html', 1, 0, 3.0, 'Verified')
                """
            )
        recent_ts = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
        ctx3.collection.record_collection_run(
            source_id="arxiv", started_at=recent_ts, ended_at=recent_ts, items_kept=5
        )
        ctx3.snapshots.create_snapshot(label="frozen-1")
        claim = ctx3.claims.create_claim(
            title="Test claim resolved",
            indicator="Test indicator",
            threshold_value=10.0,
            threshold_unit="%",
            threshold_direction=">=",
            resolution_date=(now.date() + timedelta(days=30)).isoformat(),
            resolution_source="https://example.org",
            predicted_outcome="occurred",
            baseline_method="base_rate",
            baseline_value=0.5,
            assessed_by="human_expert",
            created_by="Alice",
            as_of_date=now.date(),
        )
        ctx3.claims.resolve_claim(
            claim_id=claim["id"],
            outcome="occurred",
            source_url="https://example.org/res",
            recorded_by="Alice",
        )
        hyp = ctx3.hypotheses.create_hypothesis(
            hypothesis_key="hyp-done",
            title="Active hypothesis for setup checklist",
            cause_type="indicator",
            cause_ref="ind-done",
            effect_type="indicator",
            effect_ref="ind-done",
            direction="increases",
            evidence_basis="empirical_association",
            author="Alice",
            status="proposed",
        )
        ctx3.hypotheses.activate_hypothesis(
            hyp["id"],
            mechanism="Empirical feedback loop",
            rationale="Evidence threshold met",
            author="Alice",
        )
        sp_done = ctx3.signposts.create_signpost(
            signpost_key="sp-done",
            archetype_id="arch-1",
            indicator_id="ind-done",
            direction="supports",
            threshold_operator=">=",
            threshold_value=10.0,
            defined_by="Alice",
            rationale="Rationale",
        )
        ctx3.signposts.record_status(
            {
                "signpost_id": sp_done["id"],
                "status": "triggered",
                "observed_value": 12.0,
                "assessed_by": "human_expert",
                "notes": "Observed",
            }
        )
        ctx3.indicators.register_indicator(
            indicator_id="ind-done",
            name="Ind Done",
            definition="Def",
            unit="%",
            source_id="arxiv",
            update_frequency="weekly",
            expected_next_update="2026-12-14",
            direction_note="up",
            licence_note="CC0",
        )
        ctx3.indicators.append_observation(
            indicator_id="ind-done",
            observed_at="2026-12-01",
            period_start="2026-11-24",
            period_end="2026-12-01",
            value=2.0,
            source_url="https://example.org",
        )
        ctx3.indicators.record_adequacy_evaluation(
            {
                "indicator_id": "ind-done",
                "n_observations": 1,
                "n_realtime": 1,
                "n_backfilled": 0,
                "history_days": 30,
                "expected_interval_days": 7.0,
                "mdc_method": "bootstrap",
                "mdc_alpha": 0.05,
                "mdc_power": 0.8,
                "mdc_runs": 100,
                "mdc_seed": 200,
                "missing_rate": 0.0,
                "revision_rate": 0.0,
                "noise_level": 0.1,
                "mdc_value": 0.5,
                "mdc_unit": "%",
                "mdc_per": "month",
                "adequacy_status": "adequate",
                "reasons": [],
            }
        )

        c3 = setup_view.load_setup_checklist(ctx3, as_of=now)
        for item in c3["items"]:
            assert item["status"] == "done", f"{item['key']} was {item['status']}"
    finally:
        ctx3.close()


def test_claims_import_dry_run_and_validation_and_immutability(tmp_path: Path):
    today = date(2026, 12, 7)
    future = (today + timedelta(days=30)).isoformat()
    too_soon = (today + timedelta(days=2)).isoformat()

    csv_content = (
        "title,indicator,threshold_value,threshold_unit,threshold_direction,"
        "resolution_date,resolution_source,predicted_outcome,predicted_probability,"
        "baseline_method,baseline_value,assessed_by\n"
        f"Valid MMLU claim,MMLU-Pro open top score,85.0,%,>=,{future},"
        "https://example.org/mmlu,occurred,0.65,base_rate,0.4,human_expert\n"
        f"TBD,AI progress,abc,,??,{too_soon},na,tbd,1.5,invalid_method,,unknown_actor\n"
    )

    # Dry-run writes nothing
    preview = claims_view.preview_claims_import(
        csv_content, "claims.csv", as_of_date=today
    )
    assert preview["dry_run"] is True
    assert preview["total_rows"] == 2
    assert preview["valid_count"] == 1
    assert preview["invalid_count"] == 1
    assert preview["created_count"] == 0
    bad_row = preview["row_results"][1]
    assert bad_row["valid"] is False
    assert len(bad_row["errors"]) >= 5

    # Commit via repository
    ctx = open_services(db_path=tmp_path / "claims_imp.db", with_ollama=False)
    try:
        res = claims_view.commit_claims_import(
            ctx,
            csv_content,
            "claims.csv",
            acting_person="Alice",
            confirmed=True,
            as_of_date=today,
        )
        assert res["created_count"] == 1
        assert res["invalid_count"] == 1
        assert ctx.claims.get_claim_counts(as_of_date=today)["total"] == 1

        # YAML import also works in dry-run without writing
        yaml_content = (
            f"- title: Second valid YAML claim\n"
            f"  indicator: Epoch AI compute FLOPs\n"
            f"  threshold_value: 1e26\n"
            f"  threshold_unit: FLOPs\n"
            f"  threshold_direction: '>='\n"
            f"  resolution_date: '{future}'\n"
            f"  resolution_source: https://epoch.ai/data\n"
            f"  predicted_outcome: occurred\n"
            f"  baseline_method: last_value\n"
            f"  baseline_value: 5e25\n"
            f"  assessed_by: human_expert\n"
        )
        y_prev = claims_view.preview_claims_import(
            yaml_content, "claims.yaml", as_of_date=today
        )
        assert y_prev["valid_count"] == 1
        assert ctx.claims.get_claim_counts(as_of_date=today)["total"] == 1

        # Claims and resolutions cannot be edited or deleted
        cid = res["created_claims"][0]["id"]
        with pytest.raises(ClaimImmutabilityError):
            ctx.claims.update_claim(cid, title="Mutated")
        with pytest.raises(ClaimImmutabilityError):
            ctx.claims.delete_claim(cid)
        r_row = claims_view.resolve_claim_from_view(
            ctx,
            claim_id=cid,
            outcome="occurred",
            source_url="https://example.org/obs",
            recorded_by="Alice",
            confirmed=True,
        )
        with pytest.raises(ClaimImmutabilityError):
            ctx.claims.update_resolution(r_row["id"], outcome="did_not_occur")
        with pytest.raises(ClaimImmutabilityError):
            ctx.claims.delete_resolution(r_row["id"])
    finally:
        ctx.close()

    # Check claims_view has no edit/delete buttons
    cv_text = (ROOT / "interface" / "claims_view.py").read_text(encoding="utf-8")
    assert "update_claim" not in cv_text
    assert "delete_claim" not in cv_text
    assert "update_resolution" not in cv_text
    assert "delete_resolution" not in cv_text


def test_safeguards_demo_db_lock_and_confirmation_and_smoke_renders(
    tmp_path: Path, monkeypatch
):
    demo_path = tmp_path / "oasios_demo.db"
    assert safeguards.is_demo_db(demo_path) is True
    with pytest.raises(PermissionError):
        safeguards.assert_writable_db(demo_path)

    ctx_demo = open_services(db_path=demo_path, with_ollama=False)
    try:
        with pytest.raises(PermissionError):
            governance_view.submit_human_source_review(
                ctx_demo,
                "arxiv",
                reviewer_name="Alice",
                access_class="OPEN",
                tos_checked=True,
                scope_checked=True,
                rate_checked=True,
            )
        with pytest.raises(PermissionError):
            governance_view.run_all_reviewed_collection(
                ctx_demo, acting_person="Alice", confirmed=True
            )
        with pytest.raises(PermissionError):
            claims_view.register_claim_from_view(
                ctx_demo,
                title="Demo claim",
                indicator="Demo ind",
                threshold_value="10",
                threshold_unit="%",
                threshold_direction=">=",
                resolution_date="2027-06-01",
                resolution_source="https://example.org",
                predicted_outcome="occurred",
                predicted_probability="0.5",
                baseline_method="base_rate",
                baseline_value="0.5",
                assessed_by="human_expert",
                acting_person="Alice",
                confirmed=True,
            )
    finally:
        ctx_demo.close()

    # Smoke render of views with mocked streamlit
    ctx = open_services(db_path=tmp_path / "smoke.db", with_ollama=False)
    try:
        fake_st = MagicMock()
        fake_st.columns.side_effect = lambda n: [MagicMock() for _ in range(n)]
        fake_st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
        fake_st.selectbox.side_effect = lambda label, options, **kw: (
            options[0] if options else None
        )
        fake_st.text_input.return_value = ""
        fake_st.text_area.return_value = ""
        fake_st.checkbox.return_value = False
        fake_st.button.return_value = False
        fake_st.file_uploader.return_value = None
        monkeypatch.setitem(sys.modules, "streamlit", fake_st)

        setup_view.render(ctx)
        governance_view.render(ctx)
        claims_view.render(ctx)
        indicators_view.render(ctx)
        triggers_view.render(ctx)
        assert fake_st.header.call_count >= 5
    finally:
        ctx.close()


def test_views_contain_no_sql():
    view_files = [
        ROOT / "interface" / "governance_view.py",
        ROOT / "interface" / "setup_view.py",
        ROOT / "interface" / "claims_view.py",
        ROOT / "interface" / "indicators_view.py",
        ROOT / "interface" / "triggers_view.py",
        ROOT / "interface" / "dashboard.py",
        ROOT / "interface" / "safeguards.py",
        ROOT / "interface" / "multi_asi_view.py",
    ]
    sql_markers = (
        "SELECT ",
        "INSERT INTO",
        "UPDATE ",
        "DELETE FROM",
        "CREATE TABLE",
        "DROP TABLE",
        "ALTER TABLE",
        ".database.execute",
        ".database.fetchall",
        ".database.fetchone",
    )
    for vf in view_files:
        text = vf.read_text(encoding="utf-8")
        for marker in sql_markers:
            assert marker not in text, f"Found {marker!r} in {vf.name}"
