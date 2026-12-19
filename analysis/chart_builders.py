"""Pure, repository-agnostic chart builders following OASIOS Session 26 visualization rules."""

from __future__ import annotations

import csv
import io
import math
from typing import Any, Optional, Sequence

# Color-blind-safe Okabe-Ito palette (never rely on color alone; pair with symbols/text)
OKABE_ITO_PALETTE: tuple[str, ...] = (
    "#0072B2",  # blue
    "#E69F00",  # orange
    "#009E73",  # bluish green
    "#CC79A7",  # reddish purple
    "#56B4E9",  # sky blue
    "#D55E00",  # vermilion
    "#F0E442",  # yellow
    "#999999",  # grey
)

MARKER_SYMBOLS: tuple[str, ...] = (
    "circle",
    "square",
    "diamond",
    "triangle-up",
    "cross",
    "x",
)


def _to_csv(rows: Sequence[dict[str, Any]]) -> str:
    if not rows:
        return ""
    fieldnames: list[str] = []
    seen: set[str] = set()
    for r in rows:
        for k in r.keys():
            ks = str(k)
            if ks not in seen:
                seen.add(ks)
                fieldnames.append(ks)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow(r)
    return buf.getvalue()


def _try_go(opts: Optional[dict[str, Any]] = None) -> Any:
    if opts and opts.get("include_plotly") is False:
        return None
    try:
        import plotly.graph_objects as go  # type: ignore

        return go
    except ImportError:
        return None


def _derive_chart_spec(
    *,
    status: str,
    title: str,
    n: int,
    scope: str,
    badge: str,
    data_rows: list[dict[str, Any]],
    reason: Optional[str] = None,
    conditional_note: Optional[str] = None,
    spec: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    if status == "insufficient_data":
        alt = (
            f"{title}: insufficient data (n={n}, scope={scope}). {reason or ''}".strip()
        )
        base = {
            "chart_type": "insufficient_data",
            "title": title,
            "n": int(n),
            "scope": scope,
            "badge": badge,
            "reason": reason or "Insufficient data.",
            "palette": list(OKABE_ITO_PALETTE),
            "alt_text": alt,
            "conditional_note": conditional_note,
        }
        if spec:
            base.update(spec)
        return base

    keys = list(data_rows[0].keys()) if data_rows else []
    x_key = keys[0] if keys else "label"
    y_keys = [
        k
        for k in keys[1:]
        if any(
            isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool)
            for r in data_rows
        )
    ]
    alt = (
        f"{title} (n={n}, scope={scope}, label={badge}). "
        f"Columns: {', '.join(keys[:6])}."
    )
    base = {
        "chart_type": "bar",
        "title": title,
        "x_key": x_key,
        "y_keys": y_keys,
        "n": int(n),
        "scope": scope,
        "badge": badge,
        "palette": list(OKABE_ITO_PALETTE),
        "symbols": list(MARKER_SYMBOLS),
        "alt_text": alt,
        "conditional_note": conditional_note,
    }
    if spec:
        base.update(spec)
    return base


def _make_result(
    *,
    status: str,
    title: str,
    n: int,
    scope: str,
    badge: str,
    data_rows: list[dict[str, Any]],
    figure: Any = None,
    reason: Optional[str] = None,
    conditional_note: Optional[str] = None,
    spec: Optional[dict[str, Any]] = None,
    extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    built_spec = _derive_chart_spec(
        status=status,
        title=title,
        n=n,
        scope=scope,
        badge=badge,
        data_rows=data_rows,
        reason=reason,
        conditional_note=conditional_note,
        spec=spec,
    )
    out: dict[str, Any] = {
        "status": status,
        "reason": reason,
        "title": title,
        "figure": figure,
        "spec": built_spec,
        "alt_text": built_spec["alt_text"],
        "data_rows": data_rows,
        "csv": _to_csv(data_rows),
        "metadata": {
            "n": int(n),
            "scope": scope,
            "badge": badge,
            "label_type": badge,
            "conditional_note": conditional_note,
            "alt_text": built_spec["alt_text"],
        },
    }
    if extra:
        out.update(extra)
    return out


def _insufficient(
    *,
    title: str,
    n: int,
    scope: str,
    badge: str,
    reason: str,
    data_rows: Optional[list[dict[str, Any]]] = None,
    conditional_note: Optional[str] = None,
    spec: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return _make_result(
        status="insufficient_data",
        title=title,
        n=n,
        scope=scope,
        badge=badge,
        data_rows=data_rows or [],
        figure=None,
        reason=reason,
        conditional_note=conditional_note,
        spec=spec,
    )


def has_effect_variance(values: Sequence[float]) -> bool:
    """Return True if values contain > 1 distinct finite number."""
    finite = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    return len(set(finite)) > 1


def normalize_min_max(values: Sequence[float]) -> list[float]:
    """Min-max normalize values to [0, 1] for cross-unit comparison."""
    vals = [float(v) for v in values]
    if not vals:
        return []
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        return [0.0 for _ in vals]
    return [(v - lo) / (hi - lo) for v in vals]


def build_effect_ranking(
    items: Sequence[dict[str, Any]],
    *,
    value_key: str = "delta",
    name_key: str = "parameter",
    scope: str = "all",
    title: str = "Effect Ranking",
) -> dict[str, Any]:
    """Rank effects only when variance exists; return insufficient_data on zero variance."""
    vals = [
        float(it[value_key])
        for it in items
        if isinstance(it.get(value_key), (int, float))
    ]
    if len(vals) < 2 or not has_effect_variance(vals):
        return _insufficient(
            title=title,
            n=len(items),
            scope=scope,
            badge="tool diagnostics",
            reason="Zero variance in effect values; ranking suppressed.",
            data_rows=[dict(i) for i in items],
        )
    ranked = sorted(
        items, key=lambda x: abs(float(x.get(value_key) or 0.0)), reverse=True
    )
    rows = [{name_key: r.get(name_key), value_key: r.get(value_key)} for r in ranked]
    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Bar(
                x=[r[value_key] for r in rows],
                y=[r[name_key] for r in rows],
                orientation="h",
                marker_color=OKABE_ITO_PALETTE[0],
                text=[f"{r[value_key]:.3g}" for r in rows],
                textposition="auto",
            )
        )
        fig.update_layout(title=title, xaxis_title=value_key, yaxis_title=name_key)
    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
    )


# ---------------------------------------------------------------------------
# Tier 1 Charts
# ---------------------------------------------------------------------------


