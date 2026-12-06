"""Tests for Session 16: External forecast ingestion governance, matching, baselines, and priors."""

from __future__ import annotations

from datetime import date, timedelta

from database.database import Database, DatabaseError
from database.repositories.claim_repository import ClaimRepository
from database.repositories.external_forecast_repository import (
    ExternalForecastGovernanceError,
    ExternalForecastImmutabilityError,
    ExternalForecastRepository,
    ExternalForecastValidationError,
)
from forecasting.external_forecasts import (
    compare_external_priors,
    suggest_claim_matches,
)
from forecasting.scoring import score_claims


def _make_db() -> Database:
    db = Database(":memory:")
    db.initialize()
    return db


def _mark_reviewed_in_test_db(db: Database, source_id: str) -> None:
    with db.transaction():
        db.execute(
            """
            UPDATE source_registry
            SET reviewed = 1, review_date = '2026-12-06', reviewer = 'Mike', access_class = 'OPEN'
            WHERE source_id = ?
            """,
            (source_id,),
        )


def test_unreviewed_and_excluded_sources_cannot_be_collected() -> None:
    db = _make_db()
    try:
        repo = ExternalForecastRepository(db)
        # All new external sources start unreviewed; Metaculus is EXCLUDED
        for sid in ("manifold", "polymarket", "gjopen", "infer", "metaculus"):
            try:
                repo.ingest_external_forecast(
                    source_id=sid,
                    question_text="Will frontier model score >= 80% on SWE-bench?",
                    probability=0.45,
                    as_of="2026-12-06",
                    url="https://example.org/q/1",
                    licence_note="Test licence",
                )
                raise AssertionError(
                    f"Expected ExternalForecastGovernanceError for {sid}"
                )
            except ExternalForecastGovernanceError:
                pass
    finally:
        db.close()


def test_forecast_cannot_be_linked_without_match_quality_or_human_reviewer() -> None:
    db = _make_db()
    try:
        _mark_reviewed_in_test_db(db, "gjopen")
        ef_repo = ExternalForecastRepository(db)
        c_repo = ClaimRepository(db)

        claim = c_repo.create_claim(
            title="SWE-bench Verified >= 80% by 2027",
            indicator="SWE-bench Verified top score",
            threshold_value=80.0,
            threshold_unit="percent",
            threshold_direction=">=",
            resolution_date=(date.today() + timedelta(days=30)).isoformat(),
            resolution_source="https://www.swebench.com/",
            predicted_outcome="occurred",
            predicted_probability=0.6,
            baseline_method="base_rate",
        )

        # Direct link without match_quality fails
        try:
            ef_repo.ingest_external_forecast(
                source_id="gjopen",
                question_text="SWE-bench Verified >= 80%",
                probability=0.4,
                as_of="2026-12-06",
                url="https://www.gjopen.com/questions/1",
                licence_note="Public research licence",
                matched_claim_id=claim["id"],
                match_quality=None,
            )
            raise AssertionError("Expected ExternalForecastValidationError")
        except ExternalForecastValidationError:
            pass

        ef = ef_repo.ingest_external_forecast(
            source_id="gjopen",
            question_text="SWE-bench Verified >= 80%",
            probability=0.4,
            as_of="2026-12-06",
            url="https://www.gjopen.com/questions/1",
            licence_note="Public research licence",
        )

        # Missing/invalid match_quality fails
        for bad_mq in ("", "fuzzy"):
            try:
                ef_repo.link_to_claim(
                    external_forecast_id=ef["id"],
                    claim_id=claim["id"],
                    match_quality=bad_mq,
                    matched_by="Mike",
                )
                raise AssertionError("Expected ExternalForecastValidationError")
            except ExternalForecastValidationError:
                pass

        # Non-human auto-matching fails
        for bad_matcher in ("", "llm", "auto"):
            try:
                ef_repo.link_to_claim(
                    external_forecast_id=ef["id"],
                    claim_id=claim["id"],
                    match_quality="exact",
                    matched_by=bad_matcher,
                )
                raise AssertionError("Expected ExternalForecastValidationError")
            except ExternalForecastValidationError:
                pass
    finally:
        db.close()


