"""Rule-based data-quality and tool-diagnostics findings engine (no LLM)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from analysis.canonical_counts import (
    deduplicate_replicate_scenarios,
    get_canonical_matrix_summary,
    get_canonical_registry_counts,
    get_canonical_scenario_counts,
    get_canonical_strata_counts,
)
from analysis.narrative_qualitative_audit import audit_narrative_against_parameters
from interface import ServiceContext
from interface.governance_view import load_collection_control_status
from signal_intelligence.connectors.credibility import count_corroboration_by_group
from tools.integrity_report import collect_integrity_summary

DEFAULT_THRESHOLDS_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "report_thresholds.yaml"
)

FINDINGS_FOOTER = (
    "These are checks on the data and the tool, not conclusions about the world."
)


def _parse_thresholds_fallback(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    thresholds: dict[str, Any] = {}
    in_th = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("thresholds:"):
            in_th = True
            continue
        if in_th and ":" in line:
            k, v = line.split(":", 1)
            vs = v.strip()
            try:
                thresholds[k.strip()] = float(vs) if "." in vs else int(vs)
            except ValueError:
                thresholds[k.strip()] = vs
    return {"thresholds": thresholds}


def load_report_thresholds(path: Optional[Path | str] = None) -> dict[str, Any]:
    target = Path(path) if path is not None else DEFAULT_THRESHOLDS_PATH
    defaults: dict[str, Any] = {
        "unclassified_share_warn": 0.15,
        "source_concentration_warn": 0.50,
        "min_corroborated_groups": 1,
        "signals_without_review_warn": 1,
        "registry_missing_terms_url_warn": 1,
        "indicators_insufficient_warn": 1,
        "claims_due_warn": 1,
        "min_scenarios_per_condition": 30,
        "rejection_rate_warn": 0.30,
        "narrative_audit_findings_warn": 1,
        "matrix_unrated_share_warn": 0.10,
        "stale_collection_days": 8,
        "open_alerts_warn": 1,
    }
    if not target.exists():
        return defaults
    text = target.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        raw = yaml.safe_load(text) or {}
    except ImportError:
        raw = _parse_thresholds_fallback(text)
    loaded = raw.get("thresholds") or {}
    return {**defaults, **loaded}


def _finding(
    *,
    fid: str,
    severity: str,
    statement: str,
    metric: str,
    value: Any,
    threshold: Any,
    figure: str,
) -> dict[str, Any]:
    return {
        "id": fid,
        "severity": severity,
        "statement": statement,
        "metric": metric,
        "value": value,
        "threshold": threshold,
        "figure": figure,
    }


def build_next_actions(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build deterministic rule-based next actions from findings (no LLM)."""
    actions: list[dict[str, Any]] = []
    f_by_id = {f["id"]: f for f in findings}

    if "registry_missing_terms_url" in f_by_id:
        n = f_by_id["registry_missing_terms_url"]["value"]
        actions.append(
            {
                "priority": "high",
                "action": f"Add terms URLs for {n} reviewed source(s) in Source Governance.",
                "finding_id": "registry_missing_terms_url",
            }
        )
    if (
        "no_collection_runs" in f_by_id
        or "no_scheduled_run_8d" in f_by_id
        or "collection_stale" in f_by_id
    ):
        actions.append(
            {
                "priority": "high",
                "action": "Start scheduled collection (`python main.py collect --all-reviewed`).",
                "finding_id": (
                    "no_collection_runs"
                    if "no_collection_runs" in f_by_id
                    else "collection_stale"
                ),
            }
        )
    if "zero_claims_registered" in f_by_id:
        actions.append(
            {
                "priority": "medium",
                "action": "Register claims with numeric thresholds and resolution dates.",
                "finding_id": "zero_claims_registered",
            }
        )
    if "claims_due_unresolved" in f_by_id:
        n = f_by_id["claims_due_unresolved"]["value"]
        actions.append(
            {
                "priority": "medium",
                "action": f"Resolve {n} due claim(s) with observed outcome and source URL.",
                "finding_id": "claims_due_unresolved",
            }
        )
    if "unclassified_share_high" in f_by_id:
        f_unc = f_by_id["unclassified_share_high"]
        u_n = f_unc.get("unclassified_count")
        tot_n = f_unc.get("total_signals")
        if u_n is not None and tot_n is not None:
            act_text = (
                f"Review {u_n} unclassified signal(s) (of {tot_n}) "
                "and expand taxonomy keywords where appropriate."
            )
        else:
            act_text = "Review unclassified signals and expand taxonomy keywords where appropriate."
        actions.append(
            {
                "priority": "medium",
                "action": act_text,
                "finding_id": "unclassified_share_high",
            }
        )
    elif "unclassified_signals_present" in f_by_id:
        u_n = f_by_id["unclassified_signals_present"]["value"]
        actions.append(
            {
                "priority": "low",
                "action": (
                    f"Review {u_n} unclassified signal(s) "
                    "and expand taxonomy keywords where appropriate."
                ),
                "finding_id": "unclassified_signals_present",
            }
        )
    if "matrix_unrated_share_high" in f_by_id:
        actions.append(
            {
                "priority": "medium",
                "action": "Rate unrated Multi-ASI pairs in config/consistency_matrix_v2.yaml.",
                "finding_id": "matrix_unrated_share_high",
            }
        )
    if "indicators_no_observations" in f_by_id:
        n = f_by_id["indicators_no_observations"]["value"]
        actions.append(
            {
                "priority": "medium",
                "action": f"Collect observations for {n} indicator(s) with zero observations.",
                "finding_id": "indicators_no_observations",
            }
        )
    if "stress_test_archetype_scheme_mismatch" in f_by_id:
        actions.append(
            {
                "priority": "medium",
                "action": "Regenerate wild-card stress-test runs to match current archetypes (`python main.py wildcards run`).",
                "finding_id": "stress_test_archetype_scheme_mismatch",
            }
        )
    if "dirty_git_tree" in f_by_id:
        actions.append(
            {
                "priority": "low",
                "action": "Commit uncommitted repository changes before publishing a final report.",
                "finding_id": "dirty_git_tree",
            }
        )
    if "stale_running_experiments" in f_by_id or "orphan_parameter_sets" in f_by_id:
        actions.append(
            {
                "priority": "low",
                "action": "Inspect Database Integrity Report for stale running experiments or orphan parameter sets.",
                "finding_id": (
                    "stale_running_experiments"
                    if "stale_running_experiments" in f_by_id
                    else "orphan_parameter_sets"
                ),
            }
        )
    return actions


