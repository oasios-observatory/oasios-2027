"""Scenario browsing, Multi-ASI filtering, Strategic Configuration inspector, and visualizations."""

from __future__ import annotations

import statistics
from collections import Counter
from typing import Any, Optional

from analysis.multi_asi_helpers import extract_multi_asi_block
from analysis.narrative_qualitative_audit import extract_named_asi_systems
from interface import ServiceContext
from interface.ui_guides import render_page_guide
from tools.audit_multi_asi import classify_narrative_multi_asi

_NOT_SPECIFIED = "not specified"


def _display_status(status: Optional[str]) -> str:
    raw = str(status or "draft").strip().lower()
    if raw == "validated":
        return "well-formed"
    return raw


def load_scenarios_list(
    ctx: ServiceContext,
    *,
    experiment_id: Optional[str] = None,
    method_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
    search_text: Optional[str] = None,
    takeoff_filter: Optional[str] = None,
    min_horizon: Optional[int] = None,
    max_horizon: Optional[int] = None,
    min_signals: int = 0,
    seed_filter: Optional[int] = None,
    multi_asi_filter: Optional[str] = None,
    schema_version_filter: Optional[str] = None,
    number_of_asis_filter: Optional[str] = None,
    capability_distribution_filter: Optional[str] = None,
    inter_asi_alignment_filter: Optional[str] = None,
    inter_asi_interaction_filter: Optional[str] = None,
    control_structure_filter: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Load scenario summaries enriched with horizon, narrative depth, signal counts, and multi_asi fields."""
    if experiment_id and experiment_id != "all":
        scenarios = ctx.scenarios.get_by_experiment(experiment_id)
    elif status_filter and status_filter not in ("all", "pending"):
        scenarios = ctx.scenarios.get_by_status(status_filter)
    else:
        scenarios = ctx.scenarios.get_all()

    from parameter_engine.parameter_mapper import ParameterMapper

    _mapper = ParameterMapper()
    pset_cache = {str(p["id"]): p for p in ctx.parameters.get_all()}

    rows: list[dict[str, Any]] = []
    for sc in scenarios:
        if sc.get("excluded"):
            continue
        if (
            method_filter
            and method_filter != "all"
            and sc.get("generation_method") != method_filter
        ):
            continue
        sc_status = sc.get("status") or sc.get("validation_status") or "draft"
        if status_filter == "pending":
            if sc_status not in ("pending", "draft"):
                continue
        elif status_filter and status_filter != "all" and sc_status != status_filter:
            continue

        assembled = (sc.get("assembled_data") or {}).get("scenario") or {}
        structured = sc.get("structured_data") or {}
        pset_row = pset_cache.get(str(sc.get("parameter_set_id") or "")) or {}
        pset_params = pset_row.get("parameters") or {}

        schema_ver = str(
            sc.get("schema_version") or pset_row.get("schema_version") or "1.0"
        )
        if (
            schema_version_filter
            and schema_version_filter != "all"
            and schema_ver != schema_version_filter
        ):
            continue

        m_block = extract_multi_asi_block(sc, pset_cache)
        has_multi_block = isinstance(m_block, dict) and bool(m_block)
        num_asis = (
            str(m_block.get("number_of_asis") or _NOT_SPECIFIED)
            if has_multi_block
            else _NOT_SPECIFIED
        )
        cap_dist = (
            str(m_block.get("capability_distribution") or _NOT_SPECIFIED)
            if has_multi_block
            else _NOT_SPECIFIED
        )
        asi_align = (
            str(m_block.get("inter_asi_alignment") or _NOT_SPECIFIED)
            if has_multi_block
            else _NOT_SPECIFIED
        )
        asi_inter = (
            str(m_block.get("inter_asi_interaction") or _NOT_SPECIFIED)
            if has_multi_block
            else _NOT_SPECIFIED
        )
        ctrl_struct = (
            str(m_block.get("control_structure") or _NOT_SPECIFIED)
            if has_multi_block
            else _NOT_SPECIFIED
        )
        is_multi_asi = bool(
            has_multi_block and num_asis in ("one", "two_to_three", "many")
        )

        if multi_asi_filter == "multi_asi_only" and not is_multi_asi:
            continue
        if multi_asi_filter == "single_asi_only" and is_multi_asi:
            continue
        if (
            number_of_asis_filter
            and number_of_asis_filter != "all"
            and num_asis != number_of_asis_filter
        ):
            continue
        if (
            capability_distribution_filter
            and capability_distribution_filter != "all"
            and cap_dist != capability_distribution_filter
        ):
            continue
        if (
            inter_asi_alignment_filter
            and inter_asi_alignment_filter != "all"
            and asi_align != inter_asi_alignment_filter
        ):
            continue
        if (
            inter_asi_interaction_filter
            and inter_asi_interaction_filter != "all"
            and asi_inter != inter_asi_interaction_filter
        ):
            continue
        if (
            control_structure_filter
            and control_structure_filter != "all"
            and ctrl_struct != control_structure_filter
        ):
            continue

        horizon = assembled.get("target_horizon_years") or structured.get(
            "target_horizon_years"
        )
        emergence = (
            assembled.get("emergence_profile")
            or structured.get("emergence_profile")
            or {}
        )
        takeoff_speed = emergence.get("takeoff_speed")
        if (
            (horizon is None or takeoff_speed is None)
            and isinstance(pset_params, dict)
            and pset_params
        ):
            try:
                spec = _mapper.map_to_scenario_specification(parameters=pset_params)
                if horizon is None:
                    horizon = spec.get("target_horizon_years")
                if takeoff_speed is None:
                    takeoff_speed = (spec.get("emergence_profile") or {}).get(
                        "takeoff_speed"
                    )
            except Exception:
                pass
        if horizon is None and isinstance(pset_params, dict):
            horizon = (pset_params.get("ai_capability_progression") or {}).get(
                "horizon_years"
            )
        narrative_text = sc.get("narrative") or ""
        linked_signals = len(ctx.scenarios.get_signals(str(sc["id"])))

        if seed_filter is not None and sc.get("random_seed") != seed_filter:
            continue
        if (
            takeoff_filter
            and takeoff_filter != "all"
            and (takeoff_speed or "unknown") != takeoff_filter
        ):
            continue
        if min_horizon is not None and (horizon is None or int(horizon) < min_horizon):
            continue
        if max_horizon is not None and (horizon is None or int(horizon) > max_horizon):
            continue
        if min_signals > 0 and linked_signals < min_signals:
            continue
        if search_text and search_text.strip():
            q = search_text.strip().lower()
            haystack = " ".join(
                [
                    str(sc.get("id") or ""),
                    str(sc.get("title") or ""),
                    str(sc.get("summary") or ""),
                    narrative_text,
                ]
            ).lower()
            if q not in haystack:
                continue

        rows.append(
            {
                "id": str(sc["id"]),
                "experiment_id": sc.get("experiment_id"),
                "parameter_set_id": sc.get("parameter_set_id"),
                "title": sc.get("title") or "(untitled)",
                "generation_method": sc.get("generation_method") or "unknown",
                "is_multi_asi": is_multi_asi,
                "schema_version": schema_ver,
                "number_of_asis": num_asis,
                "capability_distribution": cap_dist,
                "inter_asi_alignment": asi_align,
                "inter_asi_interaction": asi_inter,
                "control_structure": ctrl_struct,
                "status": sc_status,
                "validation_status": sc_status,
                "display_status": _display_status(sc_status),
                "random_seed": sc.get("random_seed"),
                "horizon_years": horizon,
                "target_horizon_years": horizon,
                "takeoff_speed": takeoff_speed,
                "narrative_chars": len(narrative_text),
                "linked_signals": linked_signals,
                "model_name": sc.get("model_name"),
                "model_version": sc.get("model_version"),
                "created_at": sc.get("created_at"),
            }
        )
    return rows


def load_scenario_detail(
    ctx: ServiceContext, scenario_id: str
) -> Optional[dict[str, Any]]:
    """Load full scenario payload, linked signals, validation history, and Strategic Configuration."""
    sc = ctx.scenarios.get_by_id(scenario_id)
    if sc is None:
        return None
    signals = ctx.scenarios.get_signals(scenario_id)
    validations = ctx.scenarios.get_validation_results(scenario_id)

    pset = (
        ctx.parameters.get_by_id(str(sc.get("parameter_set_id") or ""))
        if sc.get("parameter_set_id")
        else None
    )
    pset_cache = (
        {str(pset["id"]): pset} if isinstance(pset, dict) and pset.get("id") else {}
    )
    m_block = extract_multi_asi_block(sc, pset_cache)
    has_block = isinstance(m_block, dict) and bool(m_block)

    narrative_text = str(sc.get("narrative") or "")
    assembled = (sc.get("assembled_data") or {}).get("scenario") or {}
    arcs = assembled.get("narrative_arcs") or {}
    combined_text = "\n".join(
        [
            str(sc.get("title") or ""),
            str(sc.get("summary") or assembled.get("executive_summary") or ""),
            narrative_text,
            *(str(v) for v in arcs.values() if isinstance(v, str)),
        ]
    )
    system_names = extract_named_asi_systems(combined_text)
    entity_check = classify_narrative_multi_asi(combined_text)

    composed = (
        ctx.scenarios.get_composed_info(scenario_id)
        if hasattr(ctx.scenarios, "get_composed_info")
        else None
    )
    gen_meta = (pset or {}).get("generation_metadata") or {}
    matrix_version = (
        sc.get("matrix_version")
        or gen_meta.get("consistency_matrix_version")
        or ("2.0" if str(sc.get("schema_version") or "") == "2.0" else _NOT_SPECIFIED)
    )

    num_asis = (
        str(m_block.get("number_of_asis") or _NOT_SPECIFIED)
        if has_block
        else _NOT_SPECIFIED
    )
    expected_label = (
        "single"
        if num_asis == "one"
        else ("multiple" if num_asis in ("two_to_three", "many") else _NOT_SPECIFIED)
    )
    entity_consistent = (
        True
        if expected_label == _NOT_SPECIFIED
        else (entity_check["label"] == expected_label)
    )

    strategic_config = {
        "schema_version": str(
            sc.get("schema_version") or (pset or {}).get("schema_version") or "1.0"
        ),
        "number_of_asis": num_asis,
        "capability_distribution": (
            str(m_block.get("capability_distribution") or _NOT_SPECIFIED)
            if has_block
            else _NOT_SPECIFIED
        ),
        "inter_asi_alignment": (
            str(m_block.get("inter_asi_alignment") or _NOT_SPECIFIED)
            if has_block
            else _NOT_SPECIFIED
        ),
        "inter_asi_interaction": (
            str(m_block.get("inter_asi_interaction") or _NOT_SPECIFIED)
            if has_block
            else _NOT_SPECIFIED
        ),
        "control_structure": (
            str(m_block.get("control_structure") or _NOT_SPECIFIED)
            if has_block
            else _NOT_SPECIFIED
        ),
        "system_names_in_narrative": system_names,
        "composed_parents": (composed or {}).get("parent_ids"),
        "composition_rule": (composed or {}).get("rule_version"),
        "matrix_version": str(matrix_version),
        "entity_count_validator": {
            "narrative_label": entity_check["label"],
            "expected_label": expected_label,
            "consistent": entity_consistent,
            "matched_rules": entity_check["all_rules"],
        },
    }

    validator_breakdown: list[dict[str, Any]] = []
    for vr in validations:
        if not isinstance(vr, dict):
            continue
        vname = str(vr.get("validator_name") or "validator")
        stage = str(vr.get("validation_stage") or "unknown")
        meta = vr.get("execution_metadata") or {}
        iteration = meta.get(
            "iteration", meta.get("attempt", meta.get("correction_attempts", 0))
        )
        errs = vr.get("errors") or []
        warns = vr.get("warnings") or []
        for msg in errs:
            validator_breakdown.append(
                {
                    "validator_name": vname,
                    "stage": stage,
                    "passed": bool(vr.get("passed")),
                    "iteration": iteration,
                    "severity": "error",
                    "message": str(msg),
                }
            )
        for msg in warns:
            validator_breakdown.append(
                {
                    "validator_name": vname,
                    "stage": stage,
                    "passed": bool(vr.get("passed")),
                    "iteration": iteration,
                    "severity": "warning",
                    "message": str(msg),
                }
            )
        if not errs and not warns:
            validator_breakdown.append(
                {
                    "validator_name": vname,
                    "stage": stage,
                    "passed": bool(vr.get("passed")),
                    "iteration": iteration,
                    "severity": "info",
                    "message": "passed" if vr.get("passed") else "failed",
                }
            )

    return {
        "scenario": sc,
        "signals": signals,
        "validation_results": validations,
        "validator_breakdown": validator_breakdown,
        "strategic_configuration": strategic_config,
    }


def build_scenario_visualizations(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build datasets for the 3 scenario visualizations with readable labels."""
    status_counts: Counter[tuple[str, str]] = Counter()
    horizon_by_method_counts: Counter[str] = Counter()
    raw_horizon_rows: list[dict[str, Any]] = []
    depth_rows: list[dict[str, Any]] = []

    for r in rows:
        method = str(r.get("generation_method") or "unknown")
        raw_status = str(r.get("validation_status") or "draft").strip().lower()
        status_disp = _display_status(raw_status)
        if raw_status == "rejected":
            # Rejected scenarios are reported separately (never in well-formed counts or charts).
            continue
        status_counts[(method, status_disp)] += 1

        if isinstance(r.get("target_horizon_years"), (int, float)):
            horizon_by_method_counts[method] += 1
            raw_horizon_rows.append(
                {
                    "title": r.get("title"),
                    "generation_method": method,
                    "target_horizon_years": float(r["target_horizon_years"]),
                    "takeoff_speed": r.get("takeoff_speed") or "unknown",
                }
            )

        depth_rows.append(
            {
                "title": r.get("title"),
                "generation_method": method,
                "narrative_chars": int(r.get("narrative_chars") or 0),
                "linked_signals": int(r.get("linked_signals") or 0),
            }
        )

    horizon_rows = [
        {
            **hr,
            "method_with_n": f"{hr['generation_method']} (n={horizon_by_method_counts[hr['generation_method']]})",
        }
        for hr in raw_horizon_rows
    ]
    horizon_summary: list[dict[str, Any]] = []
    for m, cnt in sorted(horizon_by_method_counts.items()):
        vals = [
            hr["target_horizon_years"]
            for hr in raw_horizon_rows
            if hr["generation_method"] == m
        ]
        horizon_summary.append(
            {
                "generation_method": m,
                "n": cnt,
                "min_years": min(vals),
                "median_years": round(statistics.median(vals), 2),
                "max_years": max(vals),
            }
        )

    status_by_method = [
        {"generation_method": m, "status": s, "count": cnt}
        for (m, s), cnt in sorted(status_counts.items())
    ]
    return {
        "status_by_method": status_by_method,
        "horizon_distribution": horizon_rows,
        "horizon_summary": horizon_summary,
        "depth_vs_signals": depth_rows,
    }


def build_rejected_summary(
    ctx: ServiceContext, rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """Summarize rejected scenario counts and rejection rates by method and multi-ASI cell, with grouped reasons."""
    method_totals: Counter[str] = Counter()
    method_rej: Counter[str] = Counter()
    cell_totals: Counter[str] = Counter()
    cell_rej: Counter[str] = Counter()
    reason_counts: Counter[tuple[str, str]] = Counter()

    for r in rows:
        m = str(r.get("generation_method") or "unknown")
        cell = str(r.get("number_of_asis") or _NOT_SPECIFIED)
        method_totals[m] += 1
        cell_totals[cell] += 1
        if str(r.get("validation_status") or "").lower() == "rejected":
            method_rej[m] += 1
            cell_rej[cell] += 1
            v_rows = ctx.scenarios.get_validation_results(str(r["id"]))
            for vr in v_rows:
                if not isinstance(vr, dict) or vr.get("passed"):
                    continue
                vname = str(vr.get("validator_name") or "validator")
                for err in vr.get("errors") or []:
                    reason_counts[(vname, str(err))] += 1

    by_method = [
        {
            "generation_method": m,
            "rejected_count": method_rej[m],
            "total_count": tot,
            "rejection_rate": round(method_rej[m] / tot, 4) if tot else 0.0,
        }
        for m, tot in sorted(method_totals.items())
    ]
    by_cell = [
        {
            "cell": cell,
            "rejected_count": cell_rej[cell],
            "total_count": tot,
            "rejection_rate": round(cell_rej[cell] / tot, 4) if tot else 0.0,
        }
        for cell, tot in sorted(cell_totals.items())
    ]
    grouped_reasons = [
        {"validator_name": vn, "message": msg, "count": cnt}
        for (vn, msg), cnt in reason_counts.most_common()
    ]
    return {
        "total_rejected": sum(method_rej.values()),
        "by_method": by_method,
        "by_cell": by_cell,
        "grouped_reasons": grouped_reasons,
    }


def load_scenario_phase_space_items(
    ctx: ServiceContext,
    scenario_ids: Optional[Sequence[str]] = None,
) -> list[dict[str, Any]]:
    """Load scenarios joined with parameter_sets.parameters_json and linked weak-signal counts."""
    import json as _json

    id_filter = set(str(sid) for sid in scenario_ids) if scenario_ids is not None else None
    psets = {str(p["id"]): p for p in ctx.parameters.get_all()}
    items: list[dict[str, Any]] = []
    for sc in ctx.scenarios.get_all():
        sid = str(sc["id"])
        if id_filter is not None and sid not in id_filter:
            continue
        ps = psets.get(str(sc.get("parameter_set_id") or ""))
        params: dict[str, Any] = {}
        if ps:
            raw_p = ps.get("parameters")
            if raw_p is None:
                raw_p = ps.get("parameters_json")
            if raw_p is not None:
                try:
                    params = _json.loads(raw_p) if isinstance(raw_p, str) else dict(raw_p)
                except Exception:
                    params = {}
        linked_sigs = ctx.scenarios.get_signals(sid)
        items.append(
            {
                "id": sid,
                "title": sc.get("title") or "(untitled)",
                "generation_method": sc.get("generation_method") or "unknown",
                "status": sc.get("status") or "draft",
                "parameters": params,
                "linked_signals": len(linked_sigs),
                "weak_signals": [
                    str(s.get("classification") or "unclassified") for s in linked_sigs
                ],
            }
        )
    return items


def render_phase_space_explorer(
    st: Any,
    ctx: ServiceContext,
    *,
    scenario_ids: Optional[Sequence[str]] = None,
    key_prefix: str = "sc_ps",
    show_report_checkbox: bool = True,
) -> None:
    """Render interactive Scenario Phase Space axis-picker (Plotly) and optional PDF report toggle."""
    from analysis.chart_builders import (
        PHASE_SPACE_PARAMETERS,
        build_scenario_phase_space_chart,
    )
    from interface.chart_renderer import render_chart_result

    st.subheader("Scenario Phase Space Explorer")
    st.caption(
        "Map scenarios across any two parameters (categorical pairs use a jittered grid; "
        "numeric pairs use continuous axes), sized by a third parameter."
    )
    items = load_scenario_phase_space_items(ctx, scenario_ids=scenario_ids)
    all_keys = [p["key"] for p in PHASE_SPACE_PARAMETERS]
    num_keys = ["__uniform__"] + [
        p["key"] for p in PHASE_SPACE_PARAMETERS if p["type"] in ("number", "integer")
    ]
    color_keys = ["__weak_signal__"] + [
        p["key"] for p in PHASE_SPACE_PARAMETERS if p["type"] == "string"
    ]
    ws_flags = {p["key"]: bool(p.get("weak_signal")) for p in PHASE_SPACE_PARAMETERS}

    def _fmt_param(k: str) -> str:
        if k == "__uniform__":
            return "Uniform (no 3rd parameter)"
        if k == "__weak_signal__":
            return "Weak-Signal Shifted vs. Baseline"
        return f"{k} [WS]" if ws_flags.get(k) else k

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        x_param = st.selectbox(
            "X-Axis Parameter",
            all_keys,
            index=all_keys.index("asi_emergence.emergence_mode"),
            format_func=_fmt_param,
            key=f"{key_prefix}_x",
        )
    with c2:
        y_param = st.selectbox(
            "Y-Axis Parameter",
            all_keys,
            index=all_keys.index("geopolitical_competition.polarity"),
            format_func=_fmt_param,
            key=f"{key_prefix}_y",
        )
    with c3:
        size_param = st.selectbox(
            "Dot Size (3rd Parameter)",
            num_keys,
            index=num_keys.index("asi_emergence.strategic_decisiveness"),
            format_func=_fmt_param,
            key=f"{key_prefix}_size",
        )
    with c4:
        color_param = st.selectbox(
            "Color Encoding",
            color_keys,
            index=0,
            format_func=_fmt_param,
            key=f"{key_prefix}_color",
        )

    result = build_scenario_phase_space_chart(
        items,
        x_param=x_param,
        y_param=y_param,
        size_param=size_param,
        color_param=color_param,
        opts={"scope": "selected scenarios"},
    )
    render_chart_result(st, result, key=f"{key_prefix}_chart")

    st.session_state["phase_space_report_spec"] = {
        "x_param": x_param,
        "y_param": y_param,
        "size_param": size_param,
        "color_param": color_param,
    }

    if show_report_checkbox:
        def _on_sc_ps_toggle() -> None:
            val = bool(st.session_state.get(f"{key_prefix}_include_in_report", False))
            st.session_state["phase_space_report_enabled"] = val
            st.session_state["pdf_include_phase_space"] = val

        st.checkbox(
            "Include Phase Space chart in PDF report",
            value=bool(st.session_state.get("phase_space_report_enabled", False)),
            key=f"{key_prefix}_include_in_report",
            on_change=_on_sc_ps_toggle,
        )


def _render_scenario_charts(st: Any, viz: dict[str, Any]) -> None:
    """Render 3 scenario visualizations using Plotly (with distribution fallback)."""
    try:
        import plotly.express as px
    except ImportError:
        px = None

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("1. Scenario Check Status by Method")
        st.caption(
            "Shows how many scenarios are well-formed, rejected, or draft across each generation method."
        )
        status_rows = viz["status_by_method"]
        if status_rows:
            if px is not None:
                fig = px.bar(
                    status_rows,
                    x="generation_method",
                    y="count",
                    color="status",
                    barmode="group",
                    labels={
                        "generation_method": "Generation Method",
                        "count": "Scenarios",
                        "status": "Status",
                    },
                )
                fig.update_layout(margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            else:
                agg: dict[str, int] = {}
                for r in status_rows:
                    agg[f"{r['generation_method']} ({r['status']})"] = r["count"]
                st.bar_chart(agg)
        else:
            st.info("No scenario status data.")

    with c2:
        st.subheader("2. Target Horizon (Years) Distribution by Method")
        st.caption(
            "Compares target horizon distributions (with sample count n) across generation methods."
        )
        horizon_rows = viz["horizon_distribution"]
        if horizon_rows:
            if px is not None:
                fig = px.box(
                    horizon_rows,
                    x="method_with_n",
                    y="target_horizon_years",
                    color="generation_method",
                    points="all",
                    hover_data=["title", "takeoff_speed"],
                    labels={
                        "method_with_n": "Generation Method (n)",
                        "target_horizon_years": "Target Horizon (Years)",
                        "generation_method": "Generation Method",
                    },
                )
                fig.update_layout(showlegend=False, margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            else:
                st.dataframe(viz["horizon_summary"], width="stretch")
        else:
            st.info("No target horizon metadata available.")

    st.subheader("3. Narrative Depth vs. Linked Signals")
    st.caption(
        "Plots narrative length against linked weak-signal count to check whether evidence grounding changes output detail."
    )
    depth_rows = viz["depth_vs_signals"]
    if depth_rows:
        if px is not None:
            fig = px.scatter(
                depth_rows,
                x="linked_signals",
                y="narrative_chars",
                color="generation_method",
                hover_data=["title"],
                labels={
                    "linked_signals": "Linked Signals",
                    "narrative_chars": "Narrative Length (Chars)",
                    "generation_method": "Generation Method",
                },
            )
            fig.update_layout(margin=dict(t=10, b=10))
            st.plotly_chart(fig, width="stretch")
        else:
            st.scatter_chart(
                depth_rows,
                x="linked_signals",
                y="narrative_chars",
                color="generation_method",
            )
    else:
        st.info("No scenario depth data.")


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Scenarios page."""
    import streamlit as st

    st.header("Scenarios")
    render_page_guide("scenarios")

    experiments = ctx.experiments.get_all()
    exp_options = ["all"] + [str(e["id"]) for e in experiments]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        exp_filter = st.selectbox("Experiment", exp_options, key="sc_exp_filter")
    with c2:
        method_filter = st.selectbox(
            "Method",
            ["all", "speculative", "evidence_based", "genetic"],
            key="sc_method_filter",
        )
    with c3:
        status_filter = st.selectbox(
            "Check status",
            ["all", "well-formed", "rejected", "pending", "draft", "archived"],
            format_func=lambda s: "all" if s == "all" else _display_status(s),
            key="sc_status_filter",
        )
    with c4:
        multi_asi_filter = st.selectbox(
            "Multi-ASI Scope",
            ["all", "multi_asi_only", "single_asi_only"],
            key="sc_multi_asi_filter",
        )

    with st.expander("Multi-ASI & Schema Filters", expanded=False):
        m1, m2, m3 = st.columns(3)
        with m1:
            schema_version_filter = st.selectbox(
                "Schema version",
                ["all", "1.0", "2.0"],
                key="sc_schema_ver_filter",
            )
            num_asis_filter = st.selectbox(
                "number_of_asis",
                ["all", "one", "two_to_three", "many", _NOT_SPECIFIED],
                key="sc_num_asis_filter",
            )
        with m2:
            cap_dist_filter = st.selectbox(
                "capability_distribution",
                [
                    "all",
                    "one_dominant",
                    "roughly_equal",
                    "power_law",
                    "not_applicable",
                    _NOT_SPECIFIED,
                ],
                key="sc_cap_dist_filter",
            )
            align_filter = st.selectbox(
                "inter_asi_alignment",
                [
                    "all",
                    "aligned",
                    "partial",
                    "misaligned",
                    "not_applicable",
                    _NOT_SPECIFIED,
                ],
                key="sc_align_filter",
            )
        with m3:
            inter_filter = st.selectbox(
                "inter_asi_interaction",
                [
                    "all",
                    "cooperative",
                    "competitive",
                    "mixed",
                    "isolated",
                    "not_applicable",
                    _NOT_SPECIFIED,
                ],
                key="sc_inter_filter",
            )
            ctrl_filter = st.selectbox(
                "control_structure",
                ["all", "independent", "nested", "not_applicable", _NOT_SPECIFIED],
                key="sc_ctrl_filter",
            )

    with st.expander("More Search Parameters", expanded=False):
        f1, f2, f3 = st.columns(3)
        with f1:
            search_text = st.text_input(
                "Keyword / Title / ID", value="", key="sc_search_text"
            )
            takeoff_filter = st.selectbox(
                "Takeoff speed",
                [
                    "all",
                    "acute_days",
                    "hard_months",
                    "moderate_years",
                    "soft_multi_decade",
                    "unknown",
                ],
                key="sc_takeoff_filter",
            )
        with f2:
            min_horizon = int(
                st.number_input(
                    "Min horizon (years)",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=1,
                    key="sc_min_h",
                )
            )
            max_horizon = int(
                st.number_input(
                    "Max horizon (years)",
                    min_value=1,
                    max_value=50,
                    value=50,
                    step=1,
                    key="sc_max_h",
                )
            )
        with f3:
            min_signals = int(
                st.number_input(
                    "Min linked signals",
                    min_value=0,
                    max_value=50,
                    value=0,
                    step=1,
                    key="sc_min_sig",
                )
            )
            seed_raw = st.text_input(
                "Random seed (optional)", value="", key="sc_seed_filter"
            )
            seed_filter = int(seed_raw.strip()) if seed_raw.strip().isdigit() else None

    rows = load_scenarios_list(
        ctx,
        experiment_id=exp_filter,
        method_filter=method_filter,
        status_filter=(
            "validated" if status_filter == "well-formed" else status_filter
        ),
        search_text=search_text,
        takeoff_filter=takeoff_filter,
        min_horizon=min_horizon if min_horizon > 0 else None,
        max_horizon=max_horizon if max_horizon < 50 else None,
        min_signals=min_signals,
        seed_filter=seed_filter,
        multi_asi_filter=multi_asi_filter,
        schema_version_filter=schema_version_filter,
        number_of_asis_filter=num_asis_filter,
        capability_distribution_filter=cap_dist_filter,
        inter_asi_alignment_filter=align_filter,
        inter_asi_interaction_filter=inter_filter,
        control_structure_filter=ctrl_filter,
    )

    if not rows:
        st.info("No scenarios match the selected filters.")
        return

    viz = build_scenario_visualizations(rows)
    _render_scenario_charts(st, viz)
    render_phase_space_explorer(
        st,
        ctx,
        scenario_ids=[r["id"] for r in rows],
        key_prefix="sc_ps",
        show_report_checkbox=True,
    )

    rej_summary = build_rejected_summary(ctx, rows)
    with st.expander(
        f"Rejected Scenarios & Grouped Reasons (Tool Diagnostics: {rej_summary['total_rejected']} rejected)",
        expanded=False,
    ):
        r1, r2 = st.columns(2)
        with r1:
            st.markdown("**Rejected by Method**")
            st.dataframe(rej_summary["by_method"], width="stretch")
        with r2:
            st.markdown("**Rejected by Multi-ASI Cell**")
            st.dataframe(rej_summary["by_cell"], width="stretch")
        if rej_summary["grouped_reasons"]:
            st.markdown("**Grouped Rejection Reasons**")
            st.dataframe(rej_summary["grouped_reasons"], width="stretch")
        else:
            st.info("No rejected scenario errors recorded in current filter.")

    st.subheader("Scenarios Table")
    st.dataframe(rows, width="stretch")

    selected_id = st.selectbox(
        "Inspect scenario",
        [r["id"] for r in rows],
        format_func=lambda sid: next(
            (f"{r['title']} ({r['display_status']})" for r in rows if r["id"] == sid),
            sid,
        ),
    )
    detail = load_scenario_detail(ctx, selected_id)
    if detail is None:
        return

    sc = detail["scenario"]
    assembled = (sc.get("assembled_data") or {}).get("scenario") or {}
    strat = detail["strategic_configuration"]

    st.subheader(sc.get("title") or "(untitled)")

    with st.expander("Strategic Configuration", expanded=True):
        s1, s2, s3 = st.columns(3)
        s1.metric("number_of_asis", strat["number_of_asis"])
        s2.metric("capability_distribution", strat["capability_distribution"])
        s3.metric("inter_asi_alignment", strat["inter_asi_alignment"])
        s4, s5, s6 = st.columns(3)
        s4.metric("inter_asi_interaction", strat["inter_asi_interaction"])
        s5.metric("control_structure", strat["control_structure"])
        s6.metric("matrix_version", strat["matrix_version"])
        from parameter_engine.consistency_matrix import (
            EXAMPLE_MATRIX_LABEL,
            is_example_matrix_version,
        )

        if is_example_matrix_version(strat.get("matrix_version")):
            st.warning(
                f"Matrix version {strat['matrix_version']}: {EXAMPLE_MATRIX_LABEL}."
            )

        st.markdown(
            f"**Schema Version:** `{strat['schema_version']}` | "
            f"**System Names Found:** {', '.join(strat['system_names_in_narrative']) or 'none detected'}"
        )
        if strat["composed_parents"]:
            st.markdown(
                f"**Composed Parents:** `{strat['composed_parents']}` | "
                f"**Composition Rule:** `{strat['composition_rule']}`"
            )
        ev = strat["entity_count_validator"]
        st.markdown(
            f"**Entity-Count Check:** narrative=`{ev['narrative_label']}`, "
            f"expected=`{ev['expected_label']}`, consistent=`{ev['consistent']}`"
        )

    st.write(sc.get("summary") or assembled.get("executive_summary") or "")

    arcs = assembled.get("narrative_arcs") or {}
    if arcs:
        with st.expander("Narrative Arcs", expanded=True):
            for key, val in arcs.items():
                st.markdown(f"**{key.replace('_', ' ').title()}:** {val}")

    implications = assembled.get("implications") or {}
    if implications:
        with st.expander("Implications"):
            for key, val in implications.items():
                st.markdown(f"**{key.title()}:** {val}")

    wildcards = assembled.get("wildcards") or []
    if wildcards:
        with st.expander("Wildcards"):
            for wc in wildcards:
                st.markdown(f"- {wc}")

    v_rows = detail.get("validator_breakdown") or []
    if v_rows or str(sc.get("status") or "").lower() == "rejected":
        with st.expander(
            f"Validator & Correction Breakdown ({len(v_rows)})",
            expanded=(str(sc.get("status") or "").lower() == "rejected"),
        ):
            if v_rows:
                st.dataframe(v_rows, width="stretch")
            else:
                st.info("No validator records stored for this scenario.")

    if detail["signals"]:
        with st.expander(f"Linked Signals ({len(detail['signals'])})"):
            st.dataframe(detail["signals"], width="stretch")
