"""OASIOS Backtesting: As-Of Snapshot Replay, Leakage Guard, and Outcome Comparison."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

import numpy as np

from analysis.adequacy import evaluate_indicator_adequacy
from analysis.signpost_evaluator import evaluate_signpost
from analysis.trend_detection import (
    apply_multiple_comparison_safeguards,
    build_indicator_series,
    evaluate_series_trend,
)
from database.database import Database
from database.repositories.backtest_repository import (
    BacktestRepository,
    assert_no_future_leakage,
)
from database.repositories.indicator_repository import IndicatorRepository
from database.repositories.signpost_repository import SignpostRepository

UNCERTAINTY_LABEL = "conditional on the model structure, which is assumed"


def _wilson_interval(
    successes: int, total: int, z: float = 1.96
) -> tuple[float, float]:
    if total <= 0:
        return (0.0, 1.0)
    p_hat = successes / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p_hat + z2 / (2.0 * total)) / denom
    half = (z * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * total)) / total)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


DEFAULT_BACKTEST_PLAN_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "backtest_plan.yaml"
)


def _coerce_scalar(raw: str) -> Any:
    stripped = raw.strip()
    if (stripped.startswith('"') and stripped.endswith('"')) or (
        stripped.startswith("'") and stripped.endswith("'")
    ):
        return stripped[1:-1]
    val = stripped
    low = val.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    try:
        if "." in val:
            return float(val)
        return int(val)
    except ValueError:
        return val


def _parse_plan_yaml_stdlib(text: str) -> dict[str, Any]:
    """Minimal stdlib YAML parser for config/backtest_plan.yaml when PyYAML is absent."""
    stripped = text.strip()
    if stripped.startswith("{"):
        return dict(json.loads(stripped) or {})

    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    cur_list_key: Optional[tuple[int, str, dict[str, Any]]] = None

    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()

        while len(stack) > 1 and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]

        if line.startswith("- "):
            val = _coerce_scalar(line[2:])
            if cur_list_key is not None and indent > cur_list_key[0]:
                p_dict = cur_list_key[2]
                p_key = cur_list_key[1]
                if not isinstance(p_dict.get(p_key), list):
                    p_dict[p_key] = []
                p_dict[p_key].append(val)
            elif isinstance(parent, list):
                parent.append(val)
            continue

        if ":" in line and isinstance(parent, dict):
            k, v = line.split(":", 1)
            key = k.strip()
            val_raw = v.strip()
            if val_raw == "":
                # Could be a dict or a list; peek next non-empty line via cur_list_key
                new_dict: dict[str, Any] = {}
                parent[key] = new_dict
                stack.append((indent, new_dict))
                cur_list_key = (indent, key, parent)
            else:
                cur_list_key = None
                parent[key] = _coerce_scalar(val_raw)
    # Convert any dict that only received list items (handled in cur_list_key)
    return root


def load_backtest_plan(
    plan_path: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Load pre-registered backtest_plan.yaml (with stdlib fallback)."""
    path = Path(plan_path) if plan_path else DEFAULT_BACKTEST_PLAN_PATH
    if not path.exists():
        raise FileNotFoundError(f"Backtest plan not found: {path}")
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = dict(yaml.safe_load(text) or {})
    except ImportError:
        raw = _parse_plan_yaml_stdlib(text)

    if not raw.get("as_of_dates"):
        raise ValueError("backtest_plan.yaml must specify non-empty as_of_dates.")
    return raw


