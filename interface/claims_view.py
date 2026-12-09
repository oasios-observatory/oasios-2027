"""Streamlit view for OASIOS short-horizon forecast claims (open, due, resolved)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from forecasting.claim_import import import_claims_records, parse_claims_upload
from interface import ServiceContext
from interface.safeguards import (
    assert_writable_db,
    render_security_banner,
    require_acting_person,
    require_confirmation,
)
from interface.docs_helper import render_term_help
from analysis.chart_builders import (
    build_claims_reliability_diagram,
    build_claims_skill_scores_chart,
)
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide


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

    if str(threshold_value or "").strip() == "":
        raise ValueError("Numeric threshold_value is required.")
    try:
        num_threshold = float(threshold_value)
    except (TypeError, ValueError) as exc:
        raise ValueError("threshold_value must be numeric.") from exc

    if str(baseline_value or "").strip() == "":
        raise ValueError("Numeric baseline_value is required.")
    try:
        num_baseline = float(baseline_value)
    except (TypeError, ValueError) as exc:
        raise ValueError("baseline_value must be numeric.") from exc

    prob: Optional[float] = None
    if predicted_probability is not None and str(predicted_probability).strip() != "":
        try:
            prob = float(predicted_probability)
        except (TypeError, ValueError) as exc:
            raise ValueError("predicted_probability must be numeric.") from exc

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
        try:
            obs_val = float(observed_value)
        except (TypeError, ValueError) as exc:
            raise ValueError("observed_value must be numeric.") from exc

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
    # Dry-run never calls create_claim; pass None-safe dummy or repository-free preview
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


def render(ctx: ServiceContext) -> None:
    """Render the Claims page in the OASIOS dashboard."""
    import streamlit as st

    st.header("Short-Horizon Claim Registry")
    is_demo = render_security_banner(ctx)
    render_page_guide("claims")
    render_term_help("Claim")
    st.caption(
        "Immutable short-horizon claims registered before outcomes are known. "
        "Claims and resolutions cannot be edited or deleted after saving."
    )

    overview = load_claims_overview(ctx)
    counts = overview["counts"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Claims", counts["total"])
    c2.metric("Open Claims", counts["open"])
    c3.metric("Due Claims", counts["due"])
    c4.metric("Resolved Claims", counts["resolved"])

    with st.expander("Register, Import, or Resolve Claim", expanded=False):
        st.caption(
            "All structured fields are required. Example patterns are shown in help text—no defaults are pre-filled. "
            "Claims and resolutions are immutable after saving."
        )
        t_add, t_imp, t_res = st.tabs(
            ["Register New Claim", "Import CSV / YAML", "Resolve Due/Open Claim"]
        )
        with t_add:
            cl_title = st.text_input(
                "Claim title (required)",
                value="",
                placeholder="e.g., Frontier open-weights model exceeds 85% on MMLU-Pro",
                help="Example: 'ARC-AGI-2 public leaderboard reaches >= 50%' (must be specific, >= 5 chars).",
                key="cl_add_title",
            )
            cl_indicator = st.text_input(
                "Indicator or event description (required)",
                value="",
                placeholder="e.g., Artificial Analysis Intelligence Index (open weights)",
                help="Concrete, measurable indicator or event description (e.g., 'Epoch AI Notable Models compute FLOPs').",
                key="cl_add_indicator",
            )
            c_t1, c_t2, c_t3 = st.columns(3)
            with c_t1:
                cl_dir = st.selectbox(
                    "Direction (required)",
                    ["", ">=", ">", "<=", "<", "==", "!="],
                    index=0,
                    help="Comparison operator against the numeric threshold (e.g., '>=' or '<=').",
                    key="cl_add_dir",
                )
            with c_t2:
                cl_thresh_val = st.text_input(
                    "Numeric threshold (required)",
                    value="",
                    placeholder="e.g., 85.0",
                    help="Finite numeric threshold value (e.g., 85.0, 1000, 0.5).",
                    key="cl_add_thresh_val",
                )
            with c_t3:
                cl_unit = st.text_input(
                    "Unit (required)",
                    value="",
                    placeholder="e.g., %, USD/M tokens, FLOPs",
                    help="Measurement unit for the threshold (e.g., '%', 'B parameters', 'USD').",
                    key="cl_add_unit",
                )

            c_r1, c_r2 = st.columns(2)
            with c_r1:
                cl_date = st.text_input(
                    "Resolution date YYYY-MM-DD (required, >= 7 days ahead)",
                    value="",
                    placeholder="e.g., 2027-06-01",
                    help="ISO date YYYY-MM-DD at least 7 days in the future (e.g., 2027-06-01).",
                    key="cl_add_date",
                )
            with c_r2:
                cl_source = st.text_input(
                    "Resolution source URL or dataset (required)",
                    value="",
                    placeholder="e.g., https://artificialanalysis.ai/leaderboards",
                    help="Authoritative URL or named dataset used to verify the outcome.",
                    key="cl_add_source",
                )

            c_p1, c_p2 = st.columns(2)
            with c_p1:
                cl_outcome = st.text_input(
                    "Expected outcome (required)",
                    value="",
                    placeholder="e.g., occurred or did_not_occur",
                    help="Expected outcome label (e.g., 'occurred' or 'did_not_occur').",
                    key="cl_add_outcome",
                )
            with c_p2:
                cl_prob = st.text_input(
                    "Probability (optional, 0.0-1.0)",
                    value="",
                    placeholder="e.g., 0.65",
                    help="Optional probability in [0.0, 1.0] (e.g., 0.65).",
                    key="cl_add_prob",
                )

            c_b1, c_b2 = st.columns(2)
            with c_b1:
                cl_base_method = st.selectbox(
                    "Baseline method (required)",
                    ["", "base_rate", "naive_extrapolation", "last_value"],
                    index=0,
                    help="Reference baseline method: 'base_rate', 'naive_extrapolation', or 'last_value'.",
                    key="cl_add_base_method",
                )
            with c_b2:
                cl_base_val = st.text_input(
                    "Baseline numeric value (required)",
                    value="",
                    placeholder="e.g., 0.35 or 72.0",
                    help="Numeric baseline value for comparison (e.g., 0.35 for base_rate or 72.0 for last_value).",
                    key="cl_add_base_val",
                )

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
                    help="Provenance of assessment ('llm' requires model_digest and prompt_hash).",
                    key="cl_add_assessed_by",
                )
            with c_a2:
                cl_actor = st.text_input(
                    "Acting person's name (required)",
                    value="",
                    placeholder="e.g., Alice",
                    help="Name of the person registering this claim (recorded as created_by).",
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

            cl_confirm = st.checkbox(
                "Confirm: this claim is immutable and cannot be edited or deleted after saving",
                key="cl_add_confirm",
            )
            if st.button("Register Claim", key="cl_add_btn", disabled=is_demo):
                try:
                    created = register_claim_from_view(
                        ctx,
                        title=cl_title,
                        indicator=cl_indicator,
                        threshold_value=cl_thresh_val,
                        threshold_unit=cl_unit,
                        threshold_direction=cl_dir,
                        resolution_date=cl_date,
                        resolution_source=cl_source,
                        predicted_outcome=cl_outcome,
                        predicted_probability=cl_prob,
                        baseline_method=cl_base_method,
                        baseline_value=cl_base_val,
                        assessed_by=cl_assessed_by,
                        acting_person=cl_actor,
                        confirmed=cl_confirm,
                        model_digest=cl_digest,
                        prompt_hash=cl_phash,
                    )
                    st.success(f"Registered immutable claim {str(created['id'])[:8]}")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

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
                st.info("No open or due claims to resolve.")

    st.subheader("Due Claims (Awaiting Resolution)")
    st.caption(
        "Claims whose resolution_date has passed and still have no recorded outcome."
    )
    if overview["due_claims"]:
        st.warning(
            f"{len(overview['due_claims'])} claim(s) past resolution_date awaiting outcome."
        )
        st.dataframe(
            _summarize_rows(overview["due_claims"], include_overdue=True),
            width="stretch",
        )
    else:
        st.info("No claims are currently due for resolution.")

    st.subheader("Open Claims")
    st.caption("Active claims whose resolution_date is still in the future.")
    if overview["open_claims"]:
        st.dataframe(_summarize_rows(overview["open_claims"]), width="stretch")
    else:
        st.info("No open claims registered.")

    st.subheader("Resolved Claims")
    st.caption(
        "Claims with an append-only observed outcome, evidence source URL, and recorder."
    )
    if overview["resolved_claims"]:
        st.dataframe(_summarize_rows(overview["resolved_claims"]), width="stretch")
    else:
        st.info("No resolved claims yet.")

    st.subheader("Calibration & Baselines")
    st.caption(
        "Scores resolved binary claims using Brier score, log score, and skill scores vs. "
        "50%, base_rate, naive_extrapolation, last_value, and matched external_forecast baselines."
    )
    cal = load_claims_calibration(ctx)
    scored = cal["scored"]
    if scored.get("small_n_warning"):
        st.warning(scored["small_n_warning"])
    overall = scored.get("overall") or {}
    rel_chart = build_claims_reliability_diagram(
        {
            "n_resolved": overall.get("n", 0),
            "bins": overall.get("reliability_bins") or [],
        },
        {"scope": "resolved claims"},
    )
    render_chart_result(st, rel_chart, key="claims_reliability_chart")
    skill_chart = build_claims_skill_scores_chart(
        {
            "n_resolved": overall.get("n", 0),
            "skill_scores": overall.get("skill_scores") or {},
        },
        {"scope": "resolved claims"},
    )
    render_chart_result(st, skill_chart, key="claims_skill_scores_chart")
    if overall.get("n", 0) > 0:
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
    else:
        st.info("No resolved probabilistic claims available for scoring yet.")

    st.subheader("External Probabilities & Assisted Match Review")
    st.caption(
        "Ingested external probabilities from reviewed sources (never treated as observed_outcome). "
        "Suggested matches require explicit human review and match_quality."
    )
    if cal["external_forecasts"]:
        st.dataframe(cal["external_forecasts"], width="stretch")
    else:
        st.info("No external probabilities ingested yet.")

    with st.expander("Ingest External Probability or Approve Match", expanded=False):
        from database.repositories.external_forecast_repository import (
            ExternalForecastRepository,
        )

        ef_repo = ExternalForecastRepository(ctx.database)
        t_efi, t_efm = st.tabs(
            ["Ingest External Probability", "Approve Suggested Match"]
        )
        with t_efi:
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
                        source_id=ef_src.strip(),
                        question_text=ef_q.strip(),
                        probability=float(ef_p),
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
                st.info(
                    "Requires at least one external probability and one claim to match."
                )
