"""Tests for the new OASIOS dashboard views (KG, Claims Calibration, Backtesting, Simulation, Review)."""

from __future__ import annotations

import re
from pathlib import Path

from interface import (
    backtesting_view,
    claims_view,
    knowledge_graph_view,
    open_services,
    simulation_view,
    triggers_view,
)


def test_new_dashboard_view_loaders(tmp_path: Path) -> None:
    ctx = open_services(db_path=tmp_path / "dash_views.db", with_ollama=False)
    try:
        kg_ov = knowledge_graph_view.load_kg_overview(ctx)
        kg_graph = knowledge_graph_view.build_kg_graph_data(ctx)
        assert "nodes" in kg_graph and "edges" in kg_graph
        assert "entities" in kg_ov
        assert "pending_mentions" in kg_ov
        assert "co_mentions" in kg_ov

        bt_ov = backtesting_view.load_backtesting_overview(ctx)
        assert bt_ov["plan_hash"]
        assert "runs" in bt_ov

        sim_ov = simulation_view.load_simulation_overview(
            ctx, model_name="system_dynamics"
        )
        assert sim_ov["model_version"] == "sd_v1.0"
        assert sim_ov["one_at_a_time"]["n_parameters"] > 0
        assert sim_ov["morris"]["n_trajectories"] == 6

        cal_ov = claims_view.load_claims_calibration(ctx)
        assert cal_ov["scored"]["reliability"]["status"] == "insufficient_data"

        rev_ov = triggers_view.load_review_and_export_overview(ctx)
        assert "review_queue" in rev_ov
        assert "snapshots" in rev_ov
    finally:
        ctx.close()


def test_no_banned_terms_in_new_dashboard_views() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in (
        "interface/knowledge_graph_view.py",
        "interface/backtesting_view.py",
        "interface/simulation_view.py",
    ):
        text = Path(cf).read_text(encoding="utf-8")
        assert not banned.search(text), f"Banned term found in {cf}"