def build_collection_coverage_heatmap(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Weekly collection coverage heatmap (sources x ISO weeks) flagging zero-item, anomalies, and >8d gaps."""
    opts = options or {}
    scope = str(opts.get("scope") or "reviewed-only")
    stale_days = int(opts.get("stale_days", 8))
    title = "Weekly Collection Coverage & Staleness Heatmap"

    weekly = list(data.get("weekly_coverage") or [])
    ctrl_rows = list(data.get("collection_controls") or [])
    stale_sources: set[str] = set()
    for c in ctrl_rows:
        days = c.get("days_since_last_run")
        if bool(c.get("reviewed")) and (days is None or int(days) > stale_days):
            stale_sources.add(str(c.get("source_id") or ""))

    if not weekly:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="tool diagnostics",
            reason="No weekly collection runs recorded yet.",
        )

    rows: list[dict[str, Any]] = []
    sources_set: set[str] = set(stale_sources)
    weeks_set: set[str] = set()

    for w in weekly:
        sid = str(w.get("source_id") or "")
        wk = str(w.get("iso_week") or "")
        kept = int(w.get("items_kept") or 0)
        zero_flag = kept == 0
        anom_flag = bool(w.get("anomaly_flag"))
        stale_flag = sid in stale_sources
        flags: list[str] = []
        if zero_flag:
            flags.append("ZERO")
        if anom_flag:
            flags.append(str(w.get("anomaly_reason") or "ANOMALY"))
        if stale_flag:
            flags.append(f">{stale_days}d_GAP")
        sources_set.add(sid)
        if wk:
            weeks_set.add(wk)
        rows.append(
            {
                "source_id": sid,
                "iso_week": wk,
                "items_kept": kept,
                "zero_items_flag": zero_flag,
                "anomaly_flag": anom_flag,
                "stale_gap_flag": stale_flag,
                "flags": ", ".join(flags) if flags else "ok",
            }
        )

    # Ensure stale reviewed sources with zero coverage rows still appear
    existing_src_in_rows = {r["source_id"] for r in rows}
    for sid in sorted(stale_sources - existing_src_in_rows):
        rows.append(
            {
                "source_id": sid,
                "iso_week": "none",
                "items_kept": 0,
                "zero_items_flag": True,
                "anomaly_flag": False,
                "stale_gap_flag": True,
                "flags": f">{stale_days}d_GAP, ZERO",
            }
        )
        weeks_set.add("none")

    sources_sorted = sorted(sources_set)
    weeks_sorted = sorted(weeks_set)
    lookup = {(r["source_id"], r["iso_week"]): r for r in rows}
    z = []
    text_grid = []
    for sid in sources_sorted:
        z_row = []
        t_row = []
        for wk in weeks_sorted:
            cell = lookup.get((sid, wk))
            if cell is None:
                z_row.append(0)
                t_row.append("0 [NO_RUN]" if sid in stale_sources else "0")
            else:
                z_row.append(cell["items_kept"])
                t_row.append(
                    f"{cell['items_kept']} [{cell['flags']}]"
                    if cell["flags"] != "ok"
                    else str(cell["items_kept"])
                )
        z.append(z_row)
        text_grid.append(t_row)

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Heatmap(
                z=z,
                x=weeks_sorted,
                y=sources_sorted,
                text=text_grid,
                texttemplate="%{text}",
                colorscale="Cividis",
                colorbar={"title": "Items Kept"},
            )
        )
        fig.update_layout(
            title=f"{title} (n={len(rows)})",
            xaxis_title="ISO Week",
            yaxis_title="Source",
        )

    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
        extra={
            "flagged_zero_count": sum(1 for r in rows if r["zero_items_flag"]),
            "flagged_stale_sources": sorted(stale_sources),
        },
    )


def build_governance_readiness_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Breakdown of sources by governance readiness (full evidence vs missing vs unreviewed vs excluded)."""
    opts = options or {}
    scope = str(opts.get("scope") or "all registered sources")
    title = "Source Governance Readiness Breakdown"

    reg_rows = list(data.get("rows") or [])
    audit_ids = {str(a.get("source_id") or "") for a in (data.get("audit_rows") or [])}
    if not reg_rows:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="tool diagnostics",
            reason="No sources in registry.",
        )

    counts = {
        "Reviewed (full evidence)": 0,
        "Reviewed (missing/conflicting evidence)": 0,
        "Unreviewed": 0,
        "Excluded": 0,
    }
    for r in reg_rows:
        acc = str(r.get("access_class") or "").upper()
        sid = str(r.get("source_id") or "")
        if acc == "EXCLUDED":
            counts["Excluded"] += 1
        elif bool(r.get("reviewed")):
            if sid in audit_ids:
                counts["Reviewed (missing/conflicting evidence)"] += 1
            else:
                counts["Reviewed (full evidence)"] += 1
        else:
            counts["Unreviewed"] += 1

    rows = [{"category": k, "count": v} for k, v in counts.items()]
    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Bar(
                x=[r["category"] for r in rows],
                y=[r["count"] for r in rows],
                marker_color=[
                    OKABE_ITO_PALETTE[2],
                    OKABE_ITO_PALETTE[1],
                    OKABE_ITO_PALETTE[4],
                    OKABE_ITO_PALETTE[7],
                ],
                text=[str(r["count"]) for r in rows],
                textposition="auto",
            )
        )
        fig.update_layout(
            title=f"{title} (n={len(reg_rows)})",
            xaxis_title="Governance Category",
            yaxis_title="Sources",
        )
    return _make_result(
        status="ok",
        title=title,
        n=len(reg_rows),
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
    )


