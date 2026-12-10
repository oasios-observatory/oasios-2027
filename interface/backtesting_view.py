"""Local Streamlit view for OASIOS As-Of Backtesting & Outcome Comparison."""

from __future__ import annotations

from typing import Any

from analysis.backtesting import (
    compute_plan_hash,
    load_backtest_plan,
    run_backtest,
)
from analysis.chart_builders import build_backtesting_replay_shell
from database.repositories.backtest_repository import BacktestRepository
from interface import ServiceContext
from interface.chart_renderer import render_chart_result
from interface.ui_guides import render_page_guide


def load_backtesting_overview(ctx: ServiceContext) -> dict[str, Any]:
    """Load pre-registered backtest plan, plan hash, and persisted backtest runs."""
    plan = load_backtest_plan()
    plan_hash = compute_plan_hash(plan)
    bt_repo = BacktestRepository(ctx.database)
    runs = bt_repo.list_backtest_runs(limit=20)
    latest_detail = bt_repo.get_backtest_run(str(runs[0]["id"])) if runs else None
    return {
        "plan": plan,
        "plan_hash": plan_hash,
        "runs": runs,
        "latest_run": latest_detail,
    }


def render(ctx: ServiceContext) -> None:
    """Render the Backtesting page with brief descriptions for every command and table."""
    import streamlit as st

    st.header("As-Of Backtesting")
    render_page_guide("backtesting")
    st.caption(
        "Replays stored snapshots at past as-of dates using fetched_at (excluding backfilled=1 rows) "
        "to check trend and signpost flags against later observations without future leakage."
    )

    ov = load_backtesting_overview(ctx)
    n_eval = ((ov.get("latest_run") or {}).get("summary") or {}).get("n_evaluated") or 0
    bt_chart = build_backtesting_replay_shell(
        {"n_evaluated": n_eval},
        {"scope": "backtest runs"},
    )
    render_chart_result(st, bt_chart, key="bt_replay_shell")

    st.subheader("Pre-Registered Backtest Plan")
    st.caption(
        "Fixed configuration from config/backtest_plan.yaml. Plan hash verifies no tuning after viewing results."
    )
    st.json({"plan_hash": ov["plan_hash"], **ov["plan"]})

    st.subheader("Commands")
    col1, col2 = st.columns(2)
    with col1:
        st.caption(
            "**Dry-Run Backtest:** Executes the as-of replay and outcome comparison in memory without writing to the database."
        )
        if st.button("Run Backtest (Dry-Run)", key="bt_dry_btn"):
            res = run_backtest(ctx.database, persist=False)
            st.json(res)
    with col2:
        st.caption(
            "**Persist Backtest Run:** Runs the pre-registered plan and stores results in backtest_runs and backtest_outcomes."
        )
        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )

        bt_actor = st.text_input(
            "Acting person's name (required)", value="", key="bt_actor"
        )
        bt_confirm = st.checkbox("Confirm: persist backtest run", key="bt_confirm")
        if st.button(
            "Run & Save Backtest", key="bt_save_btn", disabled=is_demo_db(ctx.db_path)
        ):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(bt_actor, "saving a backtest run")
                require_confirmation(bt_confirm, "saving a backtest run")
                res = run_backtest(ctx.database, persist=True)
                st.success(f"Saved backtest run {res['backtest_run_id'][:8]}")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    st.subheader("Persisted Backtest Runs")
    st.caption(
        "Summary of stored backtest runs: plan_hash locks the pre-registered cutoffs; hit_rate is the share of true shifts flagged on time; false_alarm_rate is flags without a later shift; excluded_backfilled prevents look-ahead leakage."
    )
    if ov["runs"]:
        st.dataframe(
            [
                {
                    "run_id": str(r["id"])[:8],
                    "plan_hash": str(r["plan_hash"])[:12],
                    "horizon_days": r["horizon_days"],
                    "excluded_backfilled": r["excluded_backfilled_count"],
                    "n_evaluated": (r.get("summary") or {}).get("n_evaluated"),
                    "hit_rate": (r.get("summary") or {}).get("hit_rate"),
                    "false_alarm_rate": (r.get("summary") or {}).get(
                        "false_alarm_rate"
                    ),
                    "created_at": r["created_at"],
                }
                for r in ov["runs"]
            ],
            width="stretch",
        )
    else:
        st.info("No backtest runs persisted yet.")

    if ov["latest_run"] and ov["latest_run"].get("outcomes"):
        st.subheader("Latest Run Outcomes")
        st.caption(
            "Per-date trend and signpost outcomes (hit, miss, false_alarm, correct_non_flag, or insufficient_future_data) with indicator adequacy."
        )
        st.dataframe(ov["latest_run"]["outcomes"], width="stretch")
