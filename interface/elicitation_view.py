"""Local Streamlit view for expert elicitation and Delphi rounds (no email or network calls)."""

from __future__ import annotations

import json
from typing import Any

from analysis.elicitation import aggregate_round_question, export_round_results
from database.repositories.elicitation_repository import ElicitationRepository
from interface import ServiceContext
from analysis.chart_builders import build_elicitation_responses_shell
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide


def load_elicitation_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load panels, members, rounds, and questions for the local Elicitation page."""
    repo = ElicitationRepository(ctx.database)
    panels = repo.list_panels()
    selected_panel = panels[0] if panels else None
    members = repo.list_members(str(selected_panel["id"])) if selected_panel else []
    rounds = repo.list_rounds(str(selected_panel["id"])) if selected_panel else []
    questions = repo.list_questions(str(selected_panel["id"])) if selected_panel else []
    return {
        "panels": panels,
        "members": members,
        "rounds": rounds,
        "questions": questions,
    }


def render(ctx: ServiceContext) -> None:
    """Render the local Expert Elicitation & Delphi page."""
    import streamlit as st

    st.header("Expert Elicitation & Delphi Rounds")
    render_page_guide("elicitation")
    st.caption(
        "Anonymous, append-only local elicitation. "
        "Human and LLM responses are reported separately; LLM panelists are not independent confirmation."
    )

    repo = ElicitationRepository(ctx.database)
    panels = repo.list_panels()
    if not panels:
        st.info(
            "No elicitation panels created yet. Use CLI `elicit create-panel` or create one below."
        )

    with st.expander("Create Panel", expanded=not bool(panels)):
        p_name = st.text_input("Panel name", key="elicit_panel_name")
        p_desc = st.text_input("Description", key="elicit_panel_desc")
        if st.button("Create Panel", key="elicit_create_panel_btn") and p_name.strip():
            repo.create_panel(name=p_name.strip(), description=p_desc.strip())
            st.rerun()

    if not panels:
        return

    panel_map = {str(p["name"]): p for p in panels}
    chosen_name = st.selectbox(
        "Select Panel", list(panel_map.keys()), key="elicit_panel_sel"
    )
    panel = panel_map[chosen_name]
    panel_id = str(panel["id"])

    members = repo.list_members(panel_id)
    rounds = repo.list_rounds(panel_id)
    questions = repo.list_questions(panel_id)
    elicit_chart = build_elicitation_responses_shell(
        {"n_respondents": len(members)},
        {"scope": f"panel {chosen_name}"},
    )
    render_chart_result(st, elicit_chart, key="elicit_responses_shell")

    with st.expander(
        "Panel Setup: Add Members, Questions & Rounds",
        expanded=not (members and questions and rounds),
    ):
        st.caption(
            "Guideline: Register pseudonymous panelists (`human` vs. `llm` kept separate), add probability questions, and open a round before collecting responses."
        )
        t_m, t_q, t_r = st.tabs(["Add Member", "Add Question", "Open / Close Round"])
        with t_m:
            m_pseudo = st.text_input(
                "Pseudonymous ID (e.g., Expert-A)", key="elicit_m_pseudo"
            )
            m_type = st.selectbox("Member type", ["human", "llm"], key="elicit_m_type")
            if st.button("Add Member", key="elicit_add_m_btn") and m_pseudo.strip():
                repo.add_member(
                    panel_id=panel_id,
                    pseudonymous_id=m_pseudo.strip(),
                    member_type=m_type,
                )
                st.success(f"Added member {m_pseudo.strip()}.")
                st.rerun()
        with t_q:
            q_text = st.text_input(
                "Question text (binary/probability)", key="elicit_q_text"
            )
            if st.button("Add Question", key="elicit_add_q_btn") and q_text.strip():
                repo.add_question(panel_id=panel_id, question_text=q_text.strip())
                st.success("Added question.")
                st.rerun()
        with t_r:
            next_num = (
                max((int(r.get("round_number") or 0) for r in rounds), default=0) + 1
            )
            if st.button(f"Open Round {next_num}", key="elicit_open_r_btn"):
                repo.create_round(panel_id=panel_id, round_number=next_num)
                st.success(f"Opened Round {next_num}.")
                st.rerun()

    st.subheader("Submit Response (Append-Only)")
    st.caption(
        "Guideline: Select an open round, question, and pseudonymous respondent. Submitted probabilities and rationales are append-only."
    )
    open_rounds = [r for r in rounds if r.get("status") == "open"]
    if open_rounds and questions and members:
        r_map = {f"Round {r['round_number']}": r for r in open_rounds}
        q_map = {str(q["question_text"])[:70]: q for q in questions}
        m_map = {f"{m['pseudonymous_id']} ({m['member_type']})": m for m in members}

        sel_r = st.selectbox("Round", list(r_map.keys()), key="elicit_r_sel")
        sel_q = st.selectbox("Question", list(q_map.keys()), key="elicit_q_sel")
        sel_m = st.selectbox(
            "Respondent (pseudonymous)", list(m_map.keys()), key="elicit_m_sel"
        )
        prob = st.number_input(
            "Probability (0.0 - 1.0)",
            min_value=0.0,
            max_value=1.0,
            value=0.5,
            step=0.05,
        )
        rationale = st.text_area("Rationale", key="elicit_rationale")
        if st.button("Submit Response", key="elicit_submit_btn"):
            repo.submit_response(
                round_id=str(r_map[sel_r]["id"]),
                question_id=str(q_map[sel_q]["id"]),
                member_id=str(m_map[sel_m]["id"]),
                probability=float(prob),
                rationale=rationale,
            )
            st.success("Response recorded (append-only).")
    else:
        st.info("Add members, questions, and an open round to submit responses.")

    st.subheader("Round Aggregation & Export")
    if rounds and questions:
        all_r_map = {f"Round {r['round_number']} ({r['status']})": r for r in rounds}
        sel_agg_r = st.selectbox(
            "Inspect Round", list(all_r_map.keys()), key="elicit_agg_r"
        )
        rnd_id = str(all_r_map[sel_agg_r]["id"])
        for q in questions:
            agg = aggregate_round_question(
                repo, round_id=rnd_id, question_id=str(q["id"])
            )
            st.markdown(f"**{q['question_text']}**")
            st.json(agg)
        exported = export_round_results(repo, panel_id=panel_id, round_id=rnd_id)
        st.download_button(
            "Export Anonymized Round JSON",
            data=json.dumps(exported, indent=2, ensure_ascii=False),
            file_name=f"elicitation_round_{rnd_id[:8]}.json",
            mime="application/json",
        )
