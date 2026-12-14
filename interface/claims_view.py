"""Streamlit view for OASIOS short-horizon forecast claims (open, due, resolved)."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from analysis.chart_builders import (
    build_claims_reliability_diagram,
    build_claims_skill_scores_chart,
)
from forecasting.claim_import import import_claims_records, parse_claims_upload
from interface import ServiceContext
from interface.chart_renderer import render_chart_result
from interface.safeguards import (
    assert_writable_db,
    is_demo_db,
    require_acting_person,
    require_confirmation,
)
from interface.ui_guides import render_page_guide

_SCI_CARET_RE = re.compile(
    r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))[x×*]10\^([+-]?\d+)$",
    re.IGNORECASE,
)


def parse_numeric_input(
    raw: str | float | int | None, *, field_name: str = "value"
) -> float:
    """Normalise UI numeric input (commas, spaces, 1e26, 1x10^26, 1×10^26, large ints) to a finite float."""
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"Numeric {field_name} is required.")
    if isinstance(raw, (int, float)):
        val = float(raw)
        if not math.isfinite(val):
            raise ValueError(f"{field_name} must be finite.")
        return val

    cleaned = str(raw).replace(",", "").replace(" ", "").strip()
    if not cleaned:
        raise ValueError(f"Numeric {field_name} is required.")

    match = _SCI_CARET_RE.match(cleaned)
    if match:
        cleaned = f"{match.group(1)}e{match.group(2)}"

    try:
        val = float(cleaned)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field_name} must be numeric.") from exc

    if not math.isfinite(val):
        raise ValueError(f"{field_name} must be finite.")
    return val


def suggest_claim_title(
    description: str, direction: str, threshold: str, unit: str, res_date: str
) -> str:
    """Build a concise suggested claim title from structured fields without inventing defaults."""
    parts = [
        p.strip() for p in (description, direction, threshold, unit) if p and p.strip()
    ]
    if not parts:
        return ""
    base = " ".join(parts)
    if res_date and res_date.strip():
        return f"{base} by {res_date.strip()}"
    return base


def _lookup_latest_observation(
    ctx: ServiceContext, indicator_text: str
) -> Optional[dict[str, Any]]:
    """Return the latest observation dict for a matching indicator, or None."""
    if not hasattr(ctx, "indicators") or ctx.indicators is None:
        return None
    needle = indicator_text.strip().lower()
    if not needle:
        return None
    for ind in ctx.indicators.list_indicators():
        ind_id = str(ind.get("id") or "").strip()
        ind_name = str(ind.get("name") or "").strip()
        if needle in (ind_id.lower(), ind_name.lower()):
            return ctx.indicators.get_latest_observation(ind_id)
    return None


def _compute_magnitude_ratio(
    threshold_val: float, latest_val: float
) -> Optional[float]:
    """Return >1000 ratio if threshold and latest observation differ by >1000x, else None."""
    if not (math.isfinite(threshold_val) and math.isfinite(latest_val)):
        return None
    if latest_val == 0.0:
        return float("inf") if abs(threshold_val) > 1000.0 else None
    if threshold_val == 0.0:
        return float("inf") if abs(latest_val) > 1000.0 else None
    ratio = max(abs(threshold_val / latest_val), abs(latest_val / threshold_val))
    return ratio if ratio > 1000.0 else None


def _reviewed_source_ids() -> list[str]:
    """Return sorted reviewed source_ids from SourceRegistry (read-only)."""
    try:
        from signal_intelligence.connectors.source_registry import SourceRegistry

        reg = SourceRegistry()
        return sorted(
            sid for sid in reg.all_entries() if reg.review_status_for(sid) == "reviewed"
        )
    except Exception:
        return []


def load_claims_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load open, due, and resolved claim counts and records."""
    if not hasattr(ctx, "claims") or ctx.claims is None:
        return {
            "counts": {"total": 0, "open": 0, "due": 0, "resolved": 0},
            "open_claims": [],
            "due_claims": [],
            "resolved_claims": [],
        }
    return {
        "counts": ctx.claims.get_claim_counts(),
        "open_claims": ctx.claims.list_claims(status="open"),
        "due_claims": ctx.claims.list_claims(status="due"),
        "resolved_claims": ctx.claims.list_claims(status="resolved"),
    }