def build_consistency_matrix_heatmap(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Rating heatmap by dimension pair (consistent, conditional, inconsistent, unrated)."""
    opts = options or {}
    scope = str(opts.get("scope") or "all pairs")
    title = "Consistency Matrix Ratings by Dimension Pair"

    pairs = list(data.get("pairs") or [])
    if not pairs:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="tool diagnostics",
            reason="No matrix pairs loaded.",
        )

    ratings = ("consistent", "conditional", "inconsistent", "unrated")
    by_dim_pair: dict[str, dict[str, int]] = {}
    unrated_total = 0

    for p in pairs:
        pa = str(p.get("param_a") or "")
        pb = str(p.get("param_b") or "")
        key = f"{pa} x {pb}"
        bucket = by_dim_pair.setdefault(key, {r: 0 for r in ratings})
        r = str(p.get("rating") or "unrated").strip().lower()
        if r not in bucket:
            r = "unrated"
        bucket[r] += 1
        if r == "unrated":
            unrated_total += 1

    rows = [
        {"dimension_pair": k, **v, "total": sum(v.values())}
        for k, v in sorted(by_dim_pair.items())
    ]

    go = _try_go(None)
    fig = None
    if go is not None:
        z = [[r[rat] for rat in ratings] for r in rows]
        fig = go.Figure(
            go.Heatmap(
                z=z,
                x=list(ratings),
                y=[r["dimension_pair"] for r in rows],
                text=[[str(val) for val in row] for row in z],
                texttemplate="%{text}",
                colorscale="Cividis",
                colorbar={"title": "Pair Count"},
            )
        )
        fig.update_layout(
            title=f"{title} (n={len(pairs)}, unrated={unrated_total})",
            xaxis_title="Rating",
            yaxis_title="Dimension Pair",
        )

    return _make_result(
        status="ok",
        title=title,
        n=len(pairs),
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
        extra={"unrated_count": unrated_total},
    )


def build_multi_asi_rejection_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Rejection rate by method and by multi-ASI cell (tool diagnostics)."""
    opts = options or {}
    scope = str(opts.get("scope") or "all scenarios")
    title = "Scenario Rejection Rate by Method & Multi-ASI Cell"

    raw_method = data.get("by_method") or []
    raw_cell = data.get("by_cell") or []
    by_method: list[dict[str, Any]] = []
    if isinstance(raw_method, dict):
        for k, v in sorted(raw_method.items()):
            tot = int((v or {}).get("total_count", (v or {}).get("total", 0)) or 0)
            rej = int(
                (v or {}).get("rejected_count", (v or {}).get("rejected", 0)) or 0
            )
            by_method.append(
                {
                    "generation_method": str(k),
                    "total_count": tot,
                    "rejected_count": rej,
                    "rejection_rate": (rej / tot) if tot else 0.0,
                }
            )
    else:
        for r in raw_method:
            if isinstance(r, dict):
                tot = int(r.get("total_count", r.get("total", 0)) or 0)
                rej = int(r.get("rejected_count", r.get("rejected", 0)) or 0)
                by_method.append(
                    {
                        **r,
                        "generation_method": str(
                            r.get("generation_method") or "unknown"
                        ),
                        "total_count": tot,
                        "rejected_count": rej,
                        "rejection_rate": (
                            float(r["rejection_rate"])
                            if "rejection_rate" in r
                            else ((rej / tot) if tot else 0.0)
                        ),
                    }
                )

    by_cell: list[dict[str, Any]] = []
    if isinstance(raw_cell, dict):
        for k, v in sorted(raw_cell.items()):
            tot = int((v or {}).get("total_count", (v or {}).get("total", 0)) or 0)
            rej = int(
                (v or {}).get("rejected_count", (v or {}).get("rejected", 0)) or 0
            )
            by_cell.append(
                {
                    "cell": str(k),
                    "total_count": tot,
                    "rejected_count": rej,
                    "rejection_rate": (rej / tot) if tot else 0.0,
                }
            )
    else:
        for r in raw_cell:
            if isinstance(r, dict):
                tot = int(r.get("total_count", r.get("total", 0)) or 0)
                rej = int(r.get("rejected_count", r.get("rejected", 0)) or 0)
                by_cell.append(
                    {
                        **r,
                        "cell": str(r.get("cell") or "unknown"),
                        "total_count": tot,
                        "rejected_count": rej,
                        "rejection_rate": (
                            float(r["rejection_rate"])
                            if "rejection_rate" in r
                            else ((rej / tot) if tot else 0.0)
                        ),
                    }
                )

    rows = [
        {
            "group_type": "method",
            "group": r["generation_method"],
            "label": f"Method: {r['generation_method']}",
            **r,
        }
        for r in by_method
    ] + [
        {
            "group_type": "cell",
            "group": r["cell"],
            "label": f"Cell: {r['cell']}",
            **r,
        }
        for r in by_cell
    ]
    total_n = sum(int(r.get("total_count") or 0) for r in by_method)
    if total_n == 0:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="tool diagnostics",
            reason="No scenarios available to compute rejection rates.",
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Bar(
                x=[f"{r['group_type']}: {r['group']}" for r in rows],
                y=[float(r.get("rejection_rate") or 0.0) for r in rows],
                marker_color=[
                    (
                        OKABE_ITO_PALETTE[5]
                        if r["group_type"] == "method"
                        else OKABE_ITO_PALETTE[0]
                    )
                    for r in rows
                ],
                text=[
                    f"{r['rejected_count']}/{r['total_count']} ({float(r['rejection_rate']):.0%})"
                    for r in rows
                ],
                textposition="auto",
            )
        )
        fig.update_layout(
            title=f"{title} (n={total_n})",
            xaxis_title="Method / Multi-ASI Cell",
            yaxis_title="Rejection Rate",
        )
    return _make_result(
        status="ok",
        title=title,
        n=total_n,
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
        spec={
            "x_key": "label",
            "y_keys": ["rejection_rate", "total_count", "rejected_count"],
        },
    )


def build_multi_asi_audit_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Narrative-audit findings by method and multi-ASI cell (tool diagnostics)."""
    opts = options or {}
    scope = str(opts.get("scope") or "non-excluded scenarios")
    title = "Narrative Audit Findings by Method & Multi-ASI Cell"

    n_checked = int(data.get("total_scenarios_checked") or 0)
    by_method = data.get("counts_by_method") or {}
    by_cell = data.get("counts_by_cell") or {}
    rows: list[dict[str, Any]] = []
    for m, dets in sorted(by_method.items()):
        for det, cnt in sorted(dets.items()):
            rows.append({"group": f"method:{m}", "detector": det, "count": int(cnt)})
    for c, dets in sorted(by_cell.items()):
        for det, cnt in sorted(dets.items()):
            rows.append({"group": f"cell:{c}", "detector": det, "count": int(cnt)})

    if n_checked == 0 or not rows:
        return _insufficient(
            title=title,
            n=n_checked,
            scope=scope,
            badge="tool diagnostics",
            reason="No narrative audit findings recorded (or 0 scenarios checked).",
            data_rows=rows,
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Bar(
                x=[f"{r['group']} | {r['detector']}" for r in rows],
                y=[r["count"] for r in rows],
                marker_color=OKABE_ITO_PALETTE[1],
                text=[str(r["count"]) for r in rows],
                textposition="auto",
            )
        )
        fig.update_layout(
            title=f"{title} (n={n_checked})",
            xaxis_title="Group & Detector",
            yaxis_title="Finding Count",
        )
    return _make_result(
        status="ok",
        title=title,
        n=n_checked,
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
    )


def build_evolution_fitness_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Best, mean, and fixed-objective fitness per generation."""
    opts = options or {}
    min_n = int(opts.get("min_n", 2))
    scope = str(opts.get("scope") or "selected genetic experiment")
    title = "Evolutionary Fitness Trajectory"

    gens = sorted(
        list(data.get("generations") or []),
        key=lambda g: int(g.get("generation_number") or 0),
    )
    if len(gens) < min_n:
        return _insufficient(
            title=title,
            n=len(gens),
            scope=scope,
            badge="tool diagnostics",
            reason=f"Requires at least {min_n} generations (found {len(gens)}).",
            data_rows=gens,
        )

    rows = [
        {
            "generation": int(g.get("generation_number") or 0),
            "best_fitness": g.get("best_fitness"),
            "mean_fitness": g.get("mean_fitness"),
            "fixed_objective": g.get("fixed_objective"),
        }
        for g in gens
    ]
    go = _try_go(None)
    fig = None
    if go is not None:
        x_vals = [r["generation"] for r in rows]
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=[r["best_fitness"] for r in rows],
                mode="lines+markers",
                name="Best Fitness",
                line={"color": OKABE_ITO_PALETTE[0], "dash": "solid"},
                marker={"symbol": "circle"},
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=[r["mean_fitness"] for r in rows],
                mode="lines+markers",
                name="Mean Fitness",
                line={"color": OKABE_ITO_PALETTE[1], "dash": "dash"},
                marker={"symbol": "square"},
            )
        )
        if any(r["fixed_objective"] is not None for r in rows):
            fig.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=[r["fixed_objective"] for r in rows],
                    mode="lines+markers",
                    name="Fixed-Objective Score",
                    line={"color": OKABE_ITO_PALETTE[2], "dash": "dot"},
                    marker={"symbol": "diamond"},
                )
            )
        fig.update_layout(
            title=f"{title} (generations={len(rows)})",
            xaxis_title="Generation",
            yaxis_title="Score",
        )
    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
    )