def test_external_probabilities_never_treated_as_observed_outcome() -> None:
    db = _make_db()
    try:
        _mark_reviewed_in_test_db(db, "gjopen")
        repo = ExternalForecastRepository(db)
        try:
            repo.ingest_external_forecast(
                source_id="gjopen",
                question_text="External prior test",
                probability=0.5,
                as_of="2026-12-06",
                url="https://www.gjopen.com/questions/2",
                licence_note="Public",
                assessed_by="observed_outcome",
            )
            raise AssertionError("Expected ExternalForecastValidationError")
        except ExternalForecastValidationError:
            pass

        # Raw SQL CHECK constraint prevents observed_outcome
        try:
            db.execute(
                """
                INSERT INTO external_forecasts (
                    id, source_id, question_text, probability, as_of, url, licence_note, assessed_by
                ) VALUES ('ef-bad', 'gjopen', 'Test', 0.5, '2026-12-06', 'https://x.org', 'Open', 'observed_outcome')
                """
            )
            raise AssertionError("Expected DatabaseError")
        except DatabaseError:
            pass

        ef = repo.ingest_external_forecast(
            source_id="gjopen",
            question_text="Immutable external forecast",
            probability=0.3,
            as_of="2026-12-06",
            url="https://www.gjopen.com/questions/3",
            licence_note="Public",
        )
        assert ef["assessed_by"] == "external_forecast"
        try:
            repo.update_external_forecast(ef["id"], probability=0.9)
            raise AssertionError("Expected ExternalForecastImmutabilityError")
        except ExternalForecastImmutabilityError:
            pass
    finally:
        db.close()


def test_reviewed_source_ingested_matched_and_scored_as_baseline_and_prior() -> None:
    db = _make_db()
    try:
        _mark_reviewed_in_test_db(db, "gjopen")
        ef_repo = ExternalForecastRepository(db)
        c_repo = ClaimRepository(db)

        claim = c_repo.create_claim(
            title="SWE-bench Verified top score reaches 80%",
            indicator="SWE-bench Verified",
            threshold_value=80.0,
            threshold_unit="percent",
            threshold_direction=">=",
            resolution_date=(date.today() + timedelta(days=30)).isoformat(),
            resolution_source="https://www.swebench.com/",
            predicted_outcome="occurred",
            predicted_probability=0.7,
            baseline_method="base_rate",
            baseline_value=0.5,
            archetype="Accelerated Singularity",
        )
        c_repo.resolve_claim(
            claim_id=claim["id"],
            outcome="occurred",
            source_url="https://www.swebench.com/",
            recorded_by="Mike",
        )

        ef = ef_repo.ingest_external_forecast(
            source_id="gjopen",
            question_text="Will SWE-bench Verified top score reach 80%?",
            probability=0.35,
            as_of="2026-12-06",
            url="https://www.gjopen.com/questions/10",
            licence_note="CC-BY",
            archetype="Accelerated Singularity",
        )

        suggestions = suggest_claim_matches(ef, c_repo.list_claims(status="all"))
        assert len(suggestions) == 1
        assert suggestions[0]["claim_id"] == claim["id"]
        assert suggestions[0]["requires_human_review"] is True

        ef_repo.link_to_claim(
            external_forecast_id=ef["id"],
            claim_id=claim["id"],
            match_quality="exact",
            matched_by="Mike",
        )

        matched = ef_repo.get_matched_external_probabilities()
        ext_probs = {k: float(v["probability"]) for k, v in matched.items()}
        scored = score_claims(
            c_repo.list_claims(status="all"),
            min_resolved_for_curve=20,
            external_probabilities=ext_probs,
        )
        assert "external_forecast" in scored["overall"]["baselines"]
        assert scored["overall"]["external_coverage_n"] == 1
        # External prior=0.35, outcome=1 -> BS = 0.65^2 = 0.4225
        assert (
            abs(
                scored["overall"]["baselines"]["external_forecast"]["brier_score"]
                - 0.4225
            )
            < 1e-6
        )

        priors = compare_external_priors(
            ef_repo.list_external_forecasts(),
            {"Accelerated Singularity": 0.70},
        )
        assert len(priors) == 1
        assert priors[0]["difference"] == 0.35
        assert priors[0]["assessed_by"] == "external_forecast"
    finally:
        db.close()
