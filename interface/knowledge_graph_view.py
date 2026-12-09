"""Local Streamlit view for OASIOS Knowledge Graph (entities, mentions, co-mentions, provenance)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from interface import ServiceContext
from interface.ui_guides import render_page_guide
from signal_intelligence.knowledge_graph import KnowledgeGraphService


def load_kg_overview(
    ctx: ServiceContext,
    *,
    entity_query: Optional[str] = None,
    min_sources: int = 2,
) -> dict[str, Any]:
    """Load Knowledge Graph entities, pending mentions, co-mentions, and optional entity hits."""
    svc = KnowledgeGraphService(ctx.database)
    entities = svc.repository.list_entities()
    pending = svc.repository.list_mentions(resolution_status="pending_review")
    co_mentions = svc.query_co_mentioned_entities(min_independent_sources=min_sources)
    signals_for_entity = (
        svc.query_signals_for_entity(entity_query) if entity_query else []
    )
    scenarios_for_entity = (
        svc.query_scenarios_for_entity(entity_query) if entity_query else []
    )
    return {
        "entities": entities,
        "pending_mentions": pending,
        "co_mentions": co_mentions,
        "signals_for_entity": signals_for_entity,
        "scenarios_for_entity": scenarios_for_entity,
    }


def build_kg_graph_data(
    ctx: ServiceContext,
    *,
    entity_query: Optional[str] = None,
    include_pending: bool = False,
    max_signals: int = 30,
) -> dict[str, Any]:
    """Build node/edge lists for visualizing entities, signals, scenarios, and reviewed relations."""
    svc = KnowledgeGraphService(ctx.database)
    repo = svc.repository
    mentions = repo.list_mentions(
        entity_id=(
            repo.get_entity(entity_query)["id"]
            if entity_query and repo.get_entity(entity_query)
            else None
        ),
        verified_only=not include_pending,
    )
    relations = repo.list_relations()

    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    signal_ids_seen: set[str] = set()

    for m in mentions:
        if m.get("resolution_status") == "rejected":
            continue
        eid = str(m["entity_id"])
        nodes.setdefault(
            f"entity:{eid}",
            {
                "id": f"entity:{eid}",
                "kind": "entity",
                "entity_type": m.get("entity_type"),
                "label": m.get("entity_name") or eid,
            },
        )
        if m.get("signal_id") and (
            len(signal_ids_seen) < max_signals or str(m["signal_id"]) in signal_ids_seen
        ):
            sid = str(m["signal_id"])
            signal_ids_seen.add(sid)
            sig = ctx.signals.get_by_id(sid)
            s_label = (sig.get("title") if sig else sid)[:40]
            nodes.setdefault(
                f"signal:{sid}",
                {
                    "id": f"signal:{sid}",
                    "kind": "signal",
                    "entity_type": "signal",
                    "label": s_label,
                },
            )
            edges.append(
                {
                    "source": f"entity:{eid}",
                    "target": f"signal:{sid}",
                    "edge_type": "mention",
                    "verified": bool(m.get("verified")),
                    "assessed_by": m.get("assessed_by"),
                }
            )

    if entity_query:
        for sc in svc.query_scenarios_for_entity(
            entity_query, include_pending=include_pending
        ):
            sc_id = str(sc["scenario_id"])
            nodes.setdefault(
                f"scenario:{sc_id}",
                {
                    "id": f"scenario:{sc_id}",
                    "kind": "scenario",
                    "entity_type": "scenario",
                    "label": str(sc.get("scenario_title") or sc_id)[:40],
                },
            )
            for ls in sc.get("linked_signals") or []:
                sig_node = f"signal:{ls['signal_id']}"
                if sig_node in nodes:
                    edges.append(
                        {
                            "source": sig_node,
                            "target": f"scenario:{sc_id}",
                            "edge_type": "scenario_signal",
                            "verified": bool(ls.get("verified")),
                            "assessed_by": ls.get("assessed_by"),
                        }
                    )

    for rel in relations:
        fn = f"entity:{rel['from_entity_id']}"
        tn = f"entity:{rel['to_entity_id']}"
        nodes.setdefault(
            fn,
            {
                "id": fn,
                "kind": "entity",
                "entity_type": rel.get("from_type"),
                "label": rel.get("from_name") or fn,
            },
        )
        nodes.setdefault(
            tn,
            {
                "id": tn,
                "kind": "entity",
                "entity_type": rel.get("to_type"),
                "label": rel.get("to_name") or tn,
            },
        )
        edges.append(
            {
                "source": fn,
                "target": tn,
                "edge_type": str(rel.get("relation_type") or "relation"),
                "verified": True,
                "assessed_by": rel.get("assessed_by"),
            }
        )

    if not nodes:
        for ent in repo.list_entities():
            eid = str(ent["id"])
            nodes[f"entity:{eid}"] = {
                "id": f"entity:{eid}",
                "kind": "entity",
                "entity_type": ent.get("type"),
                "label": ent.get("canonical_name") or eid,
            }

    return {"nodes": list(nodes.values()), "edges": edges}


def _render_kg_graph(graph_data: dict[str, Any]) -> None:
    import math

    import streamlit as st

    nodes = graph_data.get("nodes") or []
    edges = graph_data.get("edges") or []
    if not nodes:
        st.info(
            "No graph nodes to display yet. Extract mentions or select an entity first."
        )
        return

    # Deterministic circular layout grouped by kind
    pos: dict[str, tuple[float, float]] = {}
    n_total = len(nodes)
    for idx, node in enumerate(nodes):
        angle = (2.0 * math.pi * idx) / max(1, n_total)
        radius = (
            1.0
            if node["kind"] == "entity"
            else (1.8 if node["kind"] == "signal" else 2.5)
        )
        pos[node["id"]] = (radius * math.cos(angle), radius * math.sin(angle))

    try:
        import plotly.graph_objects as go

        fig = go.Figure()
        for e in edges:
            x0, y0 = pos[e["source"]]
            x1, y1 = pos[e["target"]]
            fig.add_trace(
                go.Scatter(
                    x=[x0, x1, None],
                    y=[y0, y1, None],
                    mode="lines",
                    line={
                        "width": 1.5 if e["verified"] else 1.0,
                        "dash": "solid" if e["verified"] else "dot",
                        "color": "#888" if e["verified"] else "#cc7722",
                    },
                    hoverinfo="none",
                    showlegend=False,
                )
            )
        kind_colors = {"entity": "#1f77b4", "signal": "#2ca02c", "scenario": "#9467bd"}
        for kind in ("entity", "signal", "scenario"):
            sub = [n for n in nodes if n["kind"] == kind]
            if not sub:
                continue
            fig.add_trace(
                go.Scatter(
                    x=[pos[n["id"]][0] for n in sub],
                    y=[pos[n["id"]][1] for n in sub],
                    mode="markers+text",
                    text=[n["label"] for n in sub],
                    textposition="top center",
                    marker={
                        "size": 12 if kind == "entity" else 9,
                        "color": kind_colors[kind],
                    },
                    name=kind.capitalize(),
                )
            )
        fig.update_layout(
            height=480,
            margin={"l": 10, "r": 10, "t": 20, "b": 10},
            xaxis={"visible": False},
            yaxis={"visible": False},
        )
        st.plotly_chart(fig, width="stretch")
    except ImportError:
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(6.5, 4.5))
        for e in edges:
            x0, y0 = pos[e["source"]]
            x1, y1 = pos[e["target"]]
            ax.plot(
                [x0, x1],
                [y0, y1],
                linestyle="-" if e["verified"] else ":",
                color="gray",
                alpha=0.6,
            )
        for n in nodes:
            x, y = pos[n["id"]]
            ax.scatter([x], [y], s=50)
            ax.annotate(n["label"], (x, y), fontsize=7)
        ax.axis("off")
        st.pyplot(fig)


def render(ctx: ServiceContext) -> None:
    """Render the Knowledge Graph page with brief descriptions for every action and table."""
    import streamlit as st

    st.header("Knowledge Graph")
    render_page_guide("knowledge_graph")
    st.caption(
        "Links labs, models, chips, laws, and benchmarks to signals, indicators, and scenarios."
    )

    svc = KnowledgeGraphService(ctx.database)

    st.subheader("Commands")
    col1, col2 = st.columns(2)
    with col1:
        st.caption(
            "**Extract Mentions (Dry-Run):** Scans non-excluded signals with rule-based matching "
            "and reports how many resolved and pending_review mentions would be created without mutating the database."
        )
        if st.button("Preview KG Extraction (Dry-Run)", key="kg_dry_run_btn"):
            sigs = ctx.signals.get_all(include_excluded=False, reviewed_only=False)
            summary = svc.extract_from_signals(sigs, dry_run=True)
            st.json(summary)
        st.caption(
            "**Extract & Save Mentions:** Creates a `.bak-<timestamp>` backup, seeds entities, "
            "and persists rule-based mentions so they appear in the graph and tables."
        )
        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )

        kg_actor = st.text_input(
            "Acting person's name (required)", value="", key="kg_ext_actor"
        )
        kg_confirm = st.checkbox(
            "Confirm: extract and save mentions", key="kg_ext_confirm"
        )
        if st.button(
            "Extract & Save Mentions",
            key="kg_apply_btn",
            disabled=is_demo_db(ctx.db_path),
        ):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(kg_actor, "extracting and saving mentions")
                require_confirmation(kg_confirm, "extracting and saving mentions")
            except Exception as exc:
                st.error(str(exc))
                return
            import shutil
            from datetime import datetime, timezone

            db_p = Path(str(ctx.database.database_path))
            if db_p.exists():
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                shutil.copy2(db_p, db_p.with_name(f"{db_p.name}.bak-{ts}"))
            sigs = ctx.signals.get_all(include_excluded=False, reviewed_only=False)
            summary = svc.extract_from_signals(sigs, dry_run=False)
            st.success(
                f"Extracted {summary['new_mentions_total']} new mentions "
                f"({summary['new_resolved']} resolved, {summary['new_pending_review']} pending_review)."
            )
            st.rerun()
    with col2:
        entity_q = st.text_input(
            "Query Entity (ID, canonical name, or alias)",
            placeholder="e.g., OpenAI, NVIDIA H100, EU AI Act",
            help="Finds verified signals and linked scenarios mentioning this entity.",
            key="kg_entity_q",
        )

    ov = load_kg_overview(ctx, entity_query=entity_q.strip() or None)

    st.subheader("Knowledge Graph Visualization")
    st.caption(
        "Interactive node-link graph of entities (blue), signals (green), and linked scenarios (purple). "
        "Solid lines are verified rule/human edges; dotted lines (when toggled) are unverified pending_review edges."
    )
    show_pending_graph = st.checkbox(
        "Include pending_review edges (unverified)", value=False, key="kg_graph_pending"
    )
    graph_data = build_kg_graph_data(
        ctx,
        entity_query=entity_q.strip() or None,
        include_pending=show_pending_graph,
    )
    _render_kg_graph(graph_data)

    if entity_q.strip():
        st.subheader(f"Signals Mentioning '{entity_q.strip()}'")
        st.caption(
            "Verified signal mentions (excludes unreviewed LLM-only matches and excluded signals)."
        )
        if ov["signals_for_entity"]:
            st.dataframe(ov["signals_for_entity"], width="stretch")
        else:
            st.info("No verified signals found for this entity.")

        st.subheader(f"Scenarios Linked to '{entity_q.strip()}'")
        st.caption(
            "Scenarios connected via scenario_signals -> signals -> entity_mentions provenance."
        )
        if ov["scenarios_for_entity"]:
            st.dataframe(ov["scenarios_for_entity"], width="stretch")
        else:
            st.info("No linked scenarios found for this entity.")

    st.subheader("Registered Entities")
    st.caption(
        "Canonical entities (lab, model, chip, law, benchmark) with external Wikidata IDs and alias lists."
    )
    if ov["entities"]:
        st.dataframe(
            [
                {
                    "id": e["id"],
                    "type": e["type"],
                    "canonical_name": e["canonical_name"],
                    "external_id": e.get("external_id"),
                    "aliases": ", ".join(e.get("aliases") or []),
                }
                for e in ov["entities"]
            ],
            width="stretch",
        )
    else:
        st.info(
            "No entities seeded yet. Run `python main.py kg extract --apply` to seed from config/entities.yaml."
        )

    st.subheader("Cross-Source Co-Mentions")
    st.caption(
        "Entity pairs co-mentioned in the same signal across >= 2 independent sources. "
        "Co-mention is not corroboration or a causal relation."
    )
    if ov["co_mentions"]:
        st.dataframe(ov["co_mentions"], width="stretch")
    else:
        st.info("No cross-source co-mentions recorded yet.")

    st.subheader("Pending Mention Review Queue")
    st.caption(
        "Ambiguous rule matches and LLM-proposed mentions awaiting human approval or rejection."
    )
    if ov["pending_mentions"]:
        st.dataframe(ov["pending_mentions"], width="stretch")
        reviewer = st.text_input("Reviewer name", key="kg_reviewer_name")
        mention_opts = {
            f"{m['entity_name']} | {m['matched_text']} ({m['id'][:8]})": m["id"]
            for m in ov["pending_mentions"][:50]
        }
        sel_m = st.selectbox(
            "Select pending mention", list(mention_opts.keys()), key="kg_pend_sel"
        )
        kg_rev_confirm = st.checkbox(
            "Confirm: review pending mention", key="kg_rev_confirm"
        )
        c_app, c_rej = st.columns(2)
        with c_app:
            if st.button(
                "Approve Mention", key="kg_app_btn", disabled=is_demo_db(ctx.db_path)
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(reviewer, "approving a mention")
                    require_confirmation(kg_rev_confirm, "approving a mention")
                except Exception as exc:
                    st.error(str(exc))
                    return
                if not reviewer.strip():
                    st.warning("Enter a Reviewer name before approving a mention.")
                else:
                    try:
                        svc.review_mention(
                            mention_id=mention_opts[sel_m],
                            resolution_status="resolved",
                            reviewer=reviewer.strip(),
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        with c_rej:
            if st.button(
                "Reject Mention", key="kg_rej_btn", disabled=is_demo_db(ctx.db_path)
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(reviewer, "rejecting a mention")
                    require_confirmation(kg_rev_confirm, "rejecting a mention")
                except Exception as exc:
                    st.error(str(exc))
                    return
                if not reviewer.strip():
                    st.warning("Enter a Reviewer name before rejecting a mention.")
                else:
                    try:
                        svc.review_mention(
                            mention_id=mention_opts[sel_m],
                            resolution_status="rejected",
                            reviewer=reviewer.strip(),
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
    else:
        st.info("No mentions in pending_review state.")