def build_evolution_novelty_fitness_scatter(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Novelty vs. fitness scatter explicitly labeled 'depends on the current population'."""
    opts = options or {}
    min_n = int(opts.get("min_n", 3))
    scope = str(opts.get("scope") or "current population")
    title = "Novelty vs. Fitness (depends on the current population)"

    inds = list(data.get("individuals") or [])
    rows = [
        {
            "id": str(i.get("id") or "")[:8],
            "generation": i.get("generation_number"),
            "novelty": i.get("novelty"),
            "fitness": i.get("fitness"),
        }
        for i in inds
        if isinstance(i.get("novelty"), (int, float))
        and isinstance(i.get("fitness"), (int, float))
    ]
    if len(rows) < min_n:
        return _insufficient(
            title=title,
            n=len(rows),
            scope=scope,
            badge="tool diagnostics",
            reason=f"Requires at least {min_n} individuals with novelty and fitness scores (found {len(rows)}).",
            data_rows=rows,
        )
    if not has_effect_variance(
        [r["fitness"] for r in rows]
    ) and not has_effect_variance([r["novelty"] for r in rows]):
        return _insufficient(
            title=title,
            n=len(rows),
            scope=scope,
            badge="tool diagnostics",
            reason="Zero variance in novelty and fitness.",
            data_rows=rows,
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Scatter(
                x=[r["novelty"] for r in rows],
                y=[r["fitness"] for r in rows],
                mode="markers",
                text=[r["id"] for r in rows],
                marker={
                    "color": OKABE_ITO_PALETTE[3],
                    "symbol": "diamond",
                    "size": 9,
                },
            )
        )
        fig.update_layout(
            title=f"{title} (n={len(rows)})",
            xaxis_title="Novelty (depends on the current population)",
            yaxis_title="Fitness",
        )
    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=fig,
    )


# ---------------------------------------------------------------------------
# Tier 2 Charts (with explicit empty states)
# ---------------------------------------------------------------------------


def build_indicator_series_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Observed indicator series with realtime/backfilled markers, adequacy label, and MDC bracket."""
    opts = options or {}
    min_n = int(opts.get("min_n", 2))
    ind_name = str(data.get("name") or data.get("id") or "Indicator")
    unit = str(data.get("unit") or "")
    adequacy = data.get("adequacy") or {}
    adeq_status = str(adequacy.get("adequacy_status") or "not_evaluated")
    mdc_val = adequacy.get("mdc_value")
    scope = str(
        opts.get("scope")
        or f"reviewed source ({adequacy.get('adequacy_status') or 'not_evaluated'})"
    )
    title = f"{ind_name} (adequacy: {adeq_status})"

    series = [
        r
        for r in (data.get("series") or [])
        if isinstance(r, dict) and isinstance(r.get("value"), (int, float))
    ]
    if len(series) < min_n:
        return _insufficient(
            title=title,
            n=len(series),
            scope=scope,
            badge="world signals",
            reason=f"Fewer than {min_n} observations recorded (n={len(series)}).",
            data_rows=series,
        )

    rows = [
        {
            "observed_at": s.get("observed_at"),
            "value": float(s["value"]),
            "kind": "backfilled" if int(s.get("backfilled") or 0) else "realtime",
        }
        for s in series
        if isinstance(s.get("value"), (int, float))
    ]
    draw_lines = adeq_status in ("adequate", "marginal")
    mode = "lines+markers" if draw_lines else "markers"

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure()
        for kind, col, sym in (
            ("realtime", OKABE_ITO_PALETTE[0], "circle"),
            ("backfilled", OKABE_ITO_PALETTE[1], "triangle-up"),
        ):
            sub = [r for r in rows if r["kind"] == kind]
            if sub:
                fig.add_trace(
                    go.Scatter(
                        x=[r["observed_at"] for r in sub],
                        y=[r["value"] for r in sub],
                        mode=mode,
                        name=kind,
                        line={"color": col},
                        marker={"color": col, "symbol": sym, "size": 8},
                    )
                )
        # MDC shown as a bracket (not a band) at the latest observation
        if isinstance(mdc_val, (int, float)) and rows:
            last_x = rows[-1]["observed_at"]
            last_y = rows[-1]["value"]
            fig.add_trace(
                go.Scatter(
                    x=[last_x],
                    y=[last_y],
                    error_y={
                        "type": "constant",
                        "value": float(mdc_val),
                        "visible": True,
                        "color": OKABE_ITO_PALETTE[5],
                    },
                    mode="markers",
                    name=f"MDC bracket ({mdc_val} {unit})",
                    marker={
                        "symbol": "line-ew",
                        "size": 10,
                        "color": OKABE_ITO_PALETTE[5],
                    },
                )
            )
        fig.update_layout(
            title=f"{title} (n={len(rows)})",
            xaxis_title="Observed At",
            yaxis_title=unit or "Value",
        )

    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="world signals",
        data_rows=rows,
        figure=fig,
        extra={
            "draw_lines": draw_lines,
            "adequacy_status": adeq_status,
            "mdc_bracket": mdc_val,
        },
    )


def build_signal_coverage_adjusted_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Coverage-adjusted signal series per category (world signals)."""
    opts = options or {}
    min_n = int(opts.get("min_n", 3))
    scope = str(opts.get("scope") or "reviewed-only")
    title = "Coverage-Adjusted Signal Series by Category"

    series = list(data.get("series") or [])
    if len(series) < min_n:
        return _insufficient(
            title=title,
            n=len(series),
            scope=scope,
            badge="world signals",
            reason=f"Requires at least {min_n} time buckets (found {len(series)}).",
            data_rows=series,
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        cats = sorted({str(r.get("classification") or "other") for r in series})
        fig = go.Figure()
        for idx, cat in enumerate(cats):
            sub = [r for r in series if str(r.get("classification") or "other") == cat]
            fig.add_trace(
                go.Scatter(
                    x=[r.get("period") for r in sub],
                    y=[
                        (
                            r.get("share")
                            if "share" in r
                            else r.get("coverage_adjusted_count")
                        )
                        for r in sub
                    ],
                    mode="lines+markers",
                    name=cat,
                    line={"color": OKABE_ITO_PALETTE[idx % len(OKABE_ITO_PALETTE)]},
                    marker={"symbol": MARKER_SYMBOLS[idx % len(MARKER_SYMBOLS)]},
                )
            )
        fig.update_layout(
            title=f"{title} (n={len(series)})",
            xaxis_title="Period",
            yaxis_title="Coverage-Adjusted Count",
        )
    x_k = "period"
    y_ks = [
        k
        for k in ("share", "coverage_adjusted_count", "n", "statistic")
        if series and k in series[0]
    ]
    return _make_result(
        status="ok",
        title=title,
        n=len(series),
        scope=scope,
        badge="world signals",
        data_rows=series,
        figure=fig,
        spec={"x_key": x_k, "y_keys": y_ks or ["n"]},
    )


def build_claims_reliability_diagram(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Reliability diagram gated on configurable minimum resolved claims, with bin counts and intervals."""
    opts = options or {}
    min_resolved = int(opts.get("min_resolved", 20))
    scope = str(opts.get("scope") or "resolved claims")
    title = "Claims Reliability Diagram"

    bins = list(data.get("bins") or [])
    n_resolved = int(
        data.get("n_resolved") or sum(int(b.get("count") or 0) for b in bins)
    )
    if n_resolved < min_resolved or not bins:
        return _insufficient(
            title=title,
            n=n_resolved,
            scope=scope,
            badge="world signals",
            reason=f"Fewer than {min_resolved} resolved claims (found {n_resolved}).",
            data_rows=bins,
            conditional_note="conditional on the model structure",
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=[0, 1],
                y=[0, 1],
                mode="lines",
                name="Perfect Calibration",
                line={"color": OKABE_ITO_PALETTE[7], "dash": "dash"},
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[b.get("mean_predicted") for b in bins],
                y=[b.get("observed_rate") for b in bins],
                mode="lines+markers",
                name="Observed vs Predicted",
                text=[f"n={b.get('count')}" for b in bins],
                marker={"color": OKABE_ITO_PALETTE[0], "symbol": "circle", "size": 9},
            )
        )
        fig.update_layout(
            title=f"{title} (n={n_resolved})",
            xaxis_title="Predicted Probability",
            yaxis_title="Observed Frequency",
        )
    return _make_result(
        status="ok",
        title=title,
        n=n_resolved,
        scope=scope,
        badge="world signals",
        data_rows=bins,
        figure=fig,
        conditional_note="conditional on the model structure",
    )


