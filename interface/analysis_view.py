"""Comparative, statistical, and signal-provenance analysis interface view."""

from __future__ import annotations

import json
from typing import Any, Optional

from analysis.archetype_analysis import analyze_archetypes
from analysis.evidence_sensitivity import run_evidence_sensitivity_study
from interface import ServiceContext
from interface.banners import render_active_banners
from interface.docs_helper import render_term_help
from interface.ui_guides import render_page_guide
from parameter_engine.evidence_generator import (
    _CLASSIFICATION_DELTAS,
    _UNIT_FLOAT_PATHS,
)


def _unwrap_params(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return {}
    if (
        isinstance(raw, dict)
        and isinstance(raw.get("parameters"), dict)
        and "ai_capability_progression" not in raw
    ):
        return raw["parameters"]
    return raw if isinstance(raw, dict) else {}


def _flatten_numeric_params(params: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for sec, sec_dict in params.items():
        if not isinstance(sec_dict, dict):
            continue
        for key, val in sec_dict.items():
            if not isinstance(val, bool) and isinstance(val, (int, float)):
                out[f"{sec}.{key}"] = float(val)
    return out


def load_analysis_overview(
    ctx: ServiceContext,
    *,
    baseline_method: str = "speculative",
    seeds: Optional[list[int]] = None,
    cold_only: Optional[bool] = None,
) -> dict[str, Any]:
    """Run read-only comparative, diversity, novelty, and ablation analyses."""
    report = ctx.analysis_manager.run_full_report(
        seeds=seeds,
        cold_only=cold_only,
        baseline_method=baseline_method,
    )
    cohorts = ctx.analysis_manager.compare_cohorts(
        cohort_fields=["generation_method"],
        baseline_cohort=baseline_method,
        seeds=seeds,
        cold_only=cold_only,
    )
    archetypes = analyze_archetypes(
        ctx.scenarios.get_all(),
        ctx.parameters.get_all(),
    )
    sensitivity = run_evidence_sensitivity_study(ctx.signals.get_all())
    return {
        "full_report": report,
        "cohorts": cohorts,
        "archetypes": archetypes,
        "evidence_sensitivity": sensitivity,
    }


def build_provenance_sankey_data(
    ctx: ServiceContext,
    *,
    experiment_ids: Optional[set[str]] = None,
) -> dict[str, Any]:
    """Build Sankey nodes and links: Signals -> Parameter Sets -> Scenarios (width = influence_weight)."""
    experiments = {str(e["id"]): e for e in ctx.experiments.get_all()}
    scenarios_by_pset: dict[str, list[dict[str, Any]]] = {}
    for sc in ctx.scenarios.get_all():
        ps_id = str(sc.get("parameter_set_id") or "")
        if ps_id:
            scenarios_by_pset.setdefault(ps_id, []).append(sc)

    nodes: list[dict[str, Any]] = []
    node_idx: dict[str, int] = {}

    def _get_node(key: str, label: str, kind: str) -> int:
        if key not in node_idx:
            node_idx[key] = len(nodes)
            nodes.append({"key": key, "label": label, "kind": kind})
        return node_idx[key]

    links: list[dict[str, Any]] = []

    for ps in ctx.parameters.get_all():
        exp_id = str(ps.get("experiment_id") or "")
        if experiment_ids is not None and exp_id not in experiment_ids:
            continue
        ps_id = str(ps["id"])
        linked_signals = ctx.parameters.get_signals(ps_id)
        if not linked_signals:
            continue

        exp_name = (experiments.get(exp_id) or {}).get("name") or exp_id[:8]
        ps_node = _get_node(
            f"ps:{ps_id}", f"PSet: {exp_name} ({ps_id[:6]})", "parameter_set"
        )

        total_weight = 0.0
        for raw_sig in linked_signals:
            sig = dict(raw_sig)
            sig_id = str(sig["id"])
            weight = float(sig.get("influence_weight") or 0.1)
            total_weight += weight
            sig_title = str(sig.get("title") or sig_id)[:36]
            sig_node = _get_node(f"sig:{sig_id}", f"Sig: {sig_title}", "signal")
            links.append(
                {
                    "source": sig_node,
                    "target": ps_node,
                    "value": max(0.05, round(weight, 4)),
                    "raw_weight": round(weight, 4),
                    "label": f"influence_weight={weight:.3f}",
                }
            )

        for sc in scenarios_by_pset.get(ps_id, []):
            sc_id = str(sc["id"])
            sc_title = str(sc.get("title") or sc_id)[:36]
            sc_node = _get_node(f"sc:{sc_id}", f"Scen: {sc_title}", "scenario")
            sc_links = ctx.scenarios.get_signals(sc_id)
            links.append(
                {
                    "source": ps_node,
                    "target": sc_node,
                    "value": max(0.05, round(total_weight, 4)),
                    "raw_weight": round(total_weight, 4),
                    "label": f"linked_signals={len(sc_links)} (weight_sum={total_weight:.3f})",
                }
            )

    return {"nodes": nodes, "links": links}


def build_sensitivity_tornado_data(
    ctx: ServiceContext,
    *,
    baseline_mode: str = "evidence_baseline",
    target_experiment_id: Optional[str] = None,
) -> dict[str, Any]:
    """Compute per-parameter deltas vs. a no-signal or baseline evidence run."""
    experiments = {str(e["id"]): e for e in ctx.experiments.get_all()}
    param_sets = ctx.parameters.get_all()

    ev_rows: list[tuple[dict[str, Any], dict[str, Any], dict[str, float]]] = []
    spec_rows: list[tuple[dict[str, Any], dict[str, Any], dict[str, float]]] = []

    for ps in param_sets:
        exp = experiments.get(str(ps.get("experiment_id") or "")) or {}
        method = ps.get("generation_method") or exp.get("generation_method")
        flat = _flatten_numeric_params(_unwrap_params(ps.get("parameters")))
        if not flat:
            continue
        if method == "evidence_based":
            ev_rows.append((exp, ps, flat))
        elif method == "speculative":
            spec_rows.append((exp, ps, flat))

    if not ev_rows:
        return {"experiments": [], "baseline_label": baseline_mode, "deltas": []}

    # Choose baseline vector
    baseline_flat: dict[str, float] = {}
    baseline_label = ""
    if baseline_mode == "speculative" and spec_rows:
        all_keys = sorted({k for _, _, f in spec_rows for k in f})
        for k in all_keys:
            vals = [f[k] for _, _, f in spec_rows if k in f]
            baseline_flat[k] = sum(vals) / len(vals)
        baseline_label = f"Speculative mean (n={len(spec_rows)})"
    else:
        base_pair = next(
            (
                (e, p, f)
                for e, p, f in ev_rows
                if str(e.get("name", "")).startswith("ablate_cold_base")
            ),
            ev_rows[0],
        )
        baseline_flat = base_pair[2]
        baseline_label = str(base_pair[0].get("name") or base_pair[0].get("id"))

    available_exps = [
        {
            "id": str(e.get("id")),
            "name": str(e.get("name") or e.get("id")),
            "seed": p.get("random_seed"),
        }
        for e, p, _ in ev_rows
    ]

    selected_id = target_experiment_id or (
        next(
            (
                str(e.get("id"))
                for e, _, _ in ev_rows
                if str(e.get("name", "")).startswith("ablate_cold_")
                and not str(e.get("name", "")).startswith("ablate_cold_base")
            ),
            str(ev_rows[-1][0].get("id")),
        )
    )

    target_pair = next(
        ((e, p, f) for e, p, f in ev_rows if str(e.get("id")) == selected_id),
        ev_rows[0],
    )
    target_flat = target_pair[2]

    deltas: list[dict[str, Any]] = []
    for k in sorted(set(baseline_flat) | set(target_flat)):
        b_val = float(baseline_flat.get(k, 0.0))
        t_val = float(target_flat.get(k, 0.0))
        delta = round(t_val - b_val, 6)
        deltas.append(
            {
                "parameter": k,
                "baseline": round(b_val, 6),
                "target": round(t_val, 6),
                "delta": delta,
                "abs_delta": abs(delta),
            }
        )
    deltas.sort(key=lambda r: r["abs_delta"], reverse=True)

    return {
        "experiments": available_exps,
        "selected_experiment_id": selected_id,
        "selected_experiment_name": str(target_pair[0].get("name") or selected_id),
        "baseline_label": baseline_label,
        "deltas": deltas,
    }


def build_signal_parameter_matrix_data(ctx: ServiceContext) -> dict[str, Any]:
    """Build Signal x Parameter influence weight matrix (0.0 highlights dead signals)."""
    all_signals = ctx.signals.get_all()
    param_fields = [f"{sec}.{fld}" for sec, fld in _UNIT_FLOAT_PATHS]

    signal_labels: list[str] = []
    matrix: list[list[float]] = []
    dead_signals: list[str] = []

    for sig in all_signals:
        sig_id = str(sig["id"])
        cls_name = str(sig.get("classification") or "")
        title = str(sig.get("title") or sig_id)[:34]
        signal_labels.append(f"{title} [{cls_name or 'none'}]")

        # Average observed influence_weight from parameter_set_signals if linked, else relevance*confidence
        psets = ctx.signals.get_parameter_sets(sig_id)
        weights = [
            float(dict(p).get("influence_weight"))
            for p in psets
            if dict(p).get("influence_weight") is not None
        ]
        if weights:
            sig_weight = sum(weights) / len(weights)
        else:
            rel = float(sig.get("relevance_score") or 0.0)
            conf = float(sig.get("confidence_score") or 0.5)
            sig_weight = rel * conf

        delta_map = _CLASSIFICATION_DELTAS.get(cls_name, {})
        row: list[float] = []
        for sec, fld in _UNIT_FLOAT_PATHS:
            if (sec, fld) in delta_map:
                row.append(round(sig_weight * abs(delta_map[(sec, fld)]), 4))
            else:
                row.append(0.0)

        if sum(row) == 0.0:
            dead_signals.append(title)
        matrix.append(row)

    return {
        "signal_labels": signal_labels,
        "parameter_fields": param_fields,
        "matrix": matrix,
        "dead_signals": dead_signals,
    }


def _render_signal_scenario_links(st: Any, ctx: ServiceContext) -> None:
    """Render the 3 Signal -> Scenario Link visualizations."""
    try:
        import plotly.express as px
        import plotly.graph_objects as go
    except ImportError:
        px = None
        go = None

    st.subheader("Signal → Scenario Links")
    st.caption(
        "Traces how collected signals flow into parameter sets and scenarios, and checks whether signal filters shift parameters."
    )

    # 1. Provenance Sankey
    st.markdown("**1. Provenance Sankey (Signals → Parameter Sets → Scenarios)**")
    st.caption(
        "Maps Signal → Parameter Set → Scenario links with widths scaled by influence_weight, making provenance narrowing (e.g., 4 → 2 → 1) visible."
    )
    sankey = build_provenance_sankey_data(ctx)
    if sankey["links"]:
        if go is not None:
            fig = go.Figure(
                data=[
                    go.Sankey(
                        node=dict(
                            pad=14,
                            thickness=16,
                            label=[n["label"] for n in sankey["nodes"]],
                        ),
                        link=dict(
                            source=[link["source"] for link in sankey["links"]],
                            target=[link["target"] for link in sankey["links"]],
                            value=[link["value"] for link in sankey["links"]],
                            label=[link["label"] for link in sankey["links"]],
                        ),
                    )
                ]
            )
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=420)
            st.plotly_chart(fig, width="stretch")
        else:
            st.dataframe(sankey["links"], width="stretch")
    else:
        st.info("No signal-to-parameter-set provenance links recorded yet.")

    # 2. Sensitivity (Tornado) Chart
    st.markdown("**2. Parameter Sensitivity (Tornado) Chart**")
    st.caption(
        "Plots per-parameter shifts against a no-signal or baseline run; all-zero bars indicate signal filtering changed provenance without shifting parameters."
    )
    t_col1, t_col2 = st.columns(2)
    with t_col1:
        baseline_mode = st.selectbox(
            "Baseline reference",
            ["evidence_baseline", "speculative"],
            key="tornado_baseline_mode",
        )
    tornado_preview = build_sensitivity_tornado_data(ctx, baseline_mode=baseline_mode)
    if tornado_preview["experiments"]:
        with t_col2:
            exp_ids = [e["id"] for e in tornado_preview["experiments"]]
            selected_exp = st.selectbox(
                "Target evidence_based run",
                exp_ids,
                format_func=lambda eid: next(
                    (
                        f"{e['name']} (seed={e['seed']})"
                        for e in tornado_preview["experiments"]
                        if e["id"] == eid
                    ),
                    eid,
                ),
                key="tornado_target_exp",
            )
        tornado = build_sensitivity_tornado_data(
            ctx,
            baseline_mode=baseline_mode,
            target_experiment_id=selected_exp,
        )
        st.caption(
            f"Comparing `{tornado['selected_experiment_name']}` vs. `{tornado['baseline_label']}`"
        )
        if tornado["deltas"]:
            if px is not None:
                fig = px.bar(
                    tornado["deltas"],
                    x="delta",
                    y="parameter",
                    orientation="h",
                    hover_data=["baseline", "target"],
                )
                fig.update_layout(
                    margin=dict(t=10, b=10), yaxis={"categoryorder": "total ascending"}
                )
                st.plotly_chart(fig, width="stretch")
            else:
                st.bar_chart({d["parameter"]: d["delta"] for d in tornado["deltas"]})
    else:
        st.info(
            "No evidence_based parameter sets available for sensitivity comparison."
        )

    # 3. Signal x Parameter Influence Matrix
    st.markdown("**3. Signal × Parameter Influence Matrix**")
    st.caption(
        "Heatmap of effective weight (influence_weight × classification delta) by signal and parameter field, highlighting dead signals with zero weight."
    )
    mat = build_signal_parameter_matrix_data(ctx)
    if mat["signal_labels"]:
        if mat["dead_signals"]:
            st.caption(
                f"Dead signals (0.0 effective weight across all parameters): {len(mat['dead_signals'])} / {len(mat['signal_labels'])}"
            )
        if px is not None:
            fig = px.imshow(
                mat["matrix"],
                x=mat["parameter_fields"],
                y=mat["signal_labels"],
                color_continuous_scale="Viridis",
                aspect="auto",
                labels=dict(x="Parameter Field", y="Signal", color="Effective Weight"),
            )
            fig.update_layout(
                margin=dict(t=10, b=10), height=max(320, 26 * len(mat["signal_labels"]))
            )
            st.plotly_chart(fig, width="stretch")
        else:
            st.dataframe(mat["matrix"], width="stretch")
    else:
        st.info("No signals available to build the influence matrix.")


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Comparative Analysis page."""
    import streamlit as st

    try:
        import plotly.express as px
    except ImportError:
        px = None

    st.header("Comparative & Statistical Analysis")
    render_page_guide("analysis")
    render_term_help("Influence model")
    st.caption(
        "Read-only comparisons of parameter distributions, diversity, novelty, and signal-to-scenario provenance across cohorts."
    )

    baseline_method = st.selectbox(
        "Baseline cohort (reference for Cohort Summary & Parameter Deltas)",
        ["speculative", "evidence_based", "genetic"],
        key="analysis_baseline",
    )

    data = load_analysis_overview(ctx, baseline_method=baseline_method)
    report = data["full_report"]
    cohorts = data["cohorts"]
    _cond_counts = (
        [int(c.get("scenario_count") or c.get("count") or 0) for c in cohorts]
        if isinstance(cohorts, list)
        else (
            [
                (
                    int(v.get("scenario_count") or v.get("count") or 0)
                    if isinstance(v, dict)
                    else (
                        len(v)
                        if isinstance(v, (list, tuple, set))
                        else (int(v) if isinstance(v, (int, float)) else 0)
                    )
                )
                for v in cohorts.values()
            ]
            if isinstance(cohorts, dict)
            else []
        )
    )
    render_active_banners(per_condition_counts=_cond_counts, has_intervals=True)

    diversity = report.get("diversity") or {}
    novelty = report.get("novelty") or {}
    evolution = report.get("evolution") or {}

    m1, m2, m3 = st.columns(3)
    m1.metric("Analyzed Parameter Sets", diversity.get("total_record_count") or 0)
    m2.metric("Novelty Scored", novelty.get("total_scored_records") or 0)
    m3.metric(
        "Evolution Runs", (evolution.get("aggregate") or {}).get("run_count") or 0
    )

    cohort_map = cohorts.get("cohorts") or {}
    if cohort_map:
        st.subheader(f"Cohort Summary (Baseline: {baseline_method})")
        st.caption(
            "Aggregates experiment, parameter-set, and scenario counts for each generation method cohort relative to the selected baseline."
        )
        summary_rows = [
            {
                "cohort": cname,
                "role": "Baseline" if cname == baseline_method else "Compared",
                "parameter_sets": cinfo.get("record_count", 0),
                "experiments": cinfo.get("experiment_count", 0),
                "scenarios": (cinfo.get("scenarios") or {}).get("scenario_count", 0),
            }
            for cname, cinfo in sorted(cohort_map.items())
        ]
        st.dataframe(summary_rows, width="stretch")

    comparisons = cohorts.get("comparisons_vs_baseline") or {}
    if comparisons:
        st.subheader(f"Numeric Parameter Deltas vs. {baseline_method}")
        st.caption(
            f"Compares mean numeric parameter values of every other cohort against the `{baseline_method}` baseline."
        )
        chart_rows: list[dict[str, Any]] = []
        for comp_name, comp_data in comparisons.items():
            num_deltas = (comp_data.get("parameter_deltas") or {}).get(
                "numeric_deltas"
            ) or {}
            if not num_deltas:
                continue
            for param_name, vals in sorted(num_deltas.items()):
                chart_rows.append(
                    {
                        "comparison": comp_name,
                        "parameter": param_name,
                        "delta": float(vals.get("delta") or 0.0),
                        "baseline": vals.get("baseline"),
                        "target": vals.get("target"),
                    }
                )
        if chart_rows and px is not None:
            fig = px.bar(
                chart_rows,
                x="delta",
                y="parameter",
                color="comparison",
                barmode="group",
                orientation="h",
                hover_data=["baseline", "target"],
            )
            fig.update_layout(
                margin=dict(t=10, b=10),
                height=max(360, 22 * len({r["parameter"] for r in chart_rows})),
            )
            st.plotly_chart(fig, width="stretch")

        for comp_name, comp_data in comparisons.items():
            num_deltas = (comp_data.get("parameter_deltas") or {}).get(
                "numeric_deltas"
            ) or {}
            if not num_deltas:
                continue
            with st.expander(comp_name, expanded=False):
                delta_rows = [
                    {
                        "parameter": param_name,
                        "baseline": vals.get("baseline"),
                        "target": vals.get("target"),
                        "delta": vals.get("delta"),
                        "rel_change": vals.get("rel_change"),
                    }
                    for param_name, vals in sorted(num_deltas.items())
                ]
                st.dataframe(delta_rows, width="stretch")

    _render_signal_scenario_links(st, ctx)

    top_novelty = novelty.get("top_novel") or []
    if top_novelty:
        st.subheader("Top Novel Parameter Configurations")
        st.caption(
            "Ranks parameter configurations with the highest pairwise distance from the rest of the corpus."
        )
        st.dataframe(top_novelty[:10], width="stretch")

    archetypes = data.get("archetypes") or {}
    st.subheader("Scenario Archetypes & Possibility-Space Coverage")
    cov = archetypes.get("coverage") or {}
    st.caption(
        f"Clusters generated trajectories into parameter archetypes and highlights underexplored regions "
        f"(coverage: {cov.get('covered_cells', 0)}/{cov.get('total_cells', 0)} cells, "
        f"ratio={cov.get('coverage_ratio', 0.0):.2f})."
    )
    if archetypes.get("points"):
        try:
            import plotly.express as px
        except ImportError:
            px = None
        if px is not None:
            fig_arch = px.scatter(
                archetypes["points"],
                x="horizon_years",
                y="productivity_multiplier",
                color="archetype",
                hover_data=["title", "generation_method"],
            )
            fig_arch.update_layout(margin=dict(t=10, b=10))
            st.plotly_chart(fig_arch, width="stretch")
    if archetypes.get("archetypes"):
        st.dataframe(archetypes["archetypes"], width="stretch")
    if cov.get("empty_regions"):
        with st.expander(
            f"Underexplored / Empty Regions ({len(cov['empty_regions'])})",
            expanded=False,
        ):
            st.dataframe(cov["empty_regions"], width="stretch")

    sens = data.get("evidence_sensitivity") or {}
    st.subheader("Evidence Sensitivity Study (Switchable Influence Model)")
    st.caption(
        f"Measures per-category parameter shifts against an overrides-off baseline across {sens.get('n_seeds', 5)} seeds "
        f"(dead signals: {sens.get('dead_signal_count', 0)}/{sens.get('total_signals', 0)})."
    )
    if sens.get("tornado_rows"):
        try:
            import plotly.express as px
        except ImportError:
            px = None
        top_tornado = sens["tornado_rows"][:15]
        if px is not None:
            fig_t = px.bar(
                top_tornado,
                x="mean_delta",
                y="parameter",
                color="classification",
                orientation="h",
                hover_data=["cohens_d", "ci_95"],
            )
            fig_t.update_layout(margin=dict(t=10, b=10))
            st.plotly_chart(fig_t, width="stretch")
        st.dataframe(top_tornado, width="stretch")
    if sens.get("dead_signals"):
        with st.expander(
            f"Identified Dead Signals ({len(sens['dead_signals'])})", expanded=False
        ):
            st.dataframe(sens["dead_signals"], width="stretch")

    st.subheader("Epistemic Claim Registry Audit")
    st.caption(
        "Audits whether registered claims are grounded in empirical observations or linked hypotheses, flagging ungrounded claims."
    )
    try:
        from analysis.claim_registry import evaluate_claim_registry

        claim_rep = evaluate_claim_registry(db_path=ctx.db_path)
        st.caption(
            f"Pinned target scenarios: `{claim_rep['pinned_target_scenarios']}` | "
            f"Unpinned latest: `{claim_rep['unpinned_latest_scenarios']}` | "
            f"Reviewed signals: `{claim_rep['reviewed_signals']}`"
        )
        st.dataframe(claim_rep["claims"], width="stretch")
    except Exception as exc:
        st.info(f"Claim registry unavailable: {exc}")

    with st.expander(
        "Claim Registry Confirmatory Gate & Descriptive Stats", expanded=False
    ):
        from analysis.claim_registry import evaluate_claim_registry

        gate = evaluate_claim_registry(db_path=ctx.db_path)
        st.caption(
            f"Evaluates epistemic claims against confirmatory thresholds (n >= 30 per condition, reviewed signals). "
            f"Eligible: {sum(1 for c in gate.get('claims', []) if c.get('eligible_for_confirmatory'))}/{gate.get('total_claims', 0)}"
        )
        if gate.get("claims"):
            st.dataframe(gate["claims"], width="stretch")
        st.subheader("Descriptive Summary Stats")
        st.json(
            {
                "total_record_count": diversity.get("total_record_count"),
                "diversity": diversity,
                "novelty": novelty,
                "parameter_summary": report.get("parameter_summary"),
            }
        )