def _summarize_rows(
    rows: list[dict[str, Any]], *, include_overdue: bool = False
) -> list[dict[str, Any]]:
    today = datetime.now(timezone.utc).date()
    out: list[dict[str, Any]] = []
    for c in rows:
        latest = c.get("latest_resolution") or {}
        row: dict[str, Any] = {
            "id": str(c.get("id") or "")[:8],
            "title": c.get("title"),
            "indicator": c.get("indicator"),
            "threshold": f"{c.get('threshold_direction')} {c.get('threshold_value')} {c.get('threshold_unit')}",
            "resolution_date": c.get("resolution_date"),
            "resolution_source": c.get("resolution_source"),
            "baseline": f"{c.get('baseline_method')} ({c.get('baseline_value')})",
            "assessed_by": c.get("assessed_by"),
            "created_by": c.get("created_by"),
            "content_hash": str(c.get("content_hash") or "")[:12],
            "integrity_ok": c.get("integrity_ok"),
            "outcome": latest.get("outcome") if latest else None,
        }
        if include_overdue:
            try:
                res_dt = date.fromisoformat(str(c.get("resolution_date") or "")[:10])
                row["days_overdue"] = max(0, (today - res_dt).days)
            except ValueError:
                row["days_overdue"] = None
        out.append(row)
    return out