def build_claims_skill_scores_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Brier and log skill-score bars against available baselines (marking missing as 'not available')."""
    opts = options or {}
    min_resolved = int(opts.get("min_resolved", 5))
    scope = str(opts.get("scope") or "resolved binary claims")
    title = "Claim Skill Scores vs. Baselines"

    n_resolved = int(data.get("n_resolved") or 0)
    skill = data.get("skill_scores") or {}
    expected_baselines = (
        "50%",
        "base_rate",
        "naive_extrapolation",
        "last_value",
        "external_forecast",
    )
    if n_resolved < min_resolved or not skill:
        return _insufficient(
            title=title,
            n=n_resolved,
            scope=scope,
            badge="world signals",
            reason=f"Requires at least {min_resolved} resolved claims (found {n_resolved}).",
        )

    rows: list[dict[str, Any]] = []
    numeric_vals: list[float] = []
    for base in expected_baselines:
        entry = skill.get(base)
        if isinstance(entry, dict) and entry.get("brier_skill") is not None:
            b_s = float(entry["brier_skill"])
            l_s = entry.get("log_skill")
            numeric_vals.append(b_s)
            rows.append(
                {
                    "baseline": base,
                    "brier_skill": b_s,
                    "log_skill": l_s,
                    "status": "available",
                }
            )
        else:
            rows.append(
                {
                    "baseline": base,
                    "brier_skill": None,
                    "log_skill": None,
                    "status": "not available",
                }
            )

    if not has_effect_variance(numeric_vals):
        return _insufficient(
            title=title,
            n=n_resolved,
            scope=scope,
            badge="world signals",
            reason="No variance across available baseline skill scores.",
            data_rows=rows,
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure(
            go.Bar(
                x=[r["baseline"] for r in rows],
                y=[r["brier_skill"] or 0.0 for r in rows],
                marker_color=OKABE_ITO_PALETTE[0],
                text=[
                    (
                        f"{r['brier_skill']:.3f}"
                        if r["brier_skill"] is not None
                        else "not available"
                    )
                    for r in rows
                ],
                textposition="auto",
            )
        )
        fig.update_layout(
            title=f"{title} (n={n_resolved})",
            xaxis_title="Baseline",
            yaxis_title="Brier Skill Score",
        )
    return _make_result(
        status="ok",
        title=title,
        n=n_resolved,
        scope=scope,
        badge="world signals",
        data_rows=rows,
        figure=fig,
    )


def build_signpost_alignment_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Alignment grouped bars (supports, against, uncertain, insufficient_data) sorted alphabetically, not normalized."""
    opts = options or {}
    scope = str(opts.get("scope") or "active discriminating signposts")
    title = "Indicator Alignment by Archetype (not probability)"

    archetypes = sorted(
        list(data.get("archetypes") or []),
        key=lambda a: str(a.get("archetype_id") or ""),
    )
    if not archetypes:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="world signals",
            reason="No active discriminating signposts evaluated yet.",
        )

    rows = [
        {
            "archetype_id": str(a.get("archetype_id") or ""),
            "supports": int(a.get("supports_count") or a.get("supports") or 0),
            "against": int(a.get("against_count") or a.get("against") or 0),
            "uncertain": int(a.get("uncertain_count") or a.get("uncertain") or 0),
            "insufficient_data": int(
                a.get("insufficient_data_count") or a.get("insufficient_data") or 0
            ),
        }
        for a in archetypes
    ]
    go = _try_go(None)
    fig = None
    if go is not None:
        x_arch = [r["archetype_id"] for r in rows]
        fig = go.Figure()
        for idx, col_key in enumerate(
            ("supports", "against", "uncertain", "insufficient_data")
        ):
            fig.add_trace(
                go.Bar(
                    x=x_arch,
                    y=[r[col_key] for r in rows],
                    name=col_key,
                    marker_color=OKABE_ITO_PALETTE[idx],
                    text=[str(r[col_key]) for r in rows],
                    textposition="auto",
                )
            )
        fig.update_layout(
            title=f"{title} (n={len(rows)} archetypes)",
            barmode="group",
            xaxis_title="Archetype (alphabetical)",
            yaxis_title="Raw Signpost Count (unnormalized, not probability)",
        )
    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="world signals",
        data_rows=rows,
        figure=fig,
    )


