"""Static Matplotlib renderer for Session 26 chart specs in OASIOS PDF reports."""

from __future__ import annotations

import textwrap
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analysis.chart_builders import MARKER_SYMBOLS, OKABE_ITO_PALETTE


def _abbrev_label(label: Any, max_len: int = 18) -> str:
    s = str(label or "").replace("_", " ").strip()
    if len(s) <= max_len:
        return s
    return textwrap.shorten(s, width=max_len, placeholder="...")


def _mpl_marker(sym: str) -> str:
    return {
        "circle": "o",
        "square": "s",
        "diamond": "D",
        "triangle-up": "^",
        "cross": "+",
        "x": "x",
    }.get(sym, "o")


def render_chart_to_matplotlib(
    result: dict[str, Any],
    *,
    width: float = 6.2,
    height: float = 2.6,
) -> tuple[Any, str]:
    """Render a Session 26 chart_builders result (data + spec) to a Matplotlib Figure and alt text."""
    spec = result.get("spec") or {}
    meta = result.get("metadata") or {}
    title = str(result.get("title") or spec.get("title") or "Chart")
    n_val = meta.get("n", 0)
    scope = str(meta.get("scope") or "all")
    badge = str(meta.get("badge") or "tool diagnostics")
    alt_text = str(
        result.get("alt_text")
        or spec.get("alt_text")
        or f"{title} (n={n_val}, scope={scope}, label={badge})"
    )

    fig, ax = plt.subplots(figsize=(width, height), dpi=150)

    if result.get("status") == "insufficient_data" or not result.get("data_rows"):
        reason = str(result.get("reason") or "Below minimum data threshold.")
        ax.axis("off")
        ax.set_facecolor("#f8fafc")
        ax.text(
            0.5,
            0.60,
            f"Insufficient data - {title}",
            ha="center",
            va="center",
            fontsize=10,
            fontweight="bold",
            color="#334155",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.35,
            f"{reason}\n(n={n_val} | scope={scope} | {badge})",
            ha="center",
            va="center",
            fontsize=8.5,
            color="#475569",
            transform=ax.transAxes,
        )
        fig.tight_layout()
        return fig, alt_text

    rows = list(result.get("data_rows") or [])
    palette = list(spec.get("palette") or OKABE_ITO_PALETTE)
    chart_type = str(spec.get("chart_type") or "bar")

    # 0. Scenario Phase Space (categorical grid, continuous, or mixed)
    if chart_type == "phase_space":
        x_cats = list(spec.get("x_categories") or [])
        y_cats = list(spec.get("y_categories") or [])
        groups = list(dict.fromkeys(str(r.get("color_group") or "All") for r in rows))
        for g_idx, g_name in enumerate(groups):
            sub = [r for r in rows if str(r.get("color_group") or "All") == g_name]
            xs = [float(r.get("x_plot") or 0.0) for r in sub]
            ys = [float(r.get("y_plot") or 0.0) for r in sub]
            sizes = [max(25.0, float(r.get("marker_size") or 12.0) * 5.0) for r in sub]
            ax.scatter(
                xs,
                ys,
                s=sizes,
                color=palette[g_idx % len(palette)],
                marker=_mpl_marker(MARKER_SYMBOLS[g_idx % len(MARKER_SYMBOLS)]),
                alpha=0.85,
                edgecolors="#0f172a",
                linewidths=0.6,
                label=_abbrev_label(g_name, 22),
            )
        if x_cats:
            ax.set_xticks(range(len(x_cats)))
            ax.set_xticklabels([_abbrev_label(c.replace("_", " "), 18) for c in x_cats], rotation=18, ha="right", fontsize=7)
            ax.set_xlim(-0.5, len(x_cats) - 0.5)
            for bx in range(len(x_cats) + 1):
                ax.axvline(bx - 0.5, color="#cbd5e1", linewidth=0.6, linestyle="-")
        if y_cats:
            ax.set_yticks(range(len(y_cats)))
            ax.set_yticklabels([_abbrev_label(c.replace("_", " "), 18) for c in y_cats], fontsize=7)
            ax.set_ylim(-0.5, len(y_cats) - 0.5)
            for by in range(len(y_cats) + 1):
                ax.axhline(by - 0.5, color="#cbd5e1", linewidth=0.6, linestyle="-")
        if not x_cats and not y_cats:
            ax.grid(True, linestyle="--", linewidth=0.5, alpha=0.5)
        ax.set_xlabel(_abbrev_label(spec.get("x_param") or "X", 34), fontsize=8)
        ax.set_ylabel(_abbrev_label(spec.get("y_param") or "Y", 34), fontsize=8)
        ax.set_title(f"{title} (n={n_val})", fontsize=9.5, fontweight="bold")
        if len(groups) > 1:
            ax.legend(fontsize=7, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=3)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        fig.tight_layout()
        return fig, alt_text

    # 1. True 2D Heatmap (e.g. Figure 1: Collection Coverage source x ISO week)
    if chart_type == "heatmap" or (
        rows
        and "source_id" in rows[0]
        and "iso_week" in rows[0]
        and "items_kept" in rows[0]
    ):
        sources = sorted({str(r.get("source_id") or "") for r in rows})[:14]
        weeks = sorted(
            {str(r.get("iso_week") or "") for r in rows if r.get("iso_week")}
        )[-12:]
        if sources and weeks:
            grid = [[0 for _ in weeks] for _ in sources]
            lookup = {
                (str(r.get("source_id") or ""), str(r.get("iso_week") or "")): int(
                    r.get("items_kept") or 0
                )
                for r in rows
            }
            for i, s in enumerate(sources):
                for j, w in enumerate(weeks):
                    grid[i][j] = lookup.get((s, w), 0)
            im = ax.imshow(grid, aspect="auto", cmap="YlGnBu")
            ax.set_xticks(range(len(weeks)))
            ax.set_xticklabels(weeks, rotation=30, ha="right", fontsize=7)
            ax.set_yticks(range(len(sources)))
            ax.set_yticklabels([_abbrev_label(s, 18) for s in sources], fontsize=7)
            for i in range(len(sources)):
                for j in range(len(weeks)):
                    ax.text(
                        j,
                        i,
                        str(grid[i][j]),
                        ha="center",
                        va="center",
                        fontsize=6.5,
                        color="#0f172a",
                    )
            fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02, label="Items Kept")
            ax.set_title(f"{title} (n={n_val})", fontsize=9.5, fontweight="bold")
            fig.tight_layout()
            return fig, alt_text

    # 2. Figure 12: Multi-ASI rejection grouped by method and cell with rate on secondary axis
    if rows and "group_type" in rows[0] and "rejection_rate" in rows[0]:
        labels = [
            f"{'M' if r['group_type'] == 'method' else 'C'}: {_abbrev_label(r.get('group'), 14)}"
            for r in rows[:12]
        ]
        xs = list(range(len(labels)))
        totals = [int(r.get("total_count") or 0) for r in rows[:12]]
        rejected = [int(r.get("rejected_count") or 0) for r in rows[:12]]
        rates = [float(r.get("rejection_rate") or 0.0) * 100.0 for r in rows[:12]]

        ax.bar(
            [x - 0.18 for x in xs], totals, width=0.35, color=palette[0], label="Total"
        )
        b2 = ax.bar(
            [x + 0.18 for x in xs],
            rejected,
            width=0.35,
            color=palette[5],
            hatch="//",
            label="Rejected",
        )
        ax.set_ylabel("Scenario Count", fontsize=8)
        ax.set_xticks(xs)
        ax.set_xticklabels(labels, rotation=25, ha="right", fontsize=7.5)

        ax2 = ax.twinx()
        ax2.plot(
            xs,
            rates,
            color=palette[3],
            marker="D",
            markersize=5,
            linewidth=1.5,
            label="Rejection Rate (%)",
        )
        ax2.set_ylabel("Rejection Rate (%)", fontsize=8)
        ax2.set_ylim(0, max(100.0, max(rates or [0.0]) * 1.15))

        for bar, val in zip(b2, rejected):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height(),
                str(val),
                ha="center",
                va="bottom",
                fontsize=7,
            )

        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(
            h1 + h2,
            l1 + l2,
            fontsize=7,
            frameon=False,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.26),
            ncol=3,
        )
        ax.set_title(f"{title} (n={n_val})", fontsize=9.5, fontweight="bold")
        ax.spines["top"].set_visible(False)
        ax2.spines["top"].set_visible(False)
        fig.tight_layout()
        return fig, alt_text

    # 3. Line/marker series (e.g. Figure 8 shares per category over weeks, or Figure 3 distinct colors+markers)
    if chart_type == "line_markers" or (
        rows and "period" in rows[0] and "classification" in rows[0]
    ):
        cats = sorted({str(r.get("classification") or "other") for r in rows})[:8]
        periods = sorted({str(r.get("period") or "") for r in rows})
        for idx, cat in enumerate(cats):
            sub = {
                str(r.get("period") or ""): float(
                    r.get("share")
                    if "share" in r
                    else (r.get("coverage_adjusted_count") or 0.0)
                )
                for r in rows
                if str(r.get("classification") or "other") == cat
            }
            ys = [sub.get(p, 0.0) for p in periods]
            ax.plot(
                range(len(periods)),
                ys,
                color=palette[idx % len(palette)],
                marker=_mpl_marker(MARKER_SYMBOLS[idx % len(MARKER_SYMBOLS)]),
                markersize=4.5,
                linewidth=1.4,
                label=_abbrev_label(cat, 18),
            )
        ax.set_xticks(range(len(periods)))
        ax.set_xticklabels(periods, rotation=25, ha="right", fontsize=7)
        ax.set_ylabel("Share" if rows and "share" in rows[0] else "Value", fontsize=8)
        ax.set_title(f"{title} (n={n_val})", fontsize=9.5, fontweight="bold")
        ax.legend(
            fontsize=6.5,
            frameon=False,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.25),
            ncol=3,
        )
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        fig.tight_layout()
        return fig, alt_text

    # Default grouped/single bar chart
    x_key = str(spec.get("x_key") or list(rows[0].keys())[0])
    y_keys = list(spec.get("y_keys") or [])
    if not y_keys:
        y_keys = [
            k
            for k in rows[0].keys()
            if k != x_key
            and any(
                isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool)
                for r in rows
            )
        ]

    x_labels = [_abbrev_label(r.get(x_key), 18) for r in rows[:16]]
    xs = list(range(len(x_labels)))

    if not y_keys:
        ax.axis("off")
        ax.text(
            0.5,
            0.5,
            f"{title} (n={n_val}, {len(rows)} rows)",
            ha="center",
            va="center",
            fontsize=9.5,
            transform=ax.transAxes,
        )
        fig.tight_layout()
        return fig, alt_text

    n_series = min(len(y_keys), 4)
    bar_width = 0.78 / max(n_series, 1)
    hatches = ["", "//", "..", "xx"]
    for s_idx, yk in enumerate(y_keys[:n_series]):
        vals = [
            float(r.get(yk) or 0.0) if isinstance(r.get(yk), (int, float)) else 0.0
            for r in rows[:16]
        ]
        offsets = [x + (s_idx - (n_series - 1) / 2.0) * bar_width for x in xs]
        bars = ax.bar(
            offsets,
            vals,
            width=bar_width,
            color=palette[s_idx % len(palette)],
            hatch=hatches[s_idx % len(hatches)],
            edgecolor="#1e293b",
            linewidth=0.4,
            label=_abbrev_label(yk, 18),
        )
        for bar, val in zip(bars, vals):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height(),
                f"{val:.2g}" if isinstance(val, float) and val % 1 else f"{int(val)}",
                ha="center",
                va="bottom",
                fontsize=7,
                color="#0f172a",
            )

    ax.set_xticks(xs)
    ax.set_xticklabels(x_labels, rotation=25, ha="right", fontsize=7.5)
    ax.tick_params(axis="y", labelsize=8)
    ax.set_title(f"{title} (n={n_val})", fontsize=9.5, fontweight="bold")
    if n_series > 1:
        ax.legend(
            fontsize=7,
            frameon=False,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.26),
            ncol=3,
        )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    return fig, alt_text