def compute_plan_hash(plan: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 hash of a pre-registered backtest plan."""
    canonical = json.dumps(
        plan, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AsOfIndicatorRepository:
    """
    Leakage-guarded IndicatorRepository adapter pinned to a single as_of_date.
    Reads only observations with fetched_at <= as_of_date and excludes backfilled=1
    unless include_backfilled=True.
    """

    def __init__(
        self,
        *,
        indicator_repo: IndicatorRepository,
        backtest_repo: BacktestRepository,
        as_of_date: str,
        include_backfilled: bool = False,
        snapshot_id: Optional[str] = None,
    ) -> None:
        self._indicator_repo = indicator_repo
        self._backtest_repo = backtest_repo
        self.as_of_date = str(as_of_date)[:10]
        self.include_backfilled = bool(include_backfilled)
        self.snapshot_id = snapshot_id
        self._excluded_by_indicator: dict[str, int] = {}
        self._adequacy_cache: dict[str, dict[str, Any]] = {}

    def get_indicator(self, indicator_id: str) -> Optional[dict[str, Any]]:
        return self._indicator_repo.get_indicator(indicator_id)

    def list_indicators(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        return self._indicator_repo.list_indicators(active_only=active_only)

    def get_observations(self, indicator_id: str) -> list[dict[str, Any]]:
        res = self._backtest_repo.load_as_of_observations(
            indicator_id,
            as_of_date=self.as_of_date,
            include_backfilled=self.include_backfilled,
            snapshot_id=self.snapshot_id,
        )
        rows = list(res["observations"])
        # Defense-in-depth leakage check
        assert_no_future_leakage(rows, self.as_of_date)
        self._excluded_by_indicator[indicator_id] = int(
            res.get("excluded_backfilled") or 0
        )
        return rows

    def set_as_of_adequacy(self, indicator_id: str, adequacy: dict[str, Any]) -> None:
        self._adequacy_cache[indicator_id] = adequacy

    def get_latest_adequacy(self, indicator_id: str) -> Optional[dict[str, Any]]:
        return self._adequacy_cache.get(indicator_id)


class _AsOfTrendRepository:
    """In-memory TrendRepository view holding only trends computed at as_of_date."""

    def __init__(self, trend_results: list[dict[str, Any]]) -> None:
        self._results = list(trend_results)

    def list_trend_results(
        self, *, scope: Optional[str] = None
    ) -> list[dict[str, Any]]:
        if scope is None:
            return list(self._results)
        return [r for r in self._results if r.get("scope") == scope]


def _check_threshold(value: float, operator: str, threshold: float) -> bool:
    if operator == ">=":
        return value >= threshold
    if operator == ">":
        return value > threshold
    if operator == "<=":
        return value <= threshold
    if operator == "<":
        return value < threshold
    return False


def _evaluate_trend_outcome(
    *,
    trend_row: dict[str, Any],
    as_of_values: np.ndarray,
    future_rows: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    if len(future_rows) < 2 or len(as_of_values) == 0:
        return (
            "insufficient_future_data",
            {"reason": "fewer than 2 future observations"},
        )

    flagged = trend_row.get("status_label") == "trend_detected" or bool(
        trend_row.get("survives_correction")
    )
    as_of_last = float(as_of_values[-1])
    future_vals = [float(r["value"]) for r in future_rows]
    future_last = future_vals[-1]
    future_delta = future_last - as_of_last
    mdc = float(trend_row.get("mdc_value") or 0.0)
    slope = float(trend_row.get("statistic") or 0.0)

    if flagged:
        same_dir = (slope > 0 and future_delta > 0) or (slope < 0 and future_delta < 0)
        outcome = "hit" if same_dir else "false_alarm"
    else:
        # Meaningful shift in future window counts as a miss if unflagged
        shift_threshold = mdc * 0.25 if mdc > 0 else 0.0
        meaningful_shift = (
            abs(future_delta) > shift_threshold and abs(future_delta) > 1e-9
        )
        outcome = "miss" if meaningful_shift else "correct_non_flag"

    return (
        outcome,
        {
            "as_of_last": as_of_last,
            "future_last": future_last,
            "future_delta": round(future_delta, 6),
        },
    )


def _evaluate_signpost_outcome(
    *,
    signpost: dict[str, Any],
    sp_eval: dict[str, Any],
    future_rows: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    if not future_rows:
        return ("insufficient_future_data", {"reason": "no future observations"})

    flagged = sp_eval.get("status") == "triggered"
    op = str(signpost["threshold_operator"])
    thr = float(signpost["threshold_value"])
    future_vals = [float(r["value"]) for r in future_rows]
    condition_met = any(_check_threshold(v, op, thr) for v in future_vals)

    if flagged and condition_met:
        outcome = "hit"
    elif flagged and not condition_met:
        outcome = "false_alarm"
    elif not flagged and condition_met:
        outcome = "miss"
    else:
        outcome = "correct_non_flag"

    return (
        outcome,
        {
            "threshold_operator": op,
            "threshold_value": thr,
            "future_min": min(future_vals),
            "future_max": max(future_vals),
            "condition_met_in_horizon": condition_met,
        },
    )


def run_backtest(
    db: Database,
    *,
    plan_path: Optional[Path | str] = None,
    plan_override: Optional[dict[str, Any]] = None,
    snapshot_id: Optional[str] = None,
    persist: bool = True,
) -> dict[str, Any]:
    """
    Replay stored snapshots/observations at each as_of_date in the pre-registered plan,
    rerun trend detection and signpost evaluation without future data, and compare
    flagged items against later observations over the stated horizon.
    """
    plan = (
        dict(plan_override)
        if plan_override is not None
        else load_backtest_plan(plan_path)
    )
    plan_hash = compute_plan_hash(plan)

    as_of_dates = [str(d)[:10] for d in (plan.get("as_of_dates") or [])]
    horizon_days = int(plan.get("horizon_days") or 90)
    include_backfilled = bool(plan.get("include_backfilled", False))
    methods_cfg = plan.get("methods") or {}
    trend_cfg = methods_cfg.get("trend") or {}
    sp_cfg = methods_cfg.get("signpost") or {}

    min_length = int(trend_cfg.get("min_length", 12))
    alpha = float(trend_cfg.get("alpha", 0.05))
    n_null = int(trend_cfg.get("n_null", 100))
    trend_seed = int(trend_cfg.get("seed", 42))
    sp_seed = int(sp_cfg.get("seed", 42))

    ind_repo = IndicatorRepository(db)
    bt_repo = BacktestRepository(db)
    sp_repo = SignpostRepository(db)

    indicators = ind_repo.list_indicators(active_only=False)
    active_signposts = [
        s
        for s in sp_repo.list_signposts(status="active")
        if not str(s.get("indicator_id") or "").startswith("signal_share:")
    ]

    all_outcomes: list[dict[str, Any]] = []
    total_excluded_backfilled = 0
    adequacy_by_indicator: dict[str, dict[str, Any]] = {}

    for as_of in as_of_dates:
        horizon_end = (
            date.fromisoformat(as_of) + timedelta(days=horizon_days)
        ).isoformat()
        as_of_repo = AsOfIndicatorRepository(
            indicator_repo=ind_repo,
            backtest_repo=bt_repo,
            as_of_date=as_of,
            include_backfilled=include_backfilled,
            snapshot_id=snapshot_id,
        )

        # 1. Trend detection as of `as_of`
        as_of_trends: list[dict[str, Any]] = []
        series_cache: dict[str, dict[str, Any]] = {}
        for ind in indicators:
            ind_id = str(ind["id"])
            series = build_indicator_series(as_of_repo, ind_id)
            series_cache[ind_id] = series
            if len(series["values"]) == 0:
                continue
            ad = evaluate_indicator_adequacy(as_of_repo, ind_id, persist=False)
            as_of_repo.set_as_of_adequacy(ind_id, ad)
            adequacy_by_indicator[f"{as_of}:{ind_id}"] = {
                "as_of_date": as_of,
                "indicator_id": ind_id,
                "adequacy_status": ad.get("adequacy_status"),
                "n_observations": len(series["values"]),
            }

            t_row = evaluate_series_trend(
                run_id=f"bt_{plan_hash[:12]}_{as_of}",
                scope="world_indicator",
                series_id=ind_id,
                t_years=series["t_years"],
                values=series["values"],
                adequacy_status=ad.get("adequacy_status"),
                mdc_value=ad.get("mdc_value"),
                min_length=min_length,
                alpha=alpha,
                n_null=n_null,
                seed=trend_seed,
                snapshot_id=snapshot_id,
            )
            t_row["id"] = f"trend_{as_of}_{ind_id}"
            as_of_trends.append(t_row)

        if as_of_trends:
            apply_multiple_comparison_safeguards(as_of_trends, alpha=alpha)

        as_of_trend_repo = _AsOfTrendRepository(as_of_trends)

        # 2. Signpost evaluation as of `as_of`
        sp_evals: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for sp in active_signposts:
            sp_ev = evaluate_signpost(
                sp,
                indicator_repository=as_of_repo,
                trend_repository=as_of_trend_repo,
                snapshot_id=snapshot_id,
                seed=sp_seed,
            )
            sp_evals.append((sp, sp_ev))

        total_excluded_backfilled += sum(as_of_repo._excluded_by_indicator.values())

        # 3. Outcome comparison against future observations in (as_of, horizon_end]
        for t_row in as_of_trends:
            ind_id = str(t_row["series_id"])
            future_rows = bt_repo.load_future_observations(
                ind_id, after_date=as_of, horizon_end_date=horizon_end
            )
            outcome_label, details = _evaluate_trend_outcome(
                trend_row=t_row,
                as_of_values=series_cache[ind_id]["values"],
                future_rows=future_rows,
            )
            flagged = t_row.get("status_label") == "trend_detected" or bool(
                t_row.get("survives_correction")
            )
            all_outcomes.append(
                {
                    "as_of_date": as_of,
                    "item_type": "trend",
                    "item_id": ind_id,
                    "indicator_id": ind_id,
                    "flagged": flagged,
                    "status_label": str(t_row.get("status_label") or ""),
                    "adequacy_status": t_row.get("adequacy_status"),
                    "outcome": outcome_label,
                    "later_observed_count": len(future_rows),
                    "details": details,
                }
            )

        for sp, sp_ev in sp_evals:
            ind_id = str(sp["indicator_id"])
            future_rows = bt_repo.load_future_observations(
                ind_id, after_date=as_of, horizon_end_date=horizon_end
            )
            outcome_label, details = _evaluate_signpost_outcome(
                signpost=sp,
                sp_eval=sp_ev,
                future_rows=future_rows,
            )
            flagged = sp_ev.get("status") == "triggered"
            all_outcomes.append(
                {
                    "as_of_date": as_of,
                    "item_type": "signpost",
                    "item_id": str(sp["id"]),
                    "indicator_id": ind_id,
                    "flagged": flagged,
                    "status_label": str(sp_ev.get("status") or ""),
                    "adequacy_status": sp_ev.get("adequacy_status"),
                    "outcome": outcome_label,
                    "later_observed_count": len(future_rows),
                    "details": details,
                }
            )

    hits = sum(1 for o in all_outcomes if o["outcome"] == "hit")
    misses = sum(1 for o in all_outcomes if o["outcome"] == "miss")
    false_alarms = sum(1 for o in all_outcomes if o["outcome"] == "false_alarm")
    correct_non_flags = sum(
        1 for o in all_outcomes if o["outcome"] == "correct_non_flag"
    )
    insufficient_future = sum(
        1 for o in all_outcomes if o["outcome"] == "insufficient_future_data"
    )
    n_evaluated = hits + misses + false_alarms + correct_non_flags

    hit_denom = hits + misses
    hit_rate = round(hits / hit_denom, 4) if hit_denom > 0 else None
    hit_ci = _wilson_interval(hits, hit_denom) if hit_denom > 0 else None

    fa_denom = false_alarms + correct_non_flags
    fa_rate = round(false_alarms / fa_denom, 4) if fa_denom > 0 else None
    fa_ci = _wilson_interval(false_alarms, fa_denom) if fa_denom > 0 else None

    summary = {
        "plan_hash": plan_hash,
        "as_of_dates": as_of_dates,
        "horizon_days": horizon_days,
        "include_backfilled": include_backfilled,
        "excluded_backfilled_count": total_excluded_backfilled,
        "n_total": len(all_outcomes),
        "n_evaluated": n_evaluated,
        "hits": hits,
        "misses": misses,
        "false_alarms": false_alarms,
        "correct_non_flags": correct_non_flags,
        "insufficient_future_data": insufficient_future,
        "hit_rate": hit_rate,
        "hit_rate_ci": [round(hit_ci[0], 4), round(hit_ci[1], 4)] if hit_ci else None,
        "false_alarm_rate": fa_rate,
        "false_alarm_rate_ci": (
            [round(fa_ci[0], 4), round(fa_ci[1], 4)] if fa_ci else None
        ),
        "uncertainty_label": UNCERTAINTY_LABEL,
        "adequacy_by_indicator": list(adequacy_by_indicator.values()),
    }

    if persist:
        saved = bt_repo.save_backtest_run(
            plan_hash=plan_hash,
            plan=plan,
            snapshot_id=snapshot_id,
            as_of_dates=as_of_dates,
            horizon_days=horizon_days,
            excluded_backfilled_count=total_excluded_backfilled,
            summary=summary,
            outcomes=all_outcomes,
        )
        return {
            "backtest_run_id": saved["id"],
            **summary,
            "outcomes": saved["outcomes"],
        }

    return {
        "backtest_run_id": None,
        **summary,
        "outcomes": all_outcomes,
    }