def build_signpost_bullet_chart(
    data: dict[str, Any], options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Bullet/interval chart of signpost evidence against threshold (conditional on model structure)."""
    opts = options or {}
    scope = str(opts.get("scope") or "evaluated signposts")
    title = "Signpost Evidence Intervals vs. Threshold"

    signposts = list(data.get("signposts") or [])
    rows = []
    for s in signposts:
        latest = s.get("latest_status") or s
        ev = latest.get("evidence_value")
        th = s.get("threshold_value")
        if isinstance(ev, (int, float)) and isinstance(th, (int, float)):
            rows.append(
                {
                    "signpost_key": str(s.get("signpost_key") or ""),
                    "evidence_value": float(ev),
                    "interval_low": latest.get("interval_low"),
                    "interval_high": latest.get("interval_high"),
                    "threshold_value": float(th),
                }
            )
    if not rows:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="world signals",
            reason="No evaluated signpost evidence values recorded yet.",
            conditional_note="conditional on the model structure",
        )

    go = _try_go(None)
    fig = None
    if go is not None:
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=[r["evidence_value"] for r in rows],
                y=[r["signpost_key"] for r in rows],
                mode="markers",
                name="Evidence Value",
                marker={"color": OKABE_ITO_PALETTE[0], "symbol": "circle", "size": 10},
            )
        )
        fig.add_trace(
            go.Scatter(
                x=[r["threshold_value"] for r in rows],
                y=[r["signpost_key"] for r in rows],
                mode="markers",
                name="Threshold",
                marker={"color": OKABE_ITO_PALETTE[5], "symbol": "line-ns", "size": 14},
            )
        )
        fig.update_layout(
            title=f"{title} (n={len(rows)})",
            xaxis_title="Value",
            yaxis_title="Signpost",
        )
    return _make_result(
        status="ok",
        title=title,
        n=len(rows),
        scope=scope,
        badge="world signals",
        data_rows=rows,
        figure=fig,
        conditional_note="conditional on the model structure",
    )


# ---------------------------------------------------------------------------
# Tier 3 Empty-State Shells
# ---------------------------------------------------------------------------


def build_stress_test_coherence_shell(
    data: Optional[dict[str, Any]] = None, options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Tier 3 shell: archetype by perturbation coherence chart (not trajectories)."""
    opts = options or {}
    scope = str(opts.get("scope") or "stress test perturbations")
    title = "Archetype by Perturbation Coherence"
    prof = list((data or {}).get("robustness_profile") or [])
    if not prof:
        return _insufficient(
            title=title,
            n=0,
            scope=scope,
            badge="tool diagnostics",
            reason="Tier 3 shell: awaiting perturbation coherence evaluations.",
        )
    rows = [
        {
            "archetype_id": str(r.get("archetype_id") or ""),
            "coherent_count": int(r.get("coherent_count") or 0),
            "conditional_count": int(r.get("conditional_count") or 0),
            "incoherent_count": int(r.get("incoherent_count") or 0),
        }
        for r in prof
    ]
    total_n = sum(int(r.get("n_runs") or 0) for r in prof)
    return _make_result(
        status="ok",
        title=title,
        n=total_n,
        scope=scope,
        badge="tool diagnostics",
        data_rows=rows,
        figure=None,
    )


def build_simulation_trajectory_shell(
    data: Optional[dict[str, Any]] = None, options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Tier 3 shell: simulation trajectories labeled 'model output under assumptions' and 'uncalibrated'."""
    return _insufficient(
        title="Simulation Trajectories (model output under assumptions, uncalibrated)",
        n=0,
        scope=str((options or {}).get("scope") or "simulation runs"),
        badge="tool diagnostics",
        reason="Tier 3 shell: run a simulation to inspect trajectories and missing source_note flags.",
        conditional_note="conditional on the model structure",
    )


def build_elicitation_responses_shell(
    data: Optional[dict[str, Any]] = None, options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Tier 3 shell: human vs LLM elicitation responses (gated on >= 3 respondents)."""
    min_resp = int((options or {}).get("min_respondents", 3))
    n_resp = int((data or {}).get("n_respondents") or 0)
    return _insufficient(
        title="Elicitation Responses (Human vs. LLM Separate)",
        n=n_resp,
        scope=str((options or {}).get("scope") or "elicitation round"),
        badge="tool diagnostics",
        reason=f"Tier 3 shell: requires at least {min_resp} respondents per panel (found {n_resp}).",
    )


def build_backtesting_replay_shell(
    data: Optional[dict[str, Any]] = None, options: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """Tier 3 shell: backtesting replay vs observed gated on evaluated outcomes."""
    n_eval = int((data or {}).get("n_evaluated") or 0)
    return _insufficient(
        title="Backtesting Replay vs. Observed",
        n=n_eval,
        scope=str((options or {}).get("scope") or "backtest runs"),
        badge="tool diagnostics",
        reason="Tier 3 shell: awaiting evaluated historical outcomes.",
    )
PHASE_SPACE_PARAMETERS: tuple[dict[str, Any], ...] = (
    {"key": "ai_capability_progression.pace", "section": "ai_capability_progression", "name": "pace", "type": "string", "enum": ["gradual", "steady", "rapid", "discontinuous"], "min": None, "max": None, "weak_signal": True},
    {"key": "ai_capability_progression.recursive_self_improvement_rate", "section": "ai_capability_progression", "name": "recursive_self_improvement_rate", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "ai_capability_progression.horizon_years", "section": "ai_capability_progression", "name": "horizon_years", "type": "integer", "enum": None, "min": 1, "max": 50, "weak_signal": False},
    {"key": "technological_development.compute_scaling", "section": "technological_development", "name": "compute_scaling", "type": "string", "enum": ["plateauing", "linear", "exponential", "paradigm_shift"], "min": None, "max": None, "weak_signal": True},
    {"key": "technological_development.algorithmic_efficiency_gain", "section": "technological_development", "name": "algorithmic_efficiency_gain", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "technological_development.hardware_bottleneck", "section": "technological_development", "name": "hardware_bottleneck", "type": "string", "enum": ["none", "energy", "semiconductor_supply", "memory_bandwidth"], "min": None, "max": None, "weak_signal": False},
    {"key": "ai_architecture.paradigm", "section": "ai_architecture", "name": "paradigm", "type": "string", "enum": ["scaled_transformers", "neuro_symbolic", "world_model_agents", "hybrid_collective", "novel_non_transformer"], "min": None, "max": None, "weak_signal": False},
    {"key": "ai_architecture.agentic_autonomy", "section": "ai_architecture", "name": "agentic_autonomy", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "ai_architecture.interpretability_level", "section": "ai_architecture", "name": "interpretability_level", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "economic_transformation.automation_displacement", "section": "economic_transformation", "name": "automation_displacement", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "economic_transformation.productivity_multiplier", "section": "economic_transformation", "name": "productivity_multiplier", "type": "number", "enum": None, "min": 1.0, "max": 20.0, "weak_signal": False},
    {"key": "economic_transformation.distribution_model", "section": "economic_transformation", "name": "distribution_model", "type": "string", "enum": ["market_concentrated", "universal_basic_income", "public_compute_dividends", "post_scarcity_commons"], "min": None, "max": None, "weak_signal": False},
    {"key": "governance_regime.regulatory_model", "section": "governance_regime", "name": "regulatory_model", "type": "string", "enum": ["laissez_faire", "industry_self_regulation", "national_licensing", "international_treaty", "compute_cap_regime"], "min": None, "max": None, "weak_signal": True},
    {"key": "governance_regime.enforcement_capacity", "section": "governance_regime", "name": "enforcement_capacity", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "governance_regime.international_coordination", "section": "governance_regime", "name": "international_coordination", "type": "string", "enum": ["fragmented", "bilateral", "multilateral_partial", "global_consensus"], "min": None, "max": None, "weak_signal": True},
    {"key": "alignment_and_control.alignment_maturity", "section": "alignment_and_control", "name": "alignment_maturity", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "alignment_and_control.corrigibility", "section": "alignment_and_control", "name": "corrigibility", "type": "string", "enum": ["verified_corrigible", "conditionally_stable", "fragile", "unaligned"], "min": None, "max": None, "weak_signal": True},
    {"key": "alignment_and_control.deception_risk", "section": "alignment_and_control", "name": "deception_risk", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "geopolitical_competition.race_intensity", "section": "geopolitical_competition", "name": "race_intensity", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "geopolitical_competition.polarity", "section": "geopolitical_competition", "name": "polarity", "type": "string", "enum": ["unipolar", "bipolar", "multipolar", "non_state_dominated"], "min": None, "max": None, "weak_signal": True},
    {"key": "geopolitical_competition.espionage_and_proliferation", "section": "geopolitical_competition", "name": "espionage_and_proliferation", "type": "string", "enum": ["contained", "moderate_leakage", "open_weights_diffusion", "uncontrolled"], "min": None, "max": None, "weak_signal": False},
    {"key": "human_ai_relationship.integration_mode", "section": "human_ai_relationship", "name": "integration_mode", "type": "string", "enum": ["tool_assistance", "cognitive_augmentation", "delegated_governance", "marginalization", "symbiotic_coevolution"], "min": None, "max": None, "weak_signal": False},
    {"key": "human_ai_relationship.human_agency_preservation", "section": "human_ai_relationship", "name": "human_agency_preservation", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "human_ai_relationship.societal_trust", "section": "human_ai_relationship", "name": "societal_trust", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "technological_concentration.market_structure", "section": "technological_concentration", "name": "market_structure", "type": "string", "enum": ["monopoly", "oligopoly", "competitive_ecosystem", "decentralized_mesh"], "min": None, "max": None, "weak_signal": True},
    {"key": "technological_concentration.open_source_viability", "section": "technological_concentration", "name": "open_source_viability", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": True},
    {"key": "technological_concentration.frontier_actor_count", "section": "technological_concentration", "name": "frontier_actor_count", "type": "integer", "enum": None, "min": 1, "max": 100, "weak_signal": False},
    {"key": "asi_emergence.emergence_mode", "section": "asi_emergence", "name": "emergence_mode", "type": "string", "enum": ["single_system_breakout", "distributed_collective_intelligence", "institutional_cyborg_network", "constrained_oracle_architecture"], "min": None, "max": None, "weak_signal": False},
    {"key": "asi_emergence.takeoff_speed", "section": "asi_emergence", "name": "takeoff_speed", "type": "string", "enum": ["soft_multi_decade", "moderate_years", "hard_months", "acute_days"], "min": None, "max": None, "weak_signal": False},
    {"key": "asi_emergence.strategic_decisiveness", "section": "asi_emergence", "name": "strategic_decisiveness", "type": "number", "enum": None, "min": 0.0, "max": 1.0, "weak_signal": False},
    {"key": "multi_asi.number_of_asis", "section": "multi_asi", "name": "number_of_asis", "type": "string", "enum": ["one", "two_to_three", "many", "not_specified"], "min": None, "max": None, "weak_signal": False},
    {"key": "multi_asi.capability_distribution", "section": "multi_asi", "name": "capability_distribution", "type": "string", "enum": ["one_dominant", "roughly_equal", "power_law", "not_applicable"], "min": None, "max": None, "weak_signal": False},
    {"key": "multi_asi.inter_asi_alignment", "section": "multi_asi", "name": "inter_asi_alignment", "type": "string", "enum": ["aligned", "partial", "misaligned", "not_applicable"], "min": None, "max": None, "weak_signal": False},
    {"key": "multi_asi.inter_asi_interaction", "section": "multi_asi", "name": "inter_asi_interaction", "type": "string", "enum": ["cooperative", "competitive", "mixed", "isolated", "not_applicable"], "min": None, "max": None, "weak_signal": False},
    {"key": "multi_asi.control_structure", "section": "multi_asi", "name": "control_structure", "type": "string", "enum": ["independent", "nested", "not_applicable"], "min": None, "max": None, "weak_signal": False},
)

_PHASE_SPACE_PARAM_MAP: dict[str, dict[str, Any]] = {
    p["key"]: p for p in PHASE_SPACE_PARAMETERS
}

_LEGACY_FLAT_PARAM_ALIASES: dict[str, tuple[str, ...]] = {
    "ai_capability_progression.horizon_years": ("horizon_years",),
    "asi_emergence.takeoff_speed": ("takeoff_speed",),
    "governance_regime.regulatory_model": ("governance_regime",),
    "technological_concentration.market_structure": ("market_structure",),
    "technological_concentration.frontier_actor_count": ("key_actors_count",),
    "economic_transformation.productivity_multiplier": ("productivity_multiplier",),
    "geopolitical_competition.race_intensity": ("geopolitical_tension",),
    "alignment_and_control.alignment_maturity": ("alignment_difficulty",),
}


def extract_scenario_parameter_value(params: Any, key: str) -> Any:
    """Extract a parameter value from nested v1/v2 or flat legacy scenario parameter dicts."""
    if not isinstance(params, dict):
        return None
    if "." in key:
        sec, name = key.split(".", 1)
        sec_obj = params.get(sec)
        if isinstance(sec_obj, dict) and name in sec_obj:
            return sec_obj[name]
    if key in params:
        return params[key]
    for alias in _LEGACY_FLAT_PARAM_ALIASES.get(key, ()):
        if alias in params:
            return params[alias]
    return None


def _phase_space_cell_offset(idx: int, total: int, span: float = 0.28) -> tuple[float, float]:
    if total <= 1:
        return 0.0, 0.0
    cols = max(1, math.ceil(math.sqrt(total)))
    rows = max(1, math.ceil(total / cols))
    col = idx % cols
    row = idx // cols
    dx = ((col / max(1, cols - 1)) - 0.5) * 2.0 * span if cols > 1 else 0.0
    dy = ((row / max(1, rows - 1)) - 0.5) * 2.0 * span if rows > 1 else 0.0
    return dx, dy


def build_scenario_phase_space_chart(
    scenarios: Sequence[dict[str, Any]],
    *,
    x_param: str = "asi_emergence.emergence_mode",
    y_param: str = "geopolitical_competition.polarity",
    size_param: Optional[str] = "asi_emergence.strategic_decisiveness",
    color_param: str = "__weak_signal__",
    opts: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build a 2D+size scenario phase space chart supporting categorical, numeric, and mixed axes."""
    options = opts or {}
    x_meta = _PHASE_SPACE_PARAM_MAP.get(
        x_param,
        {"key": x_param, "section": "", "name": x_param, "type": "string", "enum": None, "min": None, "max": None},
    )
    y_meta = _PHASE_SPACE_PARAM_MAP.get(
        y_param,
        {"key": y_param, "section": "", "name": y_param, "type": "string", "enum": None, "min": None, "max": None},
    )
    size_key = None if not size_param or size_param == "__uniform__" else size_param
    size_meta = _PHASE_SPACE_PARAM_MAP.get(size_key) if size_key else None

    title = f"Scenario Phase Space: {x_meta['name']} vs. {y_meta['name']}"
    scope = str(options.get("scope") or "scenarios")
    badge = str(options.get("badge") or "exploratory analysis")

    extracted: list[dict[str, Any]] = []
    for sc in scenarios:
        params = sc.get("parameters") or {}
        xv = extract_scenario_parameter_value(params, x_param)
        yv = extract_scenario_parameter_value(params, y_param)
        if xv is None or yv is None:
            continue
        sv = extract_scenario_parameter_value(params, size_key) if size_key else None
        linked = int(sc.get("linked_signals") or len(sc.get("weak_signals") or []))
        if color_param == "__weak_signal__":
            cgroup = "Weak-Signal Shifted" if linked > 0 else "Baseline"
        else:
            cv = extract_scenario_parameter_value(params, color_param)
            cgroup = str(cv) if cv is not None else "unspecified"
        extracted.append(
            {
                "id": str(sc.get("id") or ""),
                "title": str(sc.get("title") or "Untitled"),
                "x_val": xv,
                "y_val": yv,
                "size_val": sv,
                "color_group": cgroup,
                "linked_signals": linked,
                "generation_method": str(sc.get("generation_method") or "unknown"),
            }
        )

    if len(extracted) < 2:
        return _insufficient(
            title=title,
            n=len(extracted),
            scope=scope,
            badge=badge,
            reason=(
                f"Need at least 2 scenarios with both '{x_param}' and '{y_param}' populated "
                f"(found {len(extracted)})."
            ),
        )

    x_is_cat = x_meta["type"] == "string" or any(isinstance(r["x_val"], str) for r in extracted)
    y_is_cat = y_meta["type"] == "string" or any(isinstance(r["y_val"], str) for r in extracted)

    if x_is_cat and y_is_cat:
        plot_mode = "categorical_grid"
    elif not x_is_cat and not y_is_cat:
        plot_mode = "continuous"
    else:
        plot_mode = "mixed"

    x_cats: list[str] = []
    if x_is_cat:
        seen_x = {str(r["x_val"]) for r in extracted}
        base_x = [c for c in (x_meta.get("enum") or []) if c in seen_x] if options.get("compact_categories") else list(x_meta.get("enum") or [])
        x_cats = list(dict.fromkeys([*base_x, *sorted(seen_x)]))

    y_cats: list[str] = []
    if y_is_cat:
        seen_y = {str(r["y_val"]) for r in extracted}
        base_y = [c for c in (y_meta.get("enum") or []) if c in seen_y] if options.get("compact_categories") else list(y_meta.get("enum") or [])
        y_cats = list(dict.fromkeys([*base_y, *sorted(seen_y)]))

    # Bucket for deterministic beeswarm/spread offsets on categorical axes
    buckets: dict[tuple[Any, Any], list[dict[str, Any]]] = {}
    for r in extracted:
        bx = str(r["x_val"]) if x_is_cat else "num"
        by = str(r["y_val"]) if y_is_cat else "num"
        buckets.setdefault((bx, by), []).append(r)

    s_min = float(size_meta["min"]) if size_meta and size_meta.get("min") is not None else 0.0
    s_max = float(size_meta["max"]) if size_meta and size_meta.get("max") is not None else 1.0
    if size_key:
        num_sizes = [float(r["size_val"]) for r in extracted if isinstance(r["size_val"], (int, float)) and not isinstance(r["size_val"], bool)]
        if num_sizes and size_meta is None:
            s_min, s_max = min(num_sizes), max(num_sizes)

    data_rows: list[dict[str, Any]] = []
    for (bx, by), group_items in buckets.items():
        for idx, r in enumerate(group_items):
            dx, dy = _phase_space_cell_offset(idx, len(group_items))
            xp = (x_cats.index(str(r["x_val"])) + dx) if x_is_cat else float(r["x_val"])
            yp = (y_cats.index(str(r["y_val"])) + dy) if y_is_cat else float(r["y_val"])

            raw_sv = r["size_val"]
            if size_key and isinstance(raw_sv, (int, float)) and not isinstance(raw_sv, bool):
                norm_s = (float(raw_sv) - s_min) / max(1e-9, s_max - s_min) if s_max > s_min else 0.5
                norm_s = max(0.0, min(1.0, norm_s))
                marker_px = round(10.0 + norm_s * 18.0, 2)
            else:
                marker_px = 12.0

            data_rows.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "x_param": x_param,
                    "y_param": y_param,
                    "x_val": r["x_val"],
                    "y_val": r["y_val"],
                    "x_plot": round(xp, 4),
                    "y_plot": round(yp, 4),
                    "size_param": size_key or "uniform",
                    "size_val": raw_sv if raw_sv is not None else "n/a",
                    "marker_size": marker_px,
                    "color_group": r["color_group"],
                    "linked_signals": r["linked_signals"],
                    "generation_method": r["generation_method"],
                }
            )

    go = _try_go(options)
    fig = None
    if go is not None:
        fig = go.Figure()
        groups = list(dict.fromkeys(r["color_group"] for r in data_rows))
        for g_idx, g_name in enumerate(groups):
            sub = [r for r in data_rows if r["color_group"] == g_name]
            hover_texts = [
                (
                    f"<b>{r['title']}</b><br>"
                    f"{x_param}: {r['x_val']}<br>"
                    f"{y_param}: {r['y_val']}<br>"
                    f"Size ({r['size_param']}): {r['size_val']}<br>"
                    f"Linked signals: {r['linked_signals']}"
                )
                for r in sub
            ]
            fig.add_trace(
                go.Scatter(
                    x=[r["x_plot"] for r in sub],
                    y=[r["y_plot"] for r in sub],
                    mode="markers",
                    name=g_name,
                    text=hover_texts,
                    hoverinfo="text",
                    marker=dict(
                        size=[r["marker_size"] for r in sub],
                        color=OKABE_ITO_PALETTE[g_idx % len(OKABE_ITO_PALETTE)],
                        symbol=MARKER_SYMBOLS[g_idx % len(MARKER_SYMBOLS)],
                        opacity=0.88,
                        line=dict(width=1, color="#0f172a"),
                    ),
                )
            )
        xaxis_cfg: dict[str, Any] = {"title": x_param}
        yaxis_cfg: dict[str, Any] = {"title": y_param}
        if x_is_cat:
            xaxis_cfg.update(
                {
                    "tickmode": "array",
                    "tickvals": list(range(len(x_cats))),
                    "ticktext": [c.replace("_", " ") for c in x_cats],
                    "range": [-0.5, len(x_cats) - 0.5],
                }
            )
        if y_is_cat:
            yaxis_cfg.update(
                {
                    "tickmode": "array",
                    "tickvals": list(range(len(y_cats))),
                    "ticktext": [c.replace("_", " ") for c in y_cats],
                    "range": [-0.5, len(y_cats) - 0.5],
                }
            )
        fig.update_layout(
            title=f"{title} (n={len(data_rows)})",
            xaxis=xaxis_cfg,
            yaxis=yaxis_cfg,
            margin=dict(t=44, b=50, l=70, r=20),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        )

    spec_extra = {
        "chart_type": "phase_space",
        "plot_mode": plot_mode,
        "x_param": x_param,
        "y_param": y_param,
        "size_param": size_key or "uniform",
        "color_param": color_param,
        "x_categories": x_cats,
        "y_categories": y_cats,
    }
    return _make_result(
        status="ok",
        title=title,
        n=len(data_rows),
        scope=scope,
        badge=badge,
        data_rows=data_rows,
        figure=fig,
        conditional_note=f"Mode: {plot_mode.replace('_', ' ')} | Size: {size_key or 'uniform'}",
        spec=spec_extra,
    )
