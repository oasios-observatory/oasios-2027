"""Streamlit view for OASIOS Morphological Consistency Matrix."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from analysis.chart_builders import build_consistency_matrix_heatmap
from interface import ServiceContext
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide
from parameter_engine.consistency_matrix import (
    EXAMPLE_MATRIX_LABEL,
    ConsistencyMatrixError,
    is_example_matrix_version,
    load_consistency_matrix,
)


def load_consistency_overview(
    ctx: ServiceContext,
    *,
    matrix_path: str | Path = Path("config/consistency_matrix.yaml"),
) -> dict[str, Any]:
    """Load consistency matrix, coverage metrics, and rated pairs."""
    try:
        matrix = load_consistency_matrix(matrix_path)
    except ConsistencyMatrixError as exc:
        return {"error": str(exc), "coverage": None, "pairs": []}

    scenarios = ctx.scenarios.get_all() if hasattr(ctx, "scenarios") else []
    coverage = matrix.compute_coverage(existing_scenarios=scenarios)
    pairs = [
        {
            "param_a": p.param_a,
            "value_a": p.value_a,
            "param_b": p.param_b,
            "value_b": p.value_b,
            "rating": p.rating,
            "reason": p.reason,
        }
        for p in matrix.pairs
    ]
    return {"error": None, "coverage": coverage, "pairs": pairs}


def render(ctx: ServiceContext) -> None:
    """Render the Consistency Matrix page."""
    import streamlit as st

    st.header("Morphological Consistency Matrix")
    render_page_guide("consistency")
    st.caption(
        "Inspectable, versioned pairwise parameter ratings (consistent, conditional, inconsistent) "
        "and their share of excluded parameter space."
    )

    ov = load_consistency_overview(ctx)
    if ov.get("error"):
        st.error(ov["error"])
        return

    cov = ov["coverage"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Matrix Version", cov["version"])
    if is_example_matrix_version(cov.get("version")):
        st.warning(f"Matrix version {cov.get('version')}: {EXAMPLE_MATRIX_LABEL}.")
    c2.metric("Total Pairs", cov["total_pairs"])
    c3.metric("Excluded Share", f"{cov['excluded_share']:.1%}")
    c4.metric("Existing Inconsistent Scenarios", cov["existing_scenarios_inconsistent"])

    cm_chart = build_consistency_matrix_heatmap(
        {"pairs": ov["pairs"]},
        {"scope": "consistency_matrix"},
    )
    render_chart_result(st, cm_chart, key="cm_heatmap")
    from analysis.canonical_counts import get_canonical_matrix_summary

    v2_sum = get_canonical_matrix_summary()
    v2_counts = v2_sum.get("counts") or {}
    unrated_n = int(v2_counts.get("unrated", 0))
    v2_total = int(v2_sum.get("unique_total") or sum(v2_counts.values()) or 0)
    v2_share = float(v2_sum.get("unrated_share") or 0.0)
    st.caption(
        f"Canonical Matrix v2 unrated unique pairs: **{unrated_n}/{v2_total} ({v2_share:.1%})** — use 'Edit Consistency Matrix Rating (Human Authorship)' below to rate unrated pairs."
    )
    rating_filter = st.selectbox(
        "Filter by rating",
        ["inconsistent", "conditional", "consistent", "unrated", "all"],
        index=0,
        key="cm_rating_filter",
    )
    reason_query = (
        st.text_input("Filter by reason text", value="", key="cm_reason_query")
        .strip()
        .lower()
    )

    rows = ov["pairs"]
    if rating_filter != "all":
        rows = [r for r in rows if r["rating"] == rating_filter]
    if reason_query:
        rows = [r for r in rows if reason_query in str(r.get("reason") or "").lower()]

    st.dataframe(rows, width="stretch")

    with st.expander(
        "Edit Consistency Matrix Rating (Human Authorship)", expanded=False
    ):
        st.caption(
            "Guideline: Updates `config/consistency_matrix.yaml` with a named human `rated_by` and date. "
            "`conditional` and `inconsistent` ratings require a non-empty `reason`."
        )
        all_pairs = ov["pairs"]
        if all_pairs:
            pair_labels = {
                f"{p['param_a']}={p['value_a']} + {p['param_b']}={p['value_b']} [{p['rating']}]": p
                for p in all_pairs
            }
            sel_p = st.selectbox(
                "Select pair", list(pair_labels.keys()), key="cm_edit_pair"
            )
            cur_p = pair_labels[sel_p]
            c_r1, c_r2 = st.columns(2)
            with c_r1:
                new_rating = st.selectbox(
                    "New rating",
                    ["consistent", "conditional", "inconsistent"],
                    index=["consistent", "conditional", "inconsistent"].index(
                        cur_p["rating"]
                        if cur_p["rating"]
                        in ("consistent", "conditional", "inconsistent")
                        else "consistent"
                    ),
                    key="cm_edit_rating",
                )
            with c_r2:
                rated_by = st.text_input("Rated by (human author)", key="cm_edit_by")
            new_reason = st.text_input(
                "Reason / rationale",
                value=str(cur_p.get("reason") or ""),
                key="cm_edit_reason",
            )
            from interface.safeguards import (
                assert_writable_db,
                is_demo_db,
                require_acting_person,
                require_confirmation,
            )

            cm_confirm = st.checkbox("Confirm: save matrix rating", key="cm_confirm")
            if st.button(
                "Save Matrix Rating",
                key="cm_save_btn",
                disabled=is_demo_db(ctx.db_path),
            ):
                try:
                    assert_writable_db(ctx.db_path)
                    require_acting_person(
                        rated_by, "saving a consistency matrix rating"
                    )
                    require_confirmation(
                        cm_confirm, "saving a consistency matrix rating"
                    )
                except Exception as exc:
                    st.error(str(exc))
                    return
                if not rated_by.strip():
                    st.warning("Human `rated_by` author name is required.")
                elif (
                    new_rating in ("conditional", "inconsistent")
                    and not new_reason.strip()
                ):
                    st.warning(f"Rating '{new_rating}' requires a non-empty reason.")
                else:
                    from datetime import datetime, timezone

                    from parameter_engine.consistency_matrix import _parse_yaml_or_json

                    mpath = Path("config/consistency_matrix.yaml")
                    raw = _parse_yaml_or_json(mpath.read_text(encoding="utf-8"))
                    raw["rated_by"] = rated_by.strip()
                    raw["rated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                    for item in raw.get("pairs") or []:
                        if (
                            item.get("param_a") == cur_p["param_a"]
                            and item.get("value_a") == cur_p["value_a"]
                            and item.get("param_b") == cur_p["param_b"]
                            and item.get("value_b") == cur_p["value_b"]
                        ):
                            item["rating"] = new_rating
                            item["reason"] = new_reason.strip()
                            break
                    try:
                        import yaml  # type: ignore

                        mpath.write_text(
                            yaml.safe_dump(raw, sort_keys=False), encoding="utf-8"
                        )
                    except ImportError:
                        import json

                        mpath.write_text(json.dumps(raw, indent=2), encoding="utf-8")
                    st.success("Saved consistency matrix rating.")
                    st.rerun()
