"""Streamlit view for OASIOS short-horizon forecast claims (open, due, resolved)."""

from __future__ import annotations

from typing import Any

from interface import ServiceContext
from interface.ui_guides import render_page_guide


def load_claims_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load open, due, and resolved claim counts and records (no scoring yet)."""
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


def _summarize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in rows:
        latest = c.get("latest_resolution") or {}
        out.append(
            {
                "id": str(c.get("id") or "")[:8],
                "title": c.get("title"),
                "indicator": c.get("indicator"),
                "threshold": f"{c.get('threshold_direction')} {c.get('threshold_value')} {c.get('threshold_unit')}",
                "resolution_date": c.get("resolution_date"),
                "baseline_method": c.get("baseline_method"),
                "assessed_by": c.get("assessed_by"),
                "content_hash": str(c.get("content_hash") or "")[:12],
                "integrity_ok": c.get("integrity_ok"),
                "outcome": latest.get("outcome") if latest else None,
            }
        )
    return out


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
    render_page_guide("claims")
    st.caption(
        "Immutable short-horizon claims registered before outcomes are known. "
        "Scoring is deferred until sufficient resolutions accumulate."
    )

    overview = load_claims_overview(ctx)
    counts = overview["counts"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Claims", counts["total"])
    c2.metric("Open Claims", counts["open"])
    c3.metric("Due Claims", counts["due"])
    c4.metric("Resolved Claims", counts["resolved"])

    with st.expander("Add or Resolve Claim (Interactive)", expanded=False):
        st.caption(
            "Claims appear here when registered via this form or `python main.py claims add`. "
            "Resolutions are append-only and never overwrite prior outcomes."
        )
        t_add, t_res = st.tabs(["Register New Claim", "Resolve Due/Open Claim"])
        with t_add:
            cl_text = st.text_input("Claim text", key="cl_add_text")
            c_a1, c_a2, c_a3 = st.columns(3)
            with c_a1:
                cl_date = st.text_input(
                    "Resolution date (YYYY-MM-DD)",
                    value="2027-06-01",
                    key="cl_add_date",
                )
            with c_a2:
                cl_prob = st.number_input(
                    "Probability (0.0-1.0)",
                    min_value=0.0,
                    max_value=1.0,
                    value=0.5,
                    step=0.05,
                    key="cl_add_prob",
                )
            with c_a3:
                cl_auth = st.text_input(
                    "Author", value="human_analyst", key="cl_add_auth"
                )
            if st.button("Register Claim", key="cl_add_btn"):
                if not cl_text.strip() or not cl_auth.strip():
                    st.warning("Claim text and Author are required.")
                else:
                    try:
                        created = ctx.claims.create_claim(
                            claim_text=cl_text.strip(),
                            resolution_date=cl_date.strip(),
                            predicted_probability=float(cl_prob),
                            author=cl_auth.strip(),
                            assessed_by="human",
                        )
                        st.success(f"Registered claim {str(created['id'])[:8]}")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        with t_res:
            resolvable = overview["due_claims"] + overview["open_claims"]
            if resolvable:
                r_map = {
                    f"{str(c['id'])[:8]} | {str(c.get('claim_text') or '')[:60]}": str(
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
                    r_by = st.text_input("Recorded by", key="cl_res_by")
                if st.button("Append Resolution", key="cl_res_btn"):
                    if not r_url.strip() or not r_by.strip():
                        st.warning("Evidence URL and Recorded by are required.")
                    else:
                        try:
                            ctx.claims.resolve_claim(
                                r_map[sel_c],
                                outcome=r_out,
                                source_url=r_url.strip(),
                                recorded_by=r_by.strip(),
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
        st.dataframe(_summarize_rows(overview["due_claims"]), width="stretch")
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