def register_claim_from_view(
    ctx: ServiceContext,
    *,
    title: str,
    indicator: str,
    threshold_value: str | float,
    threshold_unit: str,
    threshold_direction: str,
    resolution_date: str,
    resolution_source: str,
    predicted_outcome: str,
    predicted_probability: Optional[str | float],
    baseline_method: str,
    baseline_value: str | float,
    assessed_by: str,
    acting_person: str,
    confirmed: bool,
    model_digest: Optional[str] = None,
    prompt_hash: Optional[str] = None,
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    """Validate structured claim inputs, enforce safeguards, and persist via ClaimRepository."""
    assert_writable_db(ctx.db_path)
    actor = require_acting_person(acting_person, "registering a claim")
    require_confirmation(confirmed, "registering an immutable claim")

    num_threshold = parse_numeric_input(threshold_value, field_name="threshold_value")
    num_baseline = parse_numeric_input(baseline_value, field_name="baseline_value")

    prob: Optional[float] = None
    if predicted_probability is not None and str(predicted_probability).strip() != "":
        prob = parse_numeric_input(
            predicted_probability, field_name="predicted_probability"
        )

    return ctx.claims.create_claim(
        title=title.strip(),
        indicator=indicator.strip(),
        threshold_value=num_threshold,
        threshold_unit=threshold_unit.strip(),
        threshold_direction=threshold_direction.strip(),
        resolution_date=resolution_date.strip(),
        resolution_source=resolution_source.strip(),
        predicted_outcome=predicted_outcome.strip(),
        predicted_probability=prob,
        baseline_method=baseline_method.strip(),
        baseline_value=num_baseline,
        assessed_by=assessed_by.strip(),
        model_digest=(model_digest or "").strip() or None,
        prompt_hash=(prompt_hash or "").strip() or None,
        created_by=actor,
        as_of_date=as_of_date,
    )


def resolve_claim_from_view(
    ctx: ServiceContext,
    *,
    claim_id: str,
    outcome: str,
    source_url: str,
    recorded_by: str,
    confirmed: bool,
    observed_value: Optional[str | float] = None,
    notes: Optional[str] = None,
) -> dict[str, Any]:
    """Enforce safeguards and append a claim resolution via ClaimRepository."""
    assert_writable_db(ctx.db_path)
    actor = require_acting_person(recorded_by, "resolving a claim")
    require_confirmation(confirmed, "appending an immutable claim resolution")

    obs_val: Optional[float] = None
    if observed_value is not None and str(observed_value).strip() != "":
        obs_val = parse_numeric_input(observed_value, field_name="observed_value")

    return ctx.claims.resolve_claim(
        claim_id=claim_id,
        outcome=outcome.strip(),
        source_url=source_url.strip(),
        recorded_by=actor,
        observed_value=obs_val,
        notes=(notes or "").strip() or None,
    )


def preview_claims_import(
    content: bytes | str,
    filename: str,
    *,
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    """Parse CSV/YAML claims and return a dry-run validation preview (writes nothing)."""
    rows = parse_claims_upload(content, filename)
    return import_claims_records(
        None,  # type: ignore[arg-type]
        rows,
        acting_person="",
        dry_run=True,
        as_of_date=as_of_date,
    )


def commit_claims_import(
    ctx: ServiceContext,
    content: bytes | str,
    filename: str,
    *,
    acting_person: str,
    confirmed: bool,
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    """Validate and persist valid CSV/YAML claims via ClaimRepository after safeguards."""
    assert_writable_db(ctx.db_path)
    actor = require_acting_person(acting_person, "importing claims")
    require_confirmation(confirmed, "importing immutable claims")
    rows = parse_claims_upload(content, filename)
    return import_claims_records(
        ctx.claims,
        rows,
        acting_person=actor,
        dry_run=False,
        as_of_date=as_of_date,
    )


def load_claims_calibration(
    ctx: ServiceContext, *, min_resolved: int = 20
) -> dict[str, Any]:
    """Load claim calibration scores, baselines (incl. external_forecast), and external priors."""
    from database.repositories.external_forecast_repository import (
        ExternalForecastRepository,
    )
    from forecasting.external_forecasts import suggest_claim_matches
    from forecasting.scoring import score_claims

    all_claims = (
        ctx.claims.list_claims(status="all")
        if hasattr(ctx, "claims") and ctx.claims is not None
        else []
    )
    ef_repo = ExternalForecastRepository(ctx.database)
    matched = ef_repo.get_matched_external_probabilities()
    ext_probs = {k: float(v["probability"]) for k, v in matched.items()}
    scored = score_claims(
        all_claims,
        min_resolved_for_curve=min_resolved,
        external_probabilities=ext_probs or None,
    )
    ext_list = ef_repo.list_external_forecasts()
    suggestions = [
        {
            "external_forecast_id": ef["id"],
            "question_text": ef["question_text"],
            "candidates": suggest_claim_matches(ef, all_claims, top_k=3),
        }
        for ef in ext_list[:20]
        if not ef.get("matched_claim_id")
    ]
    return {
        "scored": scored,
        "external_forecasts": ext_list,
        "match_suggestions": suggestions,
    }


def _validate_review_draft(draft: dict[str, Any]) -> list[str]:
    """Check required UI fields before entering the Review stage (no DB writes)."""
    errors: list[str] = []
    if len(str(draft.get("indicator") or "").strip()) < 4:
        errors.append("Indicator or event description is required (>= 4 chars).")
    if len(str(draft.get("title") or "").strip()) < 5:
        errors.append("Claim title is required (>= 5 chars).")
    if not str(draft.get("threshold_direction") or "").strip():
        errors.append("Direction is required.")
    if draft.get("threshold_error"):
        errors.append(f"Threshold: {draft['threshold_error']}")
    elif draft.get("threshold_num") is None:
        errors.append("Numeric threshold is required.")
    if not str(draft.get("threshold_unit") or "").strip():
        errors.append("Unit is required.")

    res_date = str(draft.get("resolution_date") or "").strip()
    if not res_date:
        errors.append("Resolution date (YYYY-MM-DD) is required.")
    else:
        try:
            parsed_dt = date.fromisoformat(res_date[:10])
            min_dt = datetime.now(timezone.utc).date() + timedelta(days=7)
            if parsed_dt < min_dt:
                errors.append(
                    f"Resolution date must be at least 7 days ahead (>= {min_dt.isoformat()})."
                )
        except ValueError:
            errors.append("Resolution date must be valid ISO YYYY-MM-DD.")

    if len(str(draft.get("resolution_source") or "").strip()) < 4:
        errors.append("Resolution source URL or dataset is required (>= 4 chars).")
    if not str(draft.get("predicted_outcome") or "").strip():
        errors.append("Expected outcome is required.")

    prob_raw = str(draft.get("predicted_probability") or "").strip()
    if prob_raw:
        try:
            p_val = parse_numeric_input(prob_raw, field_name="probability")
            if not (0.0 <= p_val <= 1.0):
                errors.append("Probability must be between 0.0 and 1.0.")
        except ValueError as exc:
            errors.append(str(exc))

    if not str(draft.get("baseline_method") or "").strip():
        errors.append("Baseline method is required (under Advanced).")
    if draft.get("baseline_error"):
        errors.append(f"Baseline: {draft['baseline_error']}")
    elif draft.get("baseline_num") is None:
        errors.append("Baseline numeric value is required (under Advanced).")

    assessed = str(draft.get("assessed_by") or "").strip()
    if not assessed:
        errors.append("Assessed by is required (under Advanced).")
    if assessed == "llm":
        if not str(draft.get("model_digest") or "").strip():
            errors.append(
                "Model digest is required when assessed_by=llm (under Advanced)."
            )
        if not str(draft.get("prompt_hash") or "").strip():
            errors.append(
                "Prompt hash is required when assessed_by=llm (under Advanced)."
            )

    if not str(draft.get("acting_person") or "").strip():
        errors.append("Acting person's name is required (under Advanced).")
    return errors


def render(ctx: ServiceContext) -> None:
    """Render the Claims page in the OASIOS dashboard."""
    import streamlit as st

    st.header("Short-Horizon Claim Registry")
    is_demo = is_demo_db(ctx.db_path)
    if is_demo:
        st.warning(
            "Read-only demo database active (`oasios_demo.db`): all write actions are disabled."
        )
    render_page_guide("claims")

    overview = load_claims_overview(ctx)
    counts = overview["counts"]
    st.markdown(
        f"**{counts['open']} open · {counts['due']} due · {counts['resolved']} resolved**"
    )

    with st.expander("New claim", expanded=(counts["total"] == 0)):
        t_add, t_imp, t_res = st.tabs(
            ["Register New Claim", "Import CSV / YAML", "Resolve Due/Open Claim"]
        )
        with t_add:
            review_draft = st.session_state.get("cl_review_draft")
            if isinstance(review_draft, dict):
                st.subheader("Review claim before locking")
                st.warning("This claim is immutable once locked.")
                st.table(
                    [
                        {"Field": "Title", "Value": review_draft["title"]},
                        {"Field": "Indicator", "Value": review_draft["indicator"]},
                        {
                            "Field": "Threshold",
                            "Value": f"{review_draft['threshold_direction']} {review_draft['threshold_num']:.6g} {review_draft['threshold_unit']}",
                        },
                        {
                            "Field": "Resolution date",
                            "Value": review_draft["resolution_date"],
                        },
                        {
                            "Field": "Resolution source",
                            "Value": review_draft["resolution_source"],
                        },
                        {
                            "Field": "Expected outcome",
                            "Value": review_draft["predicted_outcome"],
                        },
                        {
                            "Field": "Probability",
                            "Value": review_draft["predicted_probability"] or "—",
                        },
                        {
                            "Field": "Baseline",
                            "Value": f"{review_draft['baseline_method']} ({review_draft['baseline_num']:.6g})",
                        },
                        {"Field": "Assessed by", "Value": review_draft["assessed_by"]},
                        {
                            "Field": "Acting person",
                            "Value": review_draft["acting_person"],
                        },
                    ]
                )

                latest_obs = _lookup_latest_observation(ctx, review_draft["indicator"])
                mag_ack_needed = False
                mag_ack = True
                if latest_obs is not None and latest_obs.get("value") is not None:
                    latest_val = float(latest_obs["value"])
                    ratio = _compute_magnitude_ratio(
                        review_draft["threshold_num"], latest_val
                    )
                    if ratio is not None:
                        mag_ack_needed = True
                        ratio_txt = (
                            "more than 1,000" if math.isinf(ratio) else f"{ratio:,.0f}"
                        )
                        st.warning(
                            f"Threshold is {ratio_txt} times the latest observed value ({latest_val:.6g})."
                        )
                        mag_ack = st.checkbox(
                            "Acknowledge: threshold differs by >1000x from the latest observed value",
                            key="cl_mag_ack",
                        )
                else:
                    st.caption("No observations for this indicator yet.")

                cl_confirm = st.checkbox(
                    "Confirm: this claim is immutable and cannot be edited or deleted after saving",
                    key="cl_add_confirm",
                )
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("Lock claim", key="cl_lock_btn", disabled=is_demo):
                        if mag_ack_needed and not mag_ack:
                            st.error("Please acknowledge the >1000x magnitude warning.")
                        else:
                            try:
                                created = register_claim_from_view(
                                    ctx,
                                    title=review_draft["title"],
                                    indicator=review_draft["indicator"],
                                    threshold_value=review_draft["threshold_num"],
                                    threshold_unit=review_draft["threshold_unit"],
                                    threshold_direction=review_draft[
                                        "threshold_direction"
                                    ],
                                    resolution_date=review_draft["resolution_date"],
                                    resolution_source=review_draft["resolution_source"],
                                    predicted_outcome=review_draft["predicted_outcome"],
                                    predicted_probability=review_draft[
                                        "predicted_probability"
                                    ],
                                    baseline_method=review_draft["baseline_method"],
                                    baseline_value=review_draft["baseline_num"],
                                    assessed_by=review_draft["assessed_by"],
                                    acting_person=review_draft["acting_person"],
                                    confirmed=cl_confirm,
                                    model_digest=review_draft.get("model_digest"),
                                    prompt_hash=review_draft.get("prompt_hash"),
                                )
                                st.session_state.pop("cl_review_draft", None)
                                st.success(
                                    f"Locked immutable claim {str(created['id'])[:8]}"
                                )
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                with b2:
                    if st.button("Back to edit", key="cl_back_btn"):
                        st.session_state.pop("cl_review_draft", None)
                        st.rerun()
            else:
                cl_indicator = st.text_input(
                    "Indicator or event description (required)",
                    value="",
                    placeholder="e.g., Artificial Analysis Intelligence Index (open weights)",
                    key="cl_add_indicator",
                )
                c_t1, c_t2, c_t3 = st.columns(3)
                with c_t1:
                    cl_dir = st.selectbox(
                        "Direction (required)",
                        ["", ">=", ">", "<=", "<", "==", "!="],
                        index=0,
                        key="cl_add_dir",
                    )
                with c_t2:
                    cl_thresh_val = st.text_input(
                        "Numeric threshold (required)",
                        value="",
                        placeholder="e.g., 85.0, 100,000, 1e26, 1x10^26",
                        key="cl_add_thresh_val",
                    )
                    thresh_num: Optional[float] = None
                    thresh_err: Optional[str] = None
                    if str(cl_thresh_val).strip():
                        try:
                            thresh_num = parse_numeric_input(
                                cl_thresh_val, field_name="threshold"
                            )
                            st.caption(f"= {thresh_num:.6g}")
                        except ValueError as exc:
                            thresh_err = str(exc)
                            st.error(thresh_err)
                with c_t3:
                    cl_unit = st.text_input(
                        "Unit (required)",
                        value="",
                        placeholder="e.g., %, USD/M tokens, FLOPs",
                        key="cl_add_unit",
                    )

                c_r1, c_r2 = st.columns(2)
                with c_r1:
                    cl_date = st.text_input(
                        "Resolution date YYYY-MM-DD (required, >= 7 days ahead)",
                        value="",
                        placeholder="e.g., 2027-06-01",
                        key="cl_add_date",
                    )
                with c_r2:
                    cl_source = st.text_input(
                        "Resolution source URL or dataset (required)",
                        value="",
                        placeholder="e.g., https://artificialanalysis.ai/leaderboards",
                        key="cl_add_source",
                    )

                c_p1, c_p2 = st.columns(2)
                with c_p1:
                    cl_outcome = st.selectbox(
                        "Expected outcome (required)",
                        ["", "occurred", "did_not_occur"],
                        index=0,
                        key="cl_add_outcome",
                    )
                with c_p2:
                    cl_prob = st.text_input(
                        "Probability (optional, 0.0-1.0)",
                        value="",
                        placeholder="e.g., 0.65",
                        key="cl_add_prob",
                    )

                suggested_title = suggest_claim_title(
                    cl_indicator, cl_dir, cl_thresh_val, cl_unit, cl_date
                )
                cl_title = st.text_input(
                    "Claim title (required, auto-suggested)",
                    value=suggested_title,
                    placeholder="e.g., Frontier open-weights model exceeds 85% on MMLU-Pro",
                    key="cl_add_title",
                )

                with st.expander("Advanced", expanded=False):
                    c_b1, c_b2 = st.columns(2)
                    with c_b1:
                        cl_base_method = st.selectbox(
                            "Baseline method (required)",
                            ["", "base_rate", "naive_extrapolation", "last_value"],
                            index=0,
                            key="cl_add_base_method",
                        )
                    with c_b2:
                        cl_base_val = st.text_input(
                            "Baseline numeric value (required)",
                            value="",
                            placeholder="e.g., 0.35 or 72.0",
                            key="cl_add_base_val",
                        )
                        base_num: Optional[float] = None
                        base_err: Optional[str] = None
                        if str(cl_base_val).strip():
                            try:
                                base_num = parse_numeric_input(
                                    cl_base_val, field_name="baseline"
                                )
                                st.caption(f"= {base_num:.6g}")
                            except ValueError as exc:
                                base_err = str(exc)
                                st.error(base_err)

                    c_a1, c_a2 = st.columns(2)
                    with c_a1:
                        cl_assessed_by = st.selectbox(
                            "Assessed by (required)",
                            [
                                "",
                                "human_expert",
                                "llm",
                                "external_forecast",
                                "observed_outcome",
                            ],
                            index=0,
                            key="cl_add_assessed_by",
                        )
                    with c_a2:
                        cl_actor = st.text_input(
                            "Acting person's name (required)",
                            value="",
                            placeholder="e.g., Alice",
                            key="cl_add_actor",
                        )

                    c_l1, c_l2 = st.columns(2)
                    with c_l1:
                        cl_digest = st.text_input(
                            "Model digest (required if assessed_by=llm)",
                            value="",
                            placeholder="e.g., sha256:...",
                            key="cl_add_digest",
                        )
                    with c_l2:
                        cl_phash = st.text_input(
                            "Prompt hash (required if assessed_by=llm)",
                            value="",
                            placeholder="e.g., sha256:...",
                            key="cl_add_phash",
                        )

                if st.button("Review", key="cl_review_btn", disabled=is_demo):
                    draft = {
                        "title": cl_title.strip() or suggested_title,
                        "indicator": cl_indicator.strip(),
                        "threshold_direction": cl_dir.strip(),
                        "threshold_num": thresh_num,
                        "threshold_error": thresh_err,
                        "threshold_unit": cl_unit.strip(),
                        "resolution_date": cl_date.strip(),
                        "resolution_source": cl_source.strip(),
                        "predicted_outcome": cl_outcome.strip(),
                        "predicted_probability": cl_prob.strip(),
                        "baseline_method": cl_base_method.strip(),
                        "baseline_num": base_num,
                        "baseline_error": base_err,
                        "assessed_by": cl_assessed_by.strip(),
                        "acting_person": cl_actor.strip(),
                        "model_digest": cl_digest.strip(),
                        "prompt_hash": cl_phash.strip(),
                    }
                    errs = _validate_review_draft(draft)
                    if errs:
                        for err in errs:
                            st.error(err)
                    else:
                        st.session_state["cl_review_draft"] = draft
                        st.rerun()

        with t_imp:
            st.caption(
                "Upload a CSV or YAML file of structured claims. Dry-run preview validates every row "
                "without writing to the database."
            )
            uploaded = st.file_uploader(
                "Upload claims (.csv, .yaml, .yml)",
                type=["csv", "yaml", "yml"],
                key="cl_imp_file",
            )
            imp_actor = st.text_input(
                "Acting person's name (required for commit)",
                value="",
                key="cl_imp_actor",
            )
            imp_confirm = st.checkbox(
                "Confirm: commit all valid rows as immutable claims",
                key="cl_imp_confirm",
            )
            if uploaded is not None:
                raw_bytes = uploaded.getvalue()
                try:
                    preview = preview_claims_import(raw_bytes, uploaded.name)
                    st.info(
                        f"Dry-run preview: {preview['valid_count']} valid, "
                        f"{preview['invalid_count']} invalid out of {preview['total_rows']} row(s)."
                    )
                    st.dataframe(preview["row_results"], width="stretch")
                except Exception as exc:
                    st.error(f"Could not parse upload: {exc}")

                if st.button(
                    "Import Valid Claims", key="cl_imp_commit_btn", disabled=is_demo
                ):
                    try:
                        res = commit_claims_import(
                            ctx,
                            raw_bytes,
                            uploaded.name,
                            acting_person=imp_actor,
                            confirmed=imp_confirm,
                        )
                        st.success(
                            f"Imported {res['created_count']} claim(s); rejected {res['invalid_count']}."
                        )
                        st.dataframe(res["row_results"], width="stretch")
                    except Exception as exc:
                        st.error(str(exc))

        with t_res:
            resolvable = overview["due_claims"] + overview["open_claims"]
            if resolvable:
                r_map = {
                    f"{str(c['id'])[:8]} | {str(c.get('title') or '')[:60]}": str(
                        c["id"]
                    )
                    for c in resolvable
                }
                sel_c = st.selectbox(
                    "Select claim", list(r_map.keys()), key="cl_res_sel"
                )
                c_r1, c_r2, c_r3 = st.columns(3)
                with c_r1:
                    r_out = st.selectbox(
                        "Outcome",
                        ["occurred", "did_not_occur", "ambiguous", "unresolvable"],
                        key="cl_res_out",
                    )
                with c_r2:
                    r_url = st.text_input("Evidence URL or dataset", key="cl_res_url")
                with c_r3:
                    r_by = st.text_input(
                        "Acting person (Recorded by, required)", key="cl_res_by"
                    )
                c_r4, c_r5 = st.columns(2)
                with c_r4:
                    r_obs = st.text_input(
                        "Observed numeric value (optional)", key="cl_res_obs"
                    )
                with c_r5:
                    r_notes = st.text_input(
                        "Resolution notes (optional)", key="cl_res_notes"
                    )
                r_confirm = st.checkbox(
                    "Confirm: append-only resolution cannot be edited or deleted after saving",
                    key="cl_res_confirm",
                )
                if st.button("Append Resolution", key="cl_res_btn", disabled=is_demo):
                    try:
                        resolve_claim_from_view(
                            ctx,
                            claim_id=r_map[sel_c],
                            outcome=r_out,
                            source_url=r_url,
                            recorded_by=r_by,
                            confirmed=r_confirm,
                            observed_value=r_obs,
                            notes=r_notes,
                        )
                        st.success("Resolution appended.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
            else:
                st.caption("No open or due claims to resolve.")

    tab_due, tab_open, tab_res = st.tabs(["Due", "Open", "Resolved"])
    with tab_due:
        if overview["due_claims"]:
            st.dataframe(
                _summarize_rows(overview["due_claims"], include_overdue=True),
                width="stretch",
            )
        else:
            st.caption("No due claims.")
    with tab_open:
        if overview["open_claims"]:
            st.dataframe(_summarize_rows(overview["open_claims"]), width="stretch")
        else:
            st.caption("No open claims.")
    with tab_res:
        if overview["resolved_claims"]:
            st.dataframe(_summarize_rows(overview["resolved_claims"]), width="stretch")
        else:
            st.caption("No resolved claims.")

    st.subheader("Calibration")
    cal = load_claims_calibration(ctx)
    scored = cal["scored"]
    overall = scored.get("overall") or {}
    n_resolved_binary = int(overall.get("n", 0))
    if n_resolved_binary < 5:
        st.caption(
            f"Calibration appears after 5 resolved claims ({n_resolved_binary} so far); the reliability diagram needs 20."
        )
    else:
        if scored.get("small_n_warning"):
            st.warning(scored["small_n_warning"])
        rel_chart = build_claims_reliability_diagram(
            {
                "n_resolved": n_resolved_binary,
                "bins": overall.get("reliability_bins") or [],
            },
            {"scope": "resolved claims"},
        )
        render_chart_result(st, rel_chart, key="claims_reliability_chart")
        skill_chart = build_claims_skill_scores_chart(
            {
                "n_resolved": n_resolved_binary,
                "skill_scores": overall.get("skill_scores") or {},
            },
            {"scope": "resolved claims"},
        )
        render_chart_result(st, skill_chart, key="claims_skill_scores_chart")
        st.json(
            {
                "n": overall["n"],
                "brier_score": overall["brier_score"],
                "log_score": overall["log_score"],
                "llm_assessed_n": scored["llm_assessed"]["n"],
                "human_and_external_n": scored["human_and_external"]["n"],
                "baselines": overall.get("baselines"),
                "skill_scores": overall.get("skill_scores"),
            }
        )

    with st.expander("External Probabilities & Assisted Match Review", expanded=False):
        if cal["external_forecasts"]:
            st.dataframe(cal["external_forecasts"], width="stretch")
        else:
            st.caption("No external probabilities ingested yet.")

        from database.repositories.external_forecast_repository import (
            ExternalForecastRepository,
        )

        ef_repo = ExternalForecastRepository(ctx.database)
        t_efi, t_efm = st.tabs(
            ["Ingest External Probability", "Approve Suggested Match"]
        )
        with t_efi:
            reviewed_sources = _reviewed_source_ids()
            if reviewed_sources:
                ef_src = st.selectbox(
                    "Reviewed source_id",
                    [""] + reviewed_sources,
                    index=0,
                    key="ef_ing_src",
                )
            else:
                ef_src = st.text_input(
                    "Reviewed source_id (e.g., metaculus)", value="", key="ef_ing_src"
                )
            ef_q = st.text_input("Question text", value="", key="ef_ing_q")
            ef_p = st.text_input("Probability (0.0-1.0)", value="", key="ef_ing_p")
            ef_asof = st.text_input(
                "As-of date (YYYY-MM-DD)", value="", key="ef_ing_asof"
            )
            ef_url = st.text_input("Source URL", value="", key="ef_ing_url")
            ef_lic = st.text_input("Licence note", value="", key="ef_ing_lic")
            ef_actor = st.text_input(
                "Acting person's name (required)", value="", key="ef_ing_actor"
            )
            ef_confirm = st.checkbox(
                "Confirm: ingest external probability", key="ef_ing_confirm"
            )
            if st.button(
                "Ingest External Probability", key="ef_ing_btn", disabled=is_demo
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(ef_actor, "ingesting an external probability")
                    require_confirmation(
                        ef_confirm, "ingesting an external probability"
                    )
                    row = ef_repo.ingest_external_forecast(
                        source_id=str(ef_src or "").strip(),
                        question_text=ef_q.strip(),
                        probability=parse_numeric_input(ef_p, field_name="probability"),
                        as_of=ef_asof.strip(),
                        url=ef_url.strip(),
                        licence_note=ef_lic.strip(),
                    )
                    st.success(f"Ingested external probability {str(row['id'])[:8]}")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        with t_efm:
            all_ef = ef_repo.list_external_forecasts()
            all_cl = (
                overview["open_claims"]
                + overview["due_claims"]
                + overview["resolved_claims"]
            )
            if all_ef and all_cl:
                ef_opts = {
                    f"{str(e['id'])[:8]} | {str(e['question_text'])[:50]}": str(e["id"])
                    for e in all_ef
                }
                cl_opts = {
                    f"{str(c['id'])[:8]} | {str(c['title'])[:50]}": str(c["id"])
                    for c in all_cl
                }
                sel_ef = st.selectbox(
                    "External probability", list(ef_opts.keys()), key="ef_m_ef"
                )
                sel_cl = st.selectbox("Claim", list(cl_opts.keys()), key="ef_m_cl")
                m_qual = st.selectbox(
                    "Match quality", ["exact", "close", "partial"], key="ef_m_qual"
                )
                m_actor = st.text_input(
                    "Acting person's name (required)", value="", key="ef_m_actor"
                )
                m_confirm = st.checkbox(
                    "Confirm: link external probability to claim", key="ef_m_confirm"
                )
                if st.button("Approve Match", key="ef_m_btn", disabled=is_demo):
                    try:
                        assert_writable_db(ctx.db_path)
                        actor = require_acting_person(
                            m_actor, "approving an external match"
                        )
                        require_confirmation(m_confirm, "approving an external match")
                        ef_repo.link_to_claim(
                            external_forecast_id=ef_opts[sel_ef],
                            claim_id=cl_opts[sel_cl],
                            match_quality=m_qual,
                            matched_by=actor,
                        )
                        st.success("Match approved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
            else:
                st.caption(
                    "Requires at least one external probability and one claim to match."
                )
