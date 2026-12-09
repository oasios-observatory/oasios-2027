"""Streamlit view for OASIOS Causal Hypothesis Registry."""

from __future__ import annotations

from typing import Any

from interface import ServiceContext
from interface.docs_helper import render_term_help
from interface.ui_guides import render_page_guide
from tools.import_influence_hypotheses import extract_influence_model_assumptions


def load_hypotheses_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load hypotheses, unreviewed influence deltas, and unlinked claims."""
    if not hasattr(ctx, "hypotheses") or ctx.hypotheses is None:
        return {"hypotheses": [], "unreviewed_deltas": [], "unlinked_claims": []}
    hyps = ctx.hypotheses.list_hypotheses(latest_only=True)
    active_delta_refs = ctx.hypotheses.get_active_linked_refs("influence_delta")
    all_deltas = extract_influence_model_assumptions()
    unreviewed_deltas = [
        d for d in all_deltas if d["linked_ref"] not in active_delta_refs
    ]
    unlinked_claims = ctx.hypotheses.get_unlinked_claims()
    return {
        "hypotheses": hyps,
        "unreviewed_deltas": unreviewed_deltas,
        "unlinked_claims": unlinked_claims,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Causal Hypotheses page."""
    import streamlit as st

    st.header("Causal Hypothesis Registry")
    render_page_guide("hypotheses")
    render_term_help("Hypothesis")
    st.caption(
        "Every assumed relationship (influence deltas, signposts, claims, simulation parameters) is a named, "
        "versioned hypothesis. Association tests are labeled 'association, not causation'."
    )

    ov = load_hypotheses_overview(ctx)
    hyps = ov["hypotheses"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Hypotheses", len(hyps))
    c2.metric("Active", sum(1 for h in hyps if h["status"] == "active"))
    c3.metric("Unreviewed Influence Deltas", len(ov["unreviewed_deltas"]))
    c4.metric("Unlinked Claims", len(ov["unlinked_claims"]))

    with st.expander("Manage Hypotheses (Add, Activate, Test)", expanded=False):
        st.caption(
            "Guideline: New hypotheses start as 'proposed'. Only human-activated ('active') hypotheses authorize influence deltas or signpost evaluations."
        )
        t_add, t_act, t_tst = st.tabs(
            ["Add Proposed Hypothesis", "Activate / Retire", "Run Association Test"]
        )
        with t_add:
            h_key = st.text_input("Hypothesis key (unique)", key="hyp_add_key")
            h_title = st.text_input("Title", key="hyp_add_title")
            c1, c2, c3 = st.columns(3)
            with c1:
                h_ctype = st.selectbox(
                    "Cause type",
                    ["indicator", "signal_category", "parameter", "event"],
                    key="hyp_add_ct",
                )
                h_cref = st.text_input("Cause ref", key="hyp_add_cr")
            with c2:
                h_etype = st.selectbox(
                    "Effect type",
                    ["parameter", "indicator", "signal_category", "event"],
                    key="hyp_add_et",
                )
                h_eref = st.text_input("Effect ref", key="hyp_add_er")
            with c3:
                h_dir = st.selectbox(
                    "Direction",
                    ["increases", "decreases", "shifts", "unclear"],
                    key="hyp_add_dir",
                )
                h_auth = st.text_input("Author", key="hyp_add_auth")
            h_ev = st.selectbox(
                "Evidence basis",
                ["empirical_association", "literature", "assumption"],
                key="hyp_add_ev",
            )
            from interface.safeguards import (
                assert_writable_db,
                is_demo_db,
                require_acting_person,
                require_confirmation,
            )

            h_add_confirm = st.checkbox(
                "Confirm: add proposed hypothesis", key="hyp_add_confirm"
            )
            if st.button(
                "Add Proposed Hypothesis",
                key="hyp_add_btn",
                disabled=is_demo_db(ctx.db_path),
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(h_auth, "adding a proposed hypothesis")
                    require_confirmation(h_add_confirm, "adding a proposed hypothesis")
                except Exception as exc:
                    st.error(str(exc))
                    return
                if not h_key.strip() or not h_title.strip() or not h_auth.strip():
                    st.warning("Key, Title, and Author are required.")
                else:
                    try:
                        ctx.hypotheses.create_hypothesis(
                            hypothesis_key=h_key.strip(),
                            title=h_title.strip(),
                            cause_type=h_ctype,
                            cause_ref=h_cref.strip(),
                            effect_type=h_etype,
                            effect_ref=h_eref.strip(),
                            direction=h_dir,
                            evidence_basis=h_ev,
                            author=h_auth.strip(),
                        )
                        st.success("Added proposed hypothesis.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        with t_act:
            if hyps:
                h_map = {
                    f"{h['hypothesis_key']} (v{h['version']}, {h['status']})": str(
                        h["id"]
                    )
                    for h in hyps
                }
                sel_h = st.selectbox(
                    "Select hypothesis", list(h_map.keys()), key="hyp_act_sel"
                )
                h_rev = st.text_input("Human reviewer", key="hyp_act_rev")
                h_mech = st.text_input(
                    "Mechanism (required to activate)", key="hyp_act_mech"
                )
                h_rat = st.text_input(
                    "Rationale (required to activate/retire)", key="hyp_act_rat"
                )
                h_act_confirm = st.checkbox(
                    "Confirm: change hypothesis status", key="hyp_act_confirm"
                )
                ca, cr = st.columns(2)
                with ca:
                    if st.button(
                        "Activate Hypothesis",
                        key="hyp_act_btn",
                        disabled=is_demo_db(ctx.db_path),
                    ):
                        try:
                            assert_writable_db(ctx.db_path)
                            require_acting_person(h_rev, "activating a hypothesis")
                            require_confirmation(
                                h_act_confirm, "activating a hypothesis"
                            )
                        except Exception as exc:
                            st.error(str(exc))
                            return
                        if not h_rev.strip():
                            st.warning("Human reviewer name is required.")
                        else:
                            try:
                                ctx.hypotheses.activate_hypothesis(
                                    h_map[sel_h],
                                    author=h_rev.strip(),
                                    mechanism=h_mech.strip() or None,
                                    rationale=h_rat.strip() or None,
                                )
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                with cr:
                    if st.button(
                        "Retire Hypothesis",
                        key="hyp_ret_btn",
                        disabled=is_demo_db(ctx.db_path),
                    ):
                        try:
                            assert_writable_db(ctx.db_path)
                            require_acting_person(h_rev, "retiring a hypothesis")
                            require_confirmation(h_act_confirm, "retiring a hypothesis")
                        except Exception as exc:
                            st.error(str(exc))
                            return
                        if not h_rev.strip():
                            st.warning("Human reviewer name is required.")
                        else:
                            try:
                                ctx.hypotheses.retire_hypothesis(
                                    h_map[sel_h],
                                    author=h_rev.strip(),
                                    rationale=h_rat.strip() or "Retired via UI",
                                )
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
        with t_tst:
            if hyps:
                h_tmap = {
                    f"{h['hypothesis_key']} (v{h['version']})": str(h["id"])
                    for h in hyps
                }
                sel_ht = st.selectbox(
                    "Hypothesis to test", list(h_tmap.keys()), key="hyp_tst_sel"
                )
                h_tst_actor = st.text_input(
                    "Acting person's name (required)", value="", key="hyp_tst_actor"
                )
                h_tst_confirm = st.checkbox(
                    "Confirm: run and persist association test", key="hyp_tst_confirm"
                )
                if st.button(
                    "Run Association Test",
                    key="hyp_tst_btn",
                    disabled=is_demo_db(ctx.db_path),
                ):
                    try:
                        assert_writable_db(ctx.db_path)
                        require_acting_person(
                            h_tst_actor, "running a hypothesis association test"
                        )
                        require_confirmation(
                            h_tst_confirm, "running a hypothesis association test"
                        )
                    except Exception as exc:
                        st.error(str(exc))
                        return
                    from analysis.hypothesis_tests import (
                        run_hypothesis_association_test,
                    )

                    res = run_hypothesis_association_test(
                        ctx.hypotheses,
                        h_tmap[sel_ht],
                        indicator_repository=ctx.indicators,
                    )
                    st.json(res)

    st.subheader("Registered Hypotheses")
    if hyps:
        rows = [
            {
                "key": h["hypothesis_key"],
                "version": h["version"],
                "title": h["title"],
                "status": h["status"],
                "author": h["author"],
                "evidence_basis": h["evidence_basis"],
                "links": ", ".join(
                    f"{lnk['linked_type']}:{lnk['linked_ref']}"
                    for lnk in (h.get("links") or [])
                ),
                "latest_test": (
                    f"{h['latest_test']['result_label']} (lag={h['latest_test']['lag']}, association, not causation)"
                    if h.get("latest_test")
                    else "not tested"
                ),
            }
            for h in hyps
        ]
        st.dataframe(rows, width="stretch")
    else:
        st.info("No hypotheses registered yet.")

    st.subheader(
        "Influence Deltas Without an Active Hypothesis (Assumption Not Yet Reviewed)"
    )
    if ov["unreviewed_deltas"]:
        st.dataframe(ov["unreviewed_deltas"], width="stretch")
    else:
        st.success("All influence deltas are covered by active hypotheses.")

    st.subheader("Claims Without a Hypothesis Link")
    if ov["unlinked_claims"]:
        st.dataframe(ov["unlinked_claims"], width="stretch")
    else:
        st.success("All registered claims are linked to a hypothesis.")