def evaluate_report_findings(
    ctx: ServiceContext,
    *,
    reviewed_only: bool = True,
    thresholds_path: Optional[Path | str] = None,
    git_info: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Run deterministic rule-based checks across repositories; never uses an LLM."""
    th = load_report_thresholds(thresholds_path)
    findings: list[dict[str, Any]] = []

    # 1-4. Signals: unclassified share, source concentration, corroboration, missing review status
    signals = ctx.signals.get_all(reviewed_only=reviewed_only)
    n_signals = len(signals)
    unclassified_n = sum(
        1
        for s in signals
        if str(s.get("classification") or "unclassified") == "unclassified"
    )
    unclassified_share = (unclassified_n / n_signals) if n_signals else 0.0
    if n_signals > 0 and unclassified_share > float(th["unclassified_share_warn"]):
        unc_finding = _finding(
            fid="unclassified_share_high",
            severity="warning",
            statement=(
                f"Unclassified signal share is {unclassified_share:.1%} "
                f"({unclassified_n}/{n_signals}), exceeding threshold {float(th['unclassified_share_warn']):.1%}."
            ),
            metric="unclassified_share",
            value=round(unclassified_share, 4),
            threshold=float(th["unclassified_share_warn"]),
            figure="Signals: Classification Distribution",
        )
        unc_finding["unclassified_count"] = unclassified_n
        unc_finding["total_signals"] = n_signals
        findings.append(unc_finding)
    elif n_signals > 0 and unclassified_n > 0:
        findings.append(
            _finding(
                fid="unclassified_signals_present",
                severity="info",
                statement=(
                    f"{unclassified_n} of {n_signals} signal(s) are unclassified "
                    f"({unclassified_share:.1%})."
                ),
                metric="unclassified_count",
                value=unclassified_n,
                threshold=0,
                figure="Signals: Classification Distribution",
            )
        )

    src_counts: dict[str, int] = {}
    missing_review_n = 0
    for s in signals:
        src = str(s.get("source_name") or s.get("source") or "unknown")
        src_counts[src] = src_counts.get(src, 0) + 1
        if not str(s.get("review_status_at_collection") or "").strip():
            missing_review_n += 1

    top_share = (
        (max(src_counts.values()) / n_signals) if (n_signals and src_counts) else 0.0
    )
    if n_signals > 0 and top_share > float(th["source_concentration_warn"]):
        top_src = max(sorted(src_counts), key=lambda k: src_counts[k])
        findings.append(
            _finding(
                fid="source_concentration_high",
                severity="caution",
                statement=(
                    f"Top source '{top_src}' accounts for {top_share:.1%} of signals "
                    f"({src_counts[top_src]}/{n_signals}), above {float(th['source_concentration_warn']):.1%}."
                ),
                metric="source_concentration",
                value=round(top_share, 4),
                threshold=float(th["source_concentration_warn"]),
                figure="Signals: Source Distribution",
            )
        )

    corrob_groups = count_corroboration_by_group(signals) if signals else {}
    corrob_n = sum(1 for g in corrob_groups.values() if g.get("corroborated"))
    same_src_dup_n = sum(
        1 for g in corrob_groups.values() if g.get("is_same_source_duplicate")
    )
    if n_signals > 0 and corrob_n < int(th["min_corroborated_groups"]):
        findings.append(
            _finding(
                fid="corroboration_low",
                severity="info",
                statement=(
                    f"Corroborated story groups (>=2 independence groups and >=2 sources): {corrob_n} "
                    f"(minimum target {int(th['min_corroborated_groups'])})."
                ),
                metric="corroboration_count",
                value=corrob_n,
                threshold=int(th["min_corroborated_groups"]),
                figure="Signals: Corroboration Summary",
            )
        )
    if same_src_dup_n > 0:
        findings.append(
            _finding(
                fid="same_source_corroboration_duplicates",
                severity="info",
                statement=(
                    f"{same_src_dup_n} story group(s) are same-source duplicates (not counted as independent corroboration)."
                ),
                metric="corroboration_count",
                value=same_src_dup_n,
                threshold=0,
                figure="Signals: Corroboration Summary",
            )
        )

    db = getattr(ctx, "database", None)
    if db is not None and hasattr(db, "fetchall"):
        try:
            nav_scen_rows = db.fetchall("""
                SELECT DISTINCT sc.id AS scenario_id, sc.title AS scenario_title, s.id AS signal_id
                FROM signals s
                JOIN scenario_signals ss ON ss.signal_id = s.id
                JOIN scenarios sc ON sc.id = ss.scenario_id
                WHERE COALESCE(s.excluded, 0) = 1
                  AND s.excluded_reason = 'nav_chrome'
                ORDER BY sc.id
                """)
            nav_pset_rows = db.fetchall("""
                SELECT DISTINCT pss.parameter_set_id, s.id AS signal_id
                FROM signals s
                JOIN parameter_set_signals pss ON pss.signal_id = s.id
                WHERE COALESCE(s.excluded, 0) = 1
                  AND s.excluded_reason = 'nav_chrome'
                ORDER BY pss.parameter_set_id
                """)
            if nav_scen_rows or nav_pset_rows:
                scen_labels = sorted(
                    {
                        f"{r['scenario_id']} ({r['scenario_title'] or 'untitled'})"
                        for r in nav_scen_rows
                    }
                )
                pset_labels = sorted(
                    {str(r["parameter_set_id"]) for r in nav_pset_rows}
                )
                nav_sig_ids = sorted(
                    {str(r["signal_id"]) for r in nav_scen_rows}
                    | {str(r["signal_id"]) for r in nav_pset_rows}
                )
                findings.append(
                    _finding(
                        fid="nav_chrome_provenance_links",
                        severity="info",
                        statement=(
                            f"{len(nav_sig_ids)} nav_chrome-excluded signal(s) were previously linked to "
                            f"{len(scen_labels)} scenario(s) [{', '.join(scen_labels[:5])}] and "
                            f"{len(pset_labels)} parameter set(s) [{', '.join(pset_labels[:5])}]. "
                            "Existing scenarios were left unmodified for provenance auditability."
                        ),
                        metric="nav_chrome_provenance_count",
                        value=len(scen_labels) + len(pset_labels),
                        threshold=0,
                        figure="Appendix: Provenance & Audit",
                    )
                )
        except Exception:
            pass

    if missing_review_n >= int(th["signals_without_review_warn"]):
        findings.append(
            _finding(
                fid="signals_missing_review_status",
                severity="caution",
                statement=(
                    f"{missing_review_n} signal(s) lack a recorded review_status_at_collection."
                ),
                metric="signals_without_review_status",
                value=missing_review_n,
                threshold=int(th["signals_without_review_warn"]),
                figure="Signals: Governance Provenance",
            )
        )

    # 5. Canonical Registry counts & missing terms URL
    reg_counts = get_canonical_registry_counts(ctx)
    missing_terms_n = reg_counts["missing_terms_url"]
    if missing_terms_n >= int(th["registry_missing_terms_url_warn"]):
        findings.append(
            _finding(
                fid="registry_missing_terms_url",
                severity="warning",
                statement=(
                    f"{missing_terms_n} reviewed source(s) are missing a valid http/https terms_url."
                ),
                metric="governance_readiness",
                value=missing_terms_n,
                threshold=int(th["registry_missing_terms_url_warn"]),
                figure="Dashboard: Governance Readiness",
            )
        )

    # 6. Indicators by adequacy status + zero observations
    ind_summary = (
        ctx.indicators.get_indicator_summary()
        if hasattr(ctx, "indicators") and ctx.indicators is not None
        else []
    )
    ind_insufficient = sum(
        1
        for i in ind_summary
        if ((i.get("adequacy") or {}).get("adequacy_status") or "insufficient")
        == "insufficient"
    )
    ind_no_obs = sum(
        1 for i in ind_summary if int(i.get("observation_count") or 0) == 0
    )
    if ind_summary and ind_insufficient >= int(th["indicators_insufficient_warn"]):
        findings.append(
            _finding(
                fid="indicators_insufficient_adequacy",
                severity="caution",
                statement=(
                    f"{ind_insufficient}/{len(ind_summary)} world indicator(s) are in 'insufficient' adequacy status."
                ),
                metric="indicator_adequacy",
                value=ind_insufficient,
                threshold=int(th["indicators_insufficient_warn"]),
                figure="World Indicators: Adequacy & Series",
            )
        )
    if ind_summary and ind_no_obs > 0:
        findings.append(
            _finding(
                fid="indicators_no_observations",
                severity="caution",
                statement=f"{ind_no_obs}/{len(ind_summary)} indicator(s) have zero recorded observations.",
                metric="indicator_adequacy",
                value=ind_no_obs,
                threshold=0,
                figure="World Indicators: Adequacy & Series",
            )
        )

    # 7. Claims registered, due, and resolved
    claim_counts = (
        ctx.claims.get_claim_counts()
        if hasattr(ctx, "claims") and ctx.claims is not None
        else {"total": 0, "open": 0, "due": 0, "resolved": 0}
    )
    if int(claim_counts.get("total") or 0) == 0:
        findings.append(
            _finding(
                fid="zero_claims_registered",
                severity="info",
                statement="Zero claims are currently registered for calibration tracking.",
                metric="claims_calibration_brier",
                value=0,
                threshold=1,
                figure="Claims: Calibration & Status",
            )
        )
    if int(claim_counts.get("due") or 0) >= int(th["claims_due_warn"]):
        findings.append(
            _finding(
                fid="claims_due_unresolved",
                severity="caution",
                statement=(
                    f"{claim_counts['due']} claim(s) are past resolution_date and awaiting outcome resolution "
                    f"(total={claim_counts['total']}, resolved={claim_counts['resolved']})."
                ),
                metric="claims_calibration_brier",
                value=int(claim_counts["due"]),
                threshold=int(th["claims_due_warn"]),
                figure="Claims: Calibration & Status",
            )
        )

    # 8-10. Canonical scenario counts, Multi-ASI strata, replicates, rejection rate, narrative audit
    scen_counts = get_canonical_scenario_counts(ctx)
    scenarios = ctx.scenarios.get_all()
    psets = ctx.parameters.get_all()
    pset_by_id = {str(p["id"]): p for p in psets if isinstance(p, dict) and p.get("id")}
    rep_info = deduplicate_replicate_scenarios(
        scenarios, psets, include_replicates=False
    )
    if rep_info["replicate_count"] > 0:
        findings.append(
            _finding(
                fid="replicate_scenarios_present",
                severity="info",
                statement=(
                    f"{rep_info['replicate_count']} replicate scenario(s) share identical parameter sets across repeated seeds "
                    f"(effective n={rep_info['effective_n']} of {rep_info['raw_n']})."
                ),
                metric="scenarios_well_formed_count",
                value=rep_info["replicate_count"],
                threshold=0,
                figure="Scenarios: Replicate Audit",
            )
        )

    strata_sum = get_canonical_strata_counts(ctx)
    non_ex_below = [
        r["stratum_id"]
        for r in strata_sum["rows"]
        if r["example"] == "no"
        and int(r["observed_count"]) < int(th["min_scenarios_per_condition"])
    ]
    if scenarios and non_ex_below:
        findings.append(
            _finding(
                fid="strata_below_min_per_condition",
                severity="info",
                statement=(
                    f"{len(non_ex_below)} Multi-ASI non-example stratum/strata have fewer than "
                    f"{int(th['min_scenarios_per_condition'])} well-formed scenarios."
                ),
                metric="scenarios_well_formed_count",
                value=len(non_ex_below),
                threshold=int(th["min_scenarios_per_condition"]),
                figure="Multi-ASI Exploration: Strata Coverage",
            )
        )

    rej_n = scen_counts["rejected"]
    rej_rate = (rej_n / scen_counts["total"]) if scen_counts["total"] else 0.0
    if scen_counts["total"] > 0 and rej_rate > float(th["rejection_rate_warn"]):
        findings.append(
            _finding(
                fid="rejection_rate_high",
                severity="warning",
                statement=(
                    f"Overall scenario rejection rate is {rej_rate:.1%} ({rej_n}/{scen_counts['total']}), "
                    f"exceeding {float(th['rejection_rate_warn']):.1%}."
                ),
                metric="multi_asi_rejection_rate",
                value=round(rej_rate, 4),
                threshold=float(th["rejection_rate_warn"]),
                figure="Multi-ASI: Scenario Rejection Rate",
            )
        )

    qual = (
        audit_narrative_against_parameters(scenarios, pset_by_id)
        if scenarios
        else {"findings_count": 0}
    )
    if int(qual.get("findings_count") or 0) >= int(th["narrative_audit_findings_warn"]):
        findings.append(
            _finding(
                fid="narrative_audit_findings_present",
                severity="caution",
                statement=(
                    f"Narrative diagnostic audit flagged {qual['findings_count']} finding(s) across {len(scenarios)} scenario(s)."
                ),
                metric="multi_asi_audit_findings",
                value=int(qual["findings_count"]),
                threshold=int(th["narrative_audit_findings_warn"]),
                figure="Multi-ASI: Narrative Audit Findings",
            )
        )

    # 11. Matrix unrated share (canonical unique pairs)
    mat_sum = get_canonical_matrix_summary()
    mc = mat_sum["counts"]
    mat_total = sum(mc.values())
    unrated_share = (mc["unrated"] / mat_total) if mat_total else 0.0
    if mat_total > 0 and unrated_share > float(th["matrix_unrated_share_warn"]):
        findings.append(
            _finding(
                fid="matrix_unrated_share_high",
                severity="caution",
                statement=(
                    f"Consistency Matrix v2 has {unrated_share:.1%} unrated unique pairs "
                    f"({mc['unrated']}/{mat_total}), above {float(th['matrix_unrated_share_warn']):.1%}."
                ),
                metric="consistency_matrix_ratings",
                value=round(unrated_share, 4),
                threshold=float(th["matrix_unrated_share_warn"]),
                figure="Consistency Matrix: Pairwise Ratings",
            )
        )

    # 12-13. Collection runs (empty, >8d gap, stale), open alerts
    ctrl = load_collection_control_status(ctx)
    weekly_cov = (
        ctx.collection.get_weekly_coverage(weeks=8)
        if hasattr(ctx, "collection") and ctx.collection is not None
        else []
    )
    overall_days = ctrl.get("overall_days_since_last_run")
    stale_days = int(th["stale_collection_days"])
    if overall_days is None and not weekly_cov:
        findings.append(
            _finding(
                fid="no_collection_runs",
                severity="caution",
                statement="No collection runs recorded.",
                metric="collection_coverage",
                value=0,
                threshold=1,
                figure="Dashboard: Weekly Collection Coverage",
            )
        )
        findings.append(
            _finding(
                fid="no_scheduled_run_8d",
                severity="caution",
                statement=f"No scheduled collection run recorded in the last {stale_days} days.",
                metric="collection_coverage",
                value=None,
                threshold=stale_days,
                figure="Dashboard: Weekly Collection Coverage",
            )
        )
    elif overall_days is not None and int(overall_days) > stale_days:
        findings.append(
            _finding(
                fid="collection_stale",
                severity="warning",
                statement=(
                    f"Collection is stale: {overall_days} days since last run (threshold {stale_days} days)."
                ),
                metric="collection_coverage",
                value=int(overall_days),
                threshold=stale_days,
                figure="Dashboard: Weekly Collection Coverage",
            )
        )

    open_alerts = (
        ctx.collection.get_alerts(status="open")
        if hasattr(ctx, "collection") and ctx.collection is not None
        else []
    )
    if len(open_alerts) >= int(th["open_alerts_warn"]):
        findings.append(
            _finding(
                fid="open_collection_alerts",
                severity="warning",
                statement=f"{len(open_alerts)} open collection alert(s) require attention.",
                metric="collection_coverage",
                value=len(open_alerts),
                threshold=int(th["open_alerts_warn"]),
                figure="Dashboard: Open Collection Alerts",
            )
        )

    # 14. Integrity: orphan parameter sets, stale running experiments, genetic without generations, dirty tree
    integrity = collect_integrity_summary(ctx.database)
    if int(integrity.get("parameter_sets_without_scenarios_count") or 0) > 0:
        findings.append(
            _finding(
                fid="orphan_parameter_sets",
                severity="info",
                statement=f"{integrity['parameter_sets_without_scenarios_count']} parameter set(s) have no generated scenarios.",
                metric="experiments_count",
                value=int(integrity["parameter_sets_without_scenarios_count"]),
                threshold=0,
                figure="Dashboard: Integrity Audit",
            )
        )
    if int(integrity.get("stale_running_count") or 0) > 0:
        findings.append(
            _finding(
                fid="stale_running_experiments",
                severity="warning",
                statement=f"{integrity['stale_running_count']} experiment(s) remain in stale 'running' status.",
                metric="experiments_count",
                value=int(integrity["stale_running_count"]),
                threshold=0,
                figure="Dashboard: Integrity Audit",
            )
        )

    gen_no_rows = 0
    for exp in ctx.experiments.get_all():
        if str(exp.get("generation_method") or "").lower() == "genetic":
            if not ctx.evolution.get_generations_by_experiment(str(exp["id"])):
                gen_no_rows += 1
    if gen_no_rows > 0:
        findings.append(
            _finding(
                fid="genetic_experiments_without_generations",
                severity="info",
                statement=f"{gen_no_rows} genetic experiment(s) have no persisted evolution generation rows.",
                metric="evolution_fitness",
                value=gen_no_rows,
                threshold=0,
                figure="Evolution: Generation Trajectory",
            )
        )

    if hasattr(ctx, "wildcards") and ctx.wildcards is not None:
        from analysis.archetype_analysis import analyze_archetypes
        from analysis.wildcard_stress import compute_robustness_profile

        wc_runs = ctx.wildcards.list_wildcard_runs(limit=500)
        if wc_runs:
            latest_wc_run_id = wc_runs[0]["run_id"]
            latest_wc_runs = [r for r in wc_runs if r["run_id"] == latest_wc_run_id]
            wc_prof = compute_robustness_profile(latest_wc_runs)
            stress_k = len(wc_prof)
            arch_res = analyze_archetypes(
                ctx.scenarios.get_all(), ctx.parameters.get_all()
            )
            analysis_k = int(arch_res.get("k") or 0)
            if stress_k > 0 and analysis_k > 0 and stress_k != analysis_k:
                findings.append(
                    _finding(
                        fid="stress_test_archetype_scheme_mismatch",
                        severity="warning",
                        statement=(
                            f"Latest stress-test run ({latest_wc_run_id[:8]}) uses k={stress_k} "
                            f"archetypes, while Section 6 archetype analysis currently uses k={analysis_k}."
                        ),
                        metric="stress_test_archetype_count",
                        value=stress_k,
                        threshold=analysis_k,
                        figure="Section Stress Test: Archetype by Perturbation Coherence",
                    )
                )

    if git_info and git_info.get("dirty"):
        findings.append(
            _finding(
                fid="dirty_git_tree",
                severity="caution",
                statement="Report generated from a dirty git working tree (--allow-dirty).",
                metric="experiments_count",
                value=1,
                threshold=0,
                figure="Cover: Provenance Header",
            )
        )

    metrics_snapshot = {
        "experiments_count": ctx.experiments.count(),
        "scenarios_total": scen_counts["total"],
        "scenarios_well_formed_count": scen_counts["well_formed"],
        "scenarios_rejected_count": scen_counts["rejected"],
        "scenarios_effective_n": rep_info["effective_n"],
        "signals_count": n_signals,
        "unclassified_count": unclassified_n,
        "unclassified_share": round(unclassified_share, 4),
        "corroboration_count": corrob_n,
        "same_source_duplicates_count": same_src_dup_n,
        "registry_total": reg_counts["total"],
        "claims_total": int(claim_counts.get("total") or 0),
        "claims_resolved": int(claim_counts.get("resolved") or 0),
        "open_alerts_count": len(open_alerts),
    }

    next_actions = build_next_actions(findings)

    return {
        "findings": findings,
        "next_actions": next_actions,
        "metrics_snapshot": metrics_snapshot,
        "footer": FINDINGS_FOOTER,
    }


def compare_report_runs(
    current_summary: dict[str, Any],
    current_findings: list[dict[str, Any]],
    previous_run: Optional[dict[str, Any]],
) -> dict[str, Any]:
    """Compare current report summary and findings against the previous report_runs record."""
    if not previous_run:
        return {
            "has_previous": False,
            "message": "No previous report found for this scope; baseline established.",
            "metric_deltas": [],
            "new_findings": [f["id"] for f in current_findings],
            "resolved_findings": [],
            "persisting_findings": [],
        }

    try:
        prev_sum = json.loads(previous_run.get("summary_json") or "{}")
    except Exception:
        prev_sum = {}
    try:
        prev_find_raw = json.loads(previous_run.get("findings_json") or "[]")
    except Exception:
        prev_find_raw = []

    prev_ids = {
        str(f.get("id") if isinstance(f, dict) else f) for f in prev_find_raw if f
    }
    cur_ids = {str(f["id"]) for f in current_findings}

    deltas = []
    for k in sorted(set(current_summary.keys()) | set(prev_sum.keys())):
        cur_v = current_summary.get(k)
        prev_v = prev_sum.get(k)
        if isinstance(cur_v, (int, float)) and isinstance(prev_v, (int, float)):
            deltas.append(
                {
                    "metric": k,
                    "previous": prev_v,
                    "current": cur_v,
                    "delta": (
                        round(cur_v - prev_v, 4)
                        if isinstance(cur_v, float) or isinstance(prev_v, float)
                        else cur_v - prev_v
                    ),
                }
            )

    return {
        "has_previous": True,
        "previous_created_at": previous_run.get("created_at"),
        "previous_report_id": previous_run.get("id"),
        "message": f"Compared against previous report ({str(previous_run.get('created_at') or '')[:19]}).",
        "metric_deltas": deltas,
        "new_findings": sorted(cur_ids - prev_ids),
        "resolved_findings": sorted(prev_ids - cur_ids),
        "persisting_findings": sorted(cur_ids & prev_ids),
    }
