---
document: audit_report
version: 1.0
last_reviewed: 2026-12-09
applies_to: OASIOS 0.2.x
---

# OASIOS Project Audit Report (Phase 1 — Read-Only)

**Audit date:** 2026-12-09  
**Baseline commit:** `baseline` (git initialized on extracted archive `OASIOS-2026-12-09.zip`)  
**Database inspected (read-only copy):** `data/oasios.db` (54 tables, 25 migrations)  
**Test runner note:** `pytest`, `ruff`, and `black` are not installed in this sandbox environment; all checks below were performed via read-only Python inspection scripts, `python3 main.py --help`, `python3 tools/check_docs.py`, and a test PDF build on a copy of `data/oasios.db`.

---

## 1. Inventory

### 1.1 Sidebar Pages (23 pages in `interface/dashboard.py`)

| Page | Module | What it does | Page Guide (`ui_guides.py`) | Help & Docs | `USER_GUIDE.md` | Tests | DB Rows (`data/oasios.db`) |
|---|---|---|---|---|---|---|---|
| **Dashboard** | `interface/dashboard.py` (`render_overview`) | Overview counts, integrity audit, recent experiments, coverage heatmap | Yes (`overview`) | Yes (`user_guide`) | Yes (§2, §12) | 10 files (`test_interface.py`, etc.) | `experiments`: 71, `scenarios`: 90 (83 active), `signals`: 238 |
| **Setup Checklist** | `interface/setup_view.py` | Step-by-step first-time setup status & source review readiness | Yes (`setup`) | No | No (only §3 checklist) | `test_session23_setup_governance.py` | Uses `source_registry` (32), `signals` (238), `indicators` (12) |
| **Experiments** | `interface/experiment_view.py` | Create and run speculative, evidence-based, or genetic experiments | Yes (`experiments`) | Yes (`experiments`) | Yes (§2, §8) | `test_interface.py`, `test_session25_multi_asi_ui.py`, `test_ui_guides.py` | `experiments`: 71, `parameter_sets`: 209 |
| **Scenarios** | `interface/scenario_view.py` | Browse, filter, and inspect generated scenarios & narratives | Yes (`scenarios`) | Yes (`user_guide`) | Yes (§2) | 5 files (`test_interface.py`, `test_scenario_repository.py`, etc.) | `scenarios`: 90 (83 non-excluded) |
| **Signals** | `interface/signal_view.py` | Scrape/ingest weak signals, inspect taxonomy, coverage, corroboration, alerts | Yes (`signals`) | Yes (`user_guide`) | Yes (§2, §4) | 4 files (`test_interface.py`, `test_scheduled_collection.py`, etc.) | `signals`: 238, `scrape_runs`: 58, `collection_runs`: 0 |
| **Evolution** | `interface/evolution_view.py` | Run and inspect genetic experiments, fitness trajectories, lineage | Yes (`evolution`) | Yes (`user_guide`) | Yes (§2, §8) | `test_interface.py`, `test_session26_visualizations.py`, `test_ui_guides.py` | `evolutionary_generations`: 16, `evolutionary_individuals`: 105 |
| **Analysis** | `interface/analysis_view.py` | Comparative analysis, archetypes, possibility-space coverage, evidence sensitivity | Yes (`analysis`) | Yes (`user_guide`) | Yes (§2, §11) | `test_interface.py`, `test_ui_guides.py` | `analysis_runs`: 0 (computes from `scenarios`/`parameter_sets`) |
| **Claims** | `interface/claims_view.py` | Register, resolve, and score short-horizon forecast claims & external forecasts | Yes (`claims`) | Yes (`user_guide`) | Yes (§2, §9) | 5 files (`test_forecast_claims.py`, `test_calibration_scoring.py`, etc.) | `forecast_claims`: 0, `claim_resolutions`: 0, `external_forecasts`: 0 |
| **World Indicators** | `interface/indicators_view.py` | Collect structured world indicators, inspect freshness, evaluate adequacy & MDC | Yes (`indicators`) | Yes (`user_guide`) | Yes (§2, §7) | 4 files (`test_indicators.py`, `test_indicator_adequacy.py`, etc.) | `indicators`: 12, `indicator_observations`: 0, `indicator_adequacy`: 20 |
| **Hypotheses** | `interface/hypotheses_view.py` | Manage causal hypotheses, influence-delta links, and association tests | Yes (`hypotheses`) | No (`HYPOTHESES.md` stub) | Yes (§2, §11) | `test_causal_hypotheses.py`, `test_ui_guides.py` | `causal_hypotheses`: 1, `hypothesis_links`: 0, `hypothesis_tests`: 0 |
| **Consistency Matrix** | `interface/consistency_view.py` | View and rate pairwise parameter compatibility (`consistency_matrix_v2.yaml`) | Yes (`consistency`) | Yes (`user_guide`) | Yes (§2, §11) | `test_consistency_and_diversity.py`, `test_session26_visualizations.py`, `test_ui_guides.py` | File-backed (`config/consistency_matrix_v2.yaml`: 607 unique pairs) |
| **Trends** | `interface/trends_view.py` | Run trend detection on indicators, coverage-adjusted signals, and tool diagnostics | Yes (`trends`) | No (`TRENDS_METHOD.md` stub) | Yes (§2, §11) | `test_trend_detection.py`, `test_session26_visualizations.py`, `test_ui_guides.py` | `trend_results`: 73 |
| **Time-Series Workbench** | `interface/workbench_view.py` | Define immutable time series, audit coverage, register/execute analysis plans | **No** (`workbench` missing) | No (`TIMESERIES_GUIDE.md` stub) | **No** | `test_session28_timeseries_workbench.py` | `series_definitions`: 1, `series_observations`: 0, `workbench_plans`: 0, `workbench_runs`: 1 |
| **Signposts** | `interface/signposts_view.py` | Define archetype signposts and evaluate per-archetype indicator alignment | Yes (`signposts`) | Yes (`user_guide`) | Yes (§2, §11) | `test_signposts_and_alignment.py`, `test_session26_visualizations.py`, `test_ui_guides.py` | `signposts`: 0, `signpost_status`: 0 |
| **Review & Releases** | `interface/triggers_view.py` | Review triggers, corpus snapshots, scheduled refresh, release comparison & PROV export | Yes (`triggers`) | Yes (`user_guide`) | Yes (§2, §10) | `test_triggers_and_releases.py`, `test_session23_setup_governance.py`, `test_ui_guides.py` | `review_triggers`: 0, `corpus_snapshots`: 0, `scenario_releases`: 0 |
| **Stress Test** | `interface/wildcards_view.py` | Apply wild-card perturbations and inspect archetype robustness profiles | Yes (`wildcards`) | Yes (`user_guide`) | Yes (§2, §11) | `test_wildcard_stress.py`, `test_session26_visualizations.py`, `test_ui_guides.py` | `wildcard_runs`: 207 |
| **Source Governance** | `interface/governance_view.py` | Inspect source registry, record human terms reviews, manage access classes | Yes (`governance`) | Yes (`user_guide`) | Yes (§2, §5) | 4 files (`test_interface.py`, `test_session23_setup_governance.py`, etc.) | `source_registry`: 32 |
| **Elicitation** | `interface/elicitation_view.py` | Manage anonymous expert elicitation panels, Delphi rounds, and responses | Yes (`elicitation`) | No | Yes (§2, §11) | `test_elicitation_delphi.py`, `test_session26_visualizations.py`, `test_ui_guides.py` | `panels`: 1, `panel_members`: 0, `elicitation_questions`: 0, `responses`: 0 |
| **Knowledge Graph** | `interface/knowledge_graph_view.py` | Extract, browse, and approve/reject entity mentions and co-mentions | Yes (`knowledge_graph`) | Yes (`user_guide`) | Yes (§2, §11) | `test_knowledge_graph.py`, `test_dashboard_new_views.py`, `test_ui_guides.py` | `entities`: 35, `entity_mentions`: 115, `entity_relations`: 0 |
| **Backtesting** | `interface/backtesting_view.py` | Replay stored snapshots as of past dates without look-ahead leakage | Yes (`backtesting`) | Yes (`user_guide`) | Yes (§2, §11) | `test_backtesting.py`, `test_dashboard_new_views.py`, `test_ui_guides.py` | `backtest_runs`: 0, `backtest_outcomes`: 0 |
| **Simulation** | `interface/simulation_view.py` | Run deterministic system-dynamics and agent-race models under assumptions | Yes (`simulation`) | No | Yes (§2, §11) | `test_simulation.py`, `test_dashboard_new_views.py`, `test_ui_guides.py` | `simulation_runs`: 8 |
| **Multi-ASI** | `interface/multi_asi_view.py` | Multi-ASI audit, strata quotas, matrix v2 unrated pairs, parent composition | Yes (`multi_asi`) | Yes (`multi_asi`) | **No** | 4 files (`test_session25_multi_asi_ui.py`, `test_session26_visualizations.py`, etc.) | `scenarios` (`schema_version=2.0`): 3, `composed_scenarios`: 0 |
| **Help & Docs** | `interface/help_view.py` | Offline markdown doc viewer (6 docs), search, page guides, About metadata | Yes (`help`) | Self | **No** | `test_session24_help_docs.py` | N/A (filesystem) |

### 1.2 CLI Commands (`main.py --help`, 28 top-level subcommands)

All 28 top-level commands in `main.py` exist in `--help` and are listed in `docs/USER_GUIDE.md` §15:
- `dashboard`, `health`, `scrape`, `analyze`, `stats`, `report`, `run`, `collect`, `coverage`, `alerts`, `claims`, `snapshot`, `indicators`, `hypotheses`, `trends`, `signposts`, `triggers`, `refresh`, `release-compare`, `wildcards`, `kg`, `backtest`, `elicit`, `external-forecasts`, `simulate`, `api`, `export`, `compose`.
- **Gap:** There is **no** CLI subcommand for `workbench` (Time-Series Workbench) or `governance` (Source Governance) or `matrix` (Consistency Matrix). `tests/test_main_entrypoint.py` and `tests/test_cli_orchestrator.py` cover core CLI entrypoints.

### 1.3 Repositories (22 modules in `database/repositories/`)

All 22 repositories have at least 1 test file:
- `backtest_repository.py`, `claim_repository.py`, `collection_repository.py`, `elicitation_repository.py`, `evolution_repository.py`, `experiment_repository.py`, `external_forecast_repository.py`, `hypothesis_repository.py`, `indicator_repository.py`, `knowledge_graph_repository.py`, `parameter_repository.py`, `provenance_export_repository.py`, `review_repository.py`, `scenario_repository.py`, `signal_repository.py`, `signpost_repository.py`, `simulation_repository.py`, `snapshot_repository.py`, `trend_repository.py`, `trigger_repository.py`, `wildcard_repository.py`, `workbench_repository.py`.

### 1.4 Migrations (25 SQL files in `database/migrations/`) & Database Tables (54 tables in `data/oasios.db`)

All 25 migrations (`001_initial_schema.sql` through `025_timeseries_workbench.sql`) are recorded in `schema_migrations` (`25` rows).
- **Populated tables (24 tables with >0 rows):** `causal_hypotheses` (1), `entities` (35), `entity_mentions` (115), `evolutionary_generations` (16), `evolutionary_individuals` (105), `experiments` (71), `indicator_adequacy` (20), `indicators` (12), `panels` (1), `parameter_set_signals` (269), `parameter_sets` (209), `report_runs` (20), `run_checkpoints` (34), `scenario_signals` (226), `scenarios` (90), `schema_migrations` (25), `scrape_runs` (58), `series_definitions` (1), `signals` (238), `simulation_runs` (8), `source_registry` (32), `trend_results` (73), `validation_results` (369), `wildcard_runs` (207).
- **Empty tables (30 tables with 0 rows):** `analysis_runs`, `backtest_outcomes`, `backtest_runs`, `claim_resolutions`, `collection_alerts`, `collection_runs`, `composed_scenarios`, `composition_attempts`, `corpus_snapshots`, `elicitation_questions`, `elicitation_rounds`, `entity_relations`, `external_forecast_matches`, `external_forecasts`, `forecast_baseline_runs`, `forecast_claims`, `hypothesis_links`, `hypothesis_tests`, `indicator_observations`, `panel_members`, `responses`, `review_decisions`, `review_triggers`, `scenario_releases`, `series_observations`, `signpost_status`, `signposts`, `source_events`, `workbench_plans`, `workbench_runs` (note: `workbench_runs` has `1` row, `workbench_plans` has `0`).

---

## 2. Interface Audit

### 2.1 Page Guides (`interface/ui_guides.py`)
- **Missing page guide:** `interface/workbench_view.py` calls `render_page_guide("workbench")`, but `"workbench"` is **missing** from `PAGE_GUIDES` in `interface/ui_guides.py` (22 entries vs. 23 sidebar pages).
- **Missing `controls` key:** None of the 22 entries in `PAGE_GUIDES` have an explicit `"controls"` key; they currently use `"elements"`, `"filters"`, `"active_guidelines"`, `"how_to_read"`, `"limits"`, `"related_terms"`, and `"workflow"`.
- **Guide key consistency:** `setup`, `multi_asi`, and `workbench` need complete `"Purpose"`, `"How to Read"`, `"Limits"`, `"Workflow"`, `"Related Terms"`, and `"Controls"` keys.

### 2.2 Banners & Safeguards (`interface/banners.py`, `interface/safeguards.py`)
- `render_security_banner(ctx)` (local-only notice + `oasios_demo.db` read-only check) is called on `dashboard.py`, `setup_view.py`, `governance_view.py`, `help_view.py`, `indicators_view.py`, `claims_view.py`, `triggers_view.py`, `multi_asi_view.py`, and `workbench_view.py`, but is **not** called directly in `analysis_view.py`, `backtesting_view.py`, `consistency_view.py`, `elicitation_view.py`, `evolution_view.py`, `experiment_view.py`, `hypotheses_view.py`, `knowledge_graph_view.py`, `scenario_view.py`, `signal_view.py`, `signposts_view.py`, `simulation_view.py`, `trends_view.py`, `wildcards_view.py` (though `dashboard.py` only calls it inside `render_overview`, not globally in `main()`!).
- **Write controls without `safeguards` (confirmation + acting person's name):**
  - `backtesting_view.py` (persists backtest runs without confirmation or actor name)
  - `consistency_view.py` (`Save Matrix Rating` has actor name but no confirmation checkbox or `safeguards.assert_writable_db`)
  - `hypotheses_view.py` (add/activate/retire/link/test without confirmation or `safeguards`)
  - `signposts_view.py` (`Evaluate Active Signposts` writes `signpost_status` without confirmation/actor/safeguards)
  - `simulation_view.py` (`Run & Save Simulation` has no confirmation or `safeguards`)
  - `trends_view.py` (`Run Trend Detection` writes `trend_results` without confirmation/actor/safeguards)
  - `wildcards_view.py` (`Run Wild-Card Stress Test` writes `wildcard_runs` without confirmation/actor/safeguards)
  - `elicitation_view.py`, `evolution_view.py`, `knowledge_graph_view.py`, `signal_view.py` implement partial local checks instead of using `interface/safeguards.py` (`assert_writable_db`, `require_acting_person`, `require_confirmation`).

### 2.3 Wording Audit (`"validated"`, `"probability"`, `"likelihood"`)
- **`"validated"` in UI strings:**
  - `interface/dashboard.py` L385: filter dropdown uses `"validated"` instead of `"well-formed"` (with internal mapping to DB `"validated"`).
  - `interface/scenario_view.py` L648: status filter dropdown uses `"validated"` instead of `"well-formed"`.
  - `interface/experiment_view.py` L169 / `L39`: internal dict key `"validated"`, plus check all UI metric labels.
- **`"probability"` / `"likelihood"` in UI strings:**
  - `interface/banners.py` L19 & `interface/ui_guides.py` L419: `"Indicator alignment is not probability or likelihood; ..."` (negated disclaimer—acceptable if kept as explicit negation, or reworded if strict scan forbids).
  - `interface/claims_view.py` L353, L356, L636, L643: `"Probability (optional, 0.0-1.0)"`, `"Ingest External Probability or Approve Match"` (claims/external forecasts explicitly support optional probabilities per `docs/methodology.md` §8.2).
  - `interface/elicitation_view.py` L81, L99, L130: `"Question text (binary/probability)"`, `"Probability (0.0 - 1.0)"` (expert elicitation rounds explicitly collect probabilities per `docs/methodology.md` §8.5).
  - No archetype or configuration UI strings describe archetypes with probability or likelihood wording.

### 2.4 Raw JSON / Table Dumps & Help & Docs Gaps
- **Raw `st.json(...)` dumps** appear in 14 interface files (`multi_asi_view.py`: 7 calls, `triggers_view.py`: 4, `dashboard.py`: 3, `backtesting_view.py`: 2, `workbench_view.py`: 2, plus 1 each in `analysis_view.py`, `claims_view.py`, `elicitation_view.py`, `experiment_view.py`, `governance_view.py`, `hypotheses_view.py`, `indicators_view.py`, `knowledge_graph_view.py`, `simulation_view.py`).
- **Term-helper (`render_term_help`)**: Only used in 7 files (`dashboard.py`, `analysis_view.py`, `claims_view.py`, `governance_view.py`, `hypotheses_view.py`, `indicators_view.py`, `signposts_view.py`, `triggers_view.py`). Missing from `setup_view.py`, `multi_asi_view.py`, `workbench_view.py`, `trends_view.py`, `wildcards_view.py`, `consistency_view.py`, etc.
- **Help & Docs (`interface/help_view.py`, `interface/docs_helper.py`)**:
  - Only 6 of 25 `docs/*.md` files are listed in `HELP_DOCUMENTS` (`USER_GUIDE.md`, `installation.md`, `experiments.md`, `GLOSSARY.md`, `methodology.md`, `MULTI_ASI_PROTOCOL.md`). Missing: `TIMESERIES_GUIDE.md`, `COMPOSITION.md`, `COMPOSITION_RULES.md`, `HYPOTHESES.md`, `INDICATORS.md`, `TRENDS_METHOD.md`, `CLAIMS_PROTOCOL.md`, `CALIBRATION_METHOD.md`, `ELICITATION_PROTOCOL.md`, `SIMULATION_ASSUMPTIONS.md`, `REPRODUCING.md`, `API.md`, `scheduling.md`, `CONNECTOR_TERMS_CHECKLIST.md`, `STEP19_PROTOCOL.md`, etc.
  - Missing `"Research workflows"` tab linking to the Time-Series Workbench guide and `USER_GUIDE.md` sections.
  - Individual document version and `last_reviewed` date are shown only in the `About` dataframe, not per rendered document, and `APP_MINOR_RELEASE_DATE` is hardcoded to `2026-12-01`.

---

## 3. Number Consistency Audit

Verified against a read-only copy of `data/oasios.db` and the generated PDF (`/tmp/test_audit_report.pdf`):

| Quantity | Ground Truth (`data/oasios.db`) | `canonical_counts.py` | Dashboard / UI | PDF Report (`/tmp/test_audit_report.pdf`) | Disagreement / Root Cause |
|---|---|---|---|---|---|
| **Scenario counts by status** | `90` total (`83` non-excluded: `82` validated, `1` rejected; `7` excluded validated) | `{'total': 83, 'well_formed': 82, 'rejected': 1}` | `dashboard.py` L72–74 uses `ctx.scenarios.count()` directly (not `canonical_counts`) | Header/Overview: `83` (`82` well-formed, `1` rejected). **Table 1 (p. 9–10):** `0` rejected! | **Conflict:** Table 1 (`_build_experiments_section`, `pdf_report.py` L584) slices `rows[:14]` (most recent 14 experiments). The 1 rejected scenario (`schema_version=2.0`) belongs to an older experiment outside `rows[:14]`. |
| **Rejected scenarios** | `1` (`speculative`, `schema_version=2.0`) | `1` | `1` on Dashboard | `1` in Overview & Findings; `0` in Table 1; Figure 5 (Session 26 `multi_asi_rejection_chart`) shows `1` for `method=speculative` but `0` for `cell` | **Conflict:** `pdf_report.py` L2466 checks `masi.get("asi_count_regime")`, whereas `schema_version=2.0` uses `number_of_asis` (so `by_cell` is empty!). |
| **Registry source counts** | `32` total (`32` reviewed=1; `31` OPEN, `1` EXCLUDED `metaculus`; `29` missing `terms_url`) | `{'total': 32, 'reviewed': 32, 'missing_terms_url': 29}` | `governance_view.py` computes independently (not `canonical_counts`) | **Page 1 Registry Warning:** `"33 reviewed source(s) have missing terms_url or conditional license mismatch"`. Findings (p. 5): `29`. Figure 1 (p. 8): `32` total. | **Conflict:** `pdf_report.py` L314 prints `len(reg_warns)` (`33` warning rows) labeled as `"33 reviewed source(s)"` because 4 sources have both a missing `terms_url` and another warning! |
| **Matrix unrated share** | `607` unique pairs (`104` consistent, `2` conditional, `2` inconsistent, `499` unrated; `82.2%` unrated) | `unique_total: 607`, `unrated: 499` (`82.2%`) | `multi_asi_view.py` / `consistency_view.py` call `summarize_matrix_v2` | `499/607` in `report_findings.py` | **Note:** `canonical_counts.get_canonical_matrix_summary` deduplicates `(a,b)`/`(b,a)` to `607`; if an older matrix file or double-indexed list had symmetric entries (`1,214 = 607 * 2`), `summarize_matrix_v2` in `multi_asi_helpers.py` does not deduplicate. |
| **Multi-ASI strata observed counts** | `3` scenarios with `schema_version=2.0` (`2` validated, `1` rejected) | `example_multipolar_competitive: 3`, `single_system_baseline: 0`, `many_mixed_ecosystem: 0`, `total_multi_asi_scenarios: 68` | `multi_asi_view.py` calls `compute_strata_table` directly | **Multi-ASI Exploration (p. 31):** `single_system_baseline: 0`, `many_mixed_ecosystem: 0`, `example_multipolar_competitive: 3` | **Conflict:** (1) `compute_strata_table` counts `68` scenarios as having a `multi_asi` block (even `schema_version=0.1.0` rows that carry a default/empty `multi_asi` dict!) instead of filtering to `schema_version=2.0` (`3` scenarios). (2) Non-example strata have `0` observed because all 3 `2.0` scenarios fall in `example_multipolar_competitive`. |
| **Signal & corroboration counts** | `238` total (`99` reviewed, `139` unreviewed) | `summarize_signals_without_effect`: `238` total (`124` no effect, `114` with effect) | `signal_view.py` calls `count_corroboration_by_group` directly | `99` reviewed-only in Signals section; `238` full corpus in Step 19 table | Multiple independent callers (`signal_view.py`, `pdf_report.py`, `report_findings.py`) instead of one canonical helper. |
| **Archetype counts (`k` & cluster sizes)** | `80` non-excluded `0.1.0` scenarios | Not in `canonical_counts.py` | `analysis_view.py` uses `archetype_analysis.py` (`k=2`, silhouette=0.2753) | **Section 6 (p. 18):** `k=2` (`min_cluster_size>=3`). **Stress Test (p. 30):** `archetype_0`..`archetype_4` (**5** clusters!) | **Conflict:** `analysis/wildcard_stress.py` L181 hardcodes `k: int = 5` in `_assign_scenario_archetypes`, disagreeing with `archetype_analysis.py` (`k=2` by silhouette maximization). |

---

## 4. Chart Audit

Inspecting `analysis/chart_builders.py`, `analysis/pdf_charts.py`, `analysis/pdf_report.py`, and `analysis/pdf_report_s27.py` against `/tmp/test_audit_report.pdf`:

1. **Figure 1 (`Weekly Collection Coverage & Staleness Heatmap`, `build_collection_coverage_heatmap`):**
   - `collection_runs` has `0` rows in `data/oasios.db`, so `build_collection_coverage_heatmap` returns `status="insufficient_data"`. In `pdf_report_s27.py`, `add_session26_figure_block` omits `insufficient_data` charts from the figure sequence and puts them in the `"Not yet available"` table, which shifts all subsequent Figure numbers (`Source Governance Readiness Breakdown` becomes `Figure 1`, etc.).
   - In `interface/dashboard.py` L174, `chart_renderer.py` renders `insufficient_data` or empty coverage data.
2. **Figure 8 / Coverage-Adjusted Signal Series (`build_signal_coverage_adjusted_chart`, `chart_builders.py` L1006–1067):**
   - `pdf_report.py` L2535 passes `cov_sig = [r for r in all_tr if r.get("scope") == "world_coverage_signal"]`. Those rows from `trend_results` have `series_id` (a UUID!) and `n`, **not** `period` and `classification`!
   - `chart_builders.py` L1049 sets `x_k = "series_id"`, so `pdf_charts.py` falls through to the default bar chart and plots **counts per series UUID** instead of **shares per category over ISO weeks**!
3. **Old Coverage-Adjusted Share Chart (`pdf_report.py` L1892):**
   - Calls `build_coverage_adjusted_signal_series(ctx.trends, ctx.collection, "alignment_safety")` using the **old** taxonomy label `"alignment_safety"` instead of `"alignment_and_safety"`, producing flat zeros.
4. **Figure 12 / Multi-ASI Rejection Rate (`build_multi_asi_rejection_chart`, `chart_builders.py` L549–679 & `pdf_report.py` L2442–2481):**
   - `pdf_report.py` L2466 looks up `masi.get("asi_count_regime")`, which is absent in `schema_version=2.0` (`number_of_asis`), so `by_cell` is **empty** (no cells plotted!).
   - In `pdf_charts.py` L132–135, if `group_type` is present it formats `M: ...` / `C: ...`, but if `chart_builders` returns `x_key="group_type"` without custom handling in `chart_renderer.py`, every x-label becomes `"method"`.
5. **Figure 3 / Trends & Multi-series charts (`pdf_charts.py` L196–236):**
   - In `pdf_report.py`, older `_add_chart_block` calls (`Visualization 1`, `Visualization 2`, `Visualization 3`) coexist alongside `add_session26_figure_block` (`Figure 1..5`), causing **duplicate numbering schemes** and **missing entries in the TOC** (only 5 `Figure`s appear in the TOC, and the TOC prints `"Figure Figure 1:"` because `cap_text` already starts with `"Figure "` and the TOC prepends `"Figure "` again!).
6. **Figure 11 / Stress Test (`build_stress_test_coherence_shell`, `pdf_report.py` L2601–2618):**
   - Uses `k=5` (`archetype_0..4`) from `wildcard_stress.py`, which conflicts with `k=2` in Section 6 (`archetype_analysis.py`).
7. **Latest-run-only Trends table & Shortened digests:**
   - `pdf_report.py` Trends table lists historical `trend_results` rows (`73` rows) rather than latest-run-only, and model digests in some tables are not consistently shortened/annotated.

---

## 5. Label Audit

Old taxonomy labels (`alignment_safety`, `compute_hardware`, `ai_capability`, `governance_policy`, `geopolitics_security`, `economic_labor`, `general_weak_signal`) still appear in:

1. `analysis/trend_detection.py` L461–464: `("alignment_safety", "compute_hardware", "governance_policy", "ai_capability")` — **affects** `world_coverage_signal` trend detection and coverage-adjusted signal charts (yields 0 matches against 15-category signals in DB).
2. `analysis/pdf_report.py` L1892: `build_coverage_adjusted_signal_series(ctx.trends, ctx.collection, "alignment_safety")` — **affects** the Trends section coverage-adjusted chart in PDF reports (flat zero).
3. `parameter_engine/evidence_generator.py` L126–134: legacy keys (`alignment_safety`, `compute_hardware`, `governance_policy`, `geopolitics_security`, `economic_labor`) kept alongside 15-category keys in `_CLASSIFICATION_DELTAS`.
4. `signal_intelligence/relevance_scorer.py` L53, L59: `"ai_capability": 0.20`, `"general_weak_signal": 0.04` — **affects** relevance scoring weights for 15-category labels that don't match those old keys.
5. `tools/import_influence_hypotheses.py` L29–33: imports hypotheses using old keys (`alignment_safety`, `compute_hardware`, `governance_policy`, `geopolitics_security`, `economic_labor`).
6. `ablation_suite.py` L64: default ablation cell uses `--signal-classification ai_capability` — **affects** cold-start capability ablation filtering (matches 0 signals in DB).

---

## 6. Documentation Audit

### 6.1 Stubs (< 30 non-empty lines) & Missing Front Matter
- **6 stub documents:**
  - `docs/GLOSSARY.md` (8 non-empty lines)
  - `docs/COMPOSITION.md` (13 non-empty lines)
  - `docs/HYPOTHESES.md` (19 non-empty lines)
  - `docs/TIMESERIES_GUIDE.md` (24 non-empty lines)
  - `docs/TRENDS_METHOD.md` (25 non-empty lines)
  - `docs/REPRODUCING.md` (27 non-empty lines)
- **Missing front matter (`document`, `version`, `last_reviewed`, `applies_to`):** 23 of 26 markdown files lack YAML front matter; only `docs/USER_GUIDE.md`, `docs/experiments.md`, and `docs/installation.md` have it.
- **`LICENSE` file:** No `LICENSE` file exists in the repository root.

### 6.2 Broken Paths & Links
- `README.md`, `docs/OASIOS_PROJECT_CONTEXT.md`, `docs/OASIOS_PROJECT_STRUCTURE.md` reference `docs/data_model.md` (does not exist).
- `docs/OASIOS_PROJECT_STRUCTURE.md` references `data/calibration_mock.db` (does not exist).
- `docs/REPRODUCING.md` references `data/parameter_sets.json` and `data/signals.json` (do not exist).

### 6.3 Glossary Audit (`docs/GLOSSARY.md` vs. UI)
- **Used in UI (`interface/docs_helper.py` & `ui_guides.py`) but MISSING from `docs/GLOSSARY.md` (9 terms):** `Adequacy`, `Claim`, `Hypothesis`, `Indicator alignment`, `Influence model`, `MDC`, `Reviewed source`, `Snapshot`, `Well-formed`.
- **In `docs/GLOSSARY.md` but unused in UI or other docs (1 term):** `rolling_origin`.

### 6.4 CLI & UI Label Sync (`docs/USER_GUIDE.md` & `tools/check_docs.py`)
- All 28 `main.py` subcommands and documented flags exist in `main.py --help`.
- `docs/USER_GUIDE.md` is missing sections/table rows for 4 sidebar pages: **Setup Checklist**, **Multi-ASI**, **Time-Series Workbench**, and **Help & Docs**.
- `docs/USER_GUIDE.md` contains UI labels not found verbatim in `interface/*.py` (e.g., `Add or Resolve Claim (Interactive)`, `Claim text`, `Resolution date (YYYY-MM-DD)`).
- `tools/check_docs.py` currently fails with 13 errors and 3 warnings, and does not yet check all `docs/*.md` files for stubs, front matter, broken links, or `main.py --help` flags.

### 6.5 `docs/methodology.md` Status Markers
The following sections in `docs/methodology.md` are marked `[planned]` or `[in progress]` even though working code, CLI commands, UI views, and/or DB tables exist:
- §6.4 Statistical adequacy (`[in progress]` → built in `analysis/adequacy.py`, `indicators_view.py`, `indicator_adequacy` table)
- §6.5 Trend detection (`[planned]` → built in `analysis/trend_detection.py`, `trends_view.py`, `trend_results` table)
- §6.6 Review triggers and scheduled refresh (`[planned]` → built in `analysis/release_refresh.py`, `triggers_view.py`, `main.py triggers/refresh`)
- §7.2 Consistency matrix (`[planned or in progress]` → built in `parameter_engine/consistency_matrix.py`, `consistency_view.py`)
- §7.3 Signposts and indicator alignment (`[planned]` → built in `analysis/signpost_evaluator.py`, `signposts_view.py`)
- §7.4 Stress tests (`[planned]` → built in `analysis/wildcard_stress.py`, `wildcards_view.py`, `wildcard_runs` table)
- §7.5 Multi-ASI configurations (`[planned]` → built in `parameter_engine/multi_asi.py`, `composition/`, `multi_asi_view.py`, `main.py compose`)
- §7.6 Simulation (`[planned]` → built in `simulation/`, `simulation_view.py`, `simulation_runs` table)
- §8.3 Calibration and scoring (`[in progress]` → built in `forecasting/scoring.py`, `claims_view.py`, `main.py claims score`)
- §8.4 Backtesting (`[planned]` → built in `analysis/backtesting.py`, `backtesting_view.py`)
- §8.5 Expert elicitation (`[planned]` → built in `analysis/elicitation.py`, `elicitation_view.py`)
- §10 Provenance bundles (`[planned]` → built in `analysis/provenance_export.py`, `main.py export`)

### 6.6 `docs/OASIOS_IMPLEMENTATION_STATUS.md` & `config/metrics.yaml`
- `docs/OASIOS_IMPLEMENTATION_STATUS.md` has stale header date (`2026-12-05`), stale test counts (`752`/`767`/`784`), claims a `9-table` schema (now `54` tables across `25` migrations), and only summarizes Sessions 19–22 + UI/Review Fix (missing Sessions 23–28).
- `config/metrics.yaml`: All **24** metrics still have `definition: TODO` and `how_to_read: TODO` (**Needs a human author**).

---

## 7. Findings (Prioritized)

| ID | Severity | Where | What is wrong | Evidence | Proposed fix | Needs human decision? |
|---|---|---|---|---|---|---|
| **F1** | **Critical** | `analysis/canonical_counts.py`, `analysis/multi_asi_helpers.py`, `analysis/pdf_report.py`, `interface/*` | Counts disagree across views/report: Table 1 shows `0` rejected vs `1` on Dashboard; Page 1 says `33 reviewed source(s)` (count of warning rows, not `29` sources); `compute_strata_table` counts `68` multi-ASI scenarios instead of `3` `schema_version=2.0` scenarios | Read-only DB query + `/tmp/test_audit_report.pdf` | Route all views & report sections through `canonical_counts.py`, fix `audit_source_registry_warnings` source count, fix `compute_strata_table` to filter `schema_version == '2.0'` | Confirm `schema_version == '2.0'` filter for strata & whether excluded scenarios stay out of canonical counts |
| **F2** | **Critical** | `analysis/chart_builders.py`, `analysis/pdf_charts.py`, `analysis/pdf_report.py` | Figure 8 (`build_signal_coverage_adjusted_chart`) plots UUID `series_id` bars instead of category shares over weeks; Figure 12 (`build_multi_asi_rejection_chart`) has empty `by_cell` (`asi_count_regime` vs `number_of_asis`); old coverage chart queries `"alignment_safety"` (flat zero) | `pdf_report.py` L1892, L2466, L2535; `chart_builders.py` L1049 | Fix `by_cell` to read `number_of_asis`; pass weekly category share series to `build_signal_coverage_adjusted_chart`; use 15-category labels | No |
| **F3** | **High** | `analysis/wildcard_stress.py` vs `analysis/archetype_analysis.py` | Archetype counts disagree: Section 6 reports `k=2` (silhouette), Stress Test hardcodes `k=5` (`archetype_0..4`) | `wildcard_stress.py` L181 vs `archetype_analysis.py` | Use the same silhouette-selected `k` (or shared archetype assignment helper) in `wildcard_stress.py` | Confirm whether Stress Test should use `archetype_analysis.py`'s `k` |
| **F4** | **High** | `analysis/trend_detection.py`, `signal_intelligence/relevance_scorer.py`, `ablation_suite.py`, `tools/import_influence_hypotheses.py`, `analysis/pdf_report.py` | Old taxonomy labels (`alignment_safety`, `compute_hardware`, `ai_capability`, etc.) used instead of 15-category labels | Code search across 6 files | Replace with 15-category labels + single alias table in `canonical_counts.py` | No |
| **F5** | **High** | `analysis/pdf_report_s27.py`, `analysis/pdf_report.py` | TOC prints `"Figure Figure 1:"`, omits `Visualization 1..3` charts, `insufficient_data` charts shift figure numbers, Trends table shows all 73 historical rows instead of latest run | `/tmp/test_audit_report.pdf` p. 2, 11, 14, 18 | Unify figure numbering, fix TOC prefix, move `insufficient_data` to one `"Not yet available"` table, filter Trends table to latest run | No |
| **F6** | **High** | `interface/ui_guides.py`, `interface/workbench_view.py` | `workbench` missing from `PAGE_GUIDES`; all 22 guides lack `"controls"` key | `ui_guides.py` inspection | Add `"workbench"` guide and `"controls"` key to all 23 page guides | No |
| **F7** | **High** | `interface/safeguards.py`, `interface/*_view.py` | 7 write-capable views (`backtesting`, `consistency`, `hypotheses`, `signposts`, `simulation`, `trends`, `wildcards`) lack `safeguards` confirmation + acting person's name; `render_security_banner` not shown on all pages | `interface/*.py` inspection | Wire `safeguards` (`assert_writable_db`, `require_acting_person`, `require_confirmation`) and `render_security_banner` across all write controls | No |
| **F8** | **Medium** | `interface/dashboard.py`, `interface/scenario_view.py` | UI filter dropdowns show `"validated"` instead of `"well-formed"` | `dashboard.py` L385, `scenario_view.py` L648 | Display `"well-formed"` in UI labels while mapping to `"validated"` in DB queries | No |
| **F9** | **Medium** | `interface/help_view.py`, `interface/docs_helper.py` | Only 6 of 25 `docs/*.md` files render in Help & Docs; missing `"Research workflows"` tab and per-doc version/date warnings | `docs_helper.py` L19–44, `help_view.py` | Register all `docs/*.md` in `HELP_DOCUMENTS`, add `"Research workflows"` tab, show per-doc version/`last_reviewed` | No |
| **F10** | **Medium** | `interface/setup_view.py` / `interface/dashboard.py` | No unified rule-based "Next actions" panel summarizing findings (`no_collection_runs`, `zero_claims_registered`, `registry_missing_terms_url`, `unrated_matrix_pairs`, etc.) | `report_findings.py` exists for PDF only | Surface `report_findings.py` rule-based next actions on Dashboard / Setup Checklist | No |
| **F11** | **Medium** | `docs/GLOSSARY.md`, `docs/*.md`, `README.md`, `tools/check_docs.py` | 6 stub docs, 23 docs missing front matter, 9 UI glossary terms missing from `GLOSSARY.md`, broken `docs/data_model.md` links, stale `methodology.md` status markers, stale `OASIOS_IMPLEMENTATION_STATUS.md` | `tools/check_docs.py` + doc audit | Sync all docs in Phase 3 and tighten `tools/check_docs.py` | Confirm whether `rolling_origin` should stay in `GLOSSARY.md` |

---

## 8. Questions for You

1. **Multi-ASI strata count:** Should `compute_strata_table` count only scenarios with `schema_version == "2.0"` (giving `3` multi-ASI scenarios on `data/oasios.db`), or all scenarios that carry a `multi_asi` dict (`68`)?
2. **Excluded scenarios:** `data/oasios.db` has `7` scenarios with `excluded=1` (all `validated`, `schema_version=0.1.0`). Confirm that canonical counts should continue to report the `83` non-excluded scenarios (`82` well-formed, `1` rejected).
3. **Stress Test archetype `k`:** Should `analysis/wildcard_stress.py` use the silhouette-selected `k` from `analysis/archetype_analysis.py` (`k=2` on current data) instead of hardcoded `k=5` so Stress Test and Section 6 agree?
4. **Glossary term `rolling_origin`:** It is in `docs/GLOSSARY.md` but currently unused in the UI and other docs. Keep it (and reference it in `TIMESERIES_GUIDE.md`) or remove it?
5. **Confirm Phase 2 scope:** Please confirm which findings (F1–F11) to fix in Phase 2 before I make any code changes.

---

## 9. Resolution Status (Phase 2 & Phase 3)

| ID | Status | Resolution Summary |
|---|---|---|
| **F1** | **Resolved** | Unified counts in `analysis/canonical_counts.py`, filtered `compute_strata_table` to `schema_version == '2.0'` (`3`), deduplicated Page 1 Registry Warning (`29`), wired `canonical_counts` across UI views and `pdf_report.py`. |
| **F2** | **Resolved** | Fixed `build_signal_coverage_adjusted_chart` to plot weekly category shares, fixed `build_multi_asi_rejection_chart` (`Method:` / `Cell:`), replaced `"alignment_safety"` in `pdf_report.py`. |
| **F3** | **Resolved** | Updated `analysis/wildcard_stress.py` to default `k=None` and use `_select_k_with_min_size(..., min_cluster_size=3)` from `archetype_analysis.py` (`k=2`). *(Note: pre-existing rows in `wildcard_runs` on `data/oasios.db` were left untouched per ground rules.)* |
| **F4** | **Resolved** | Added `LEGACY_TAXONOMY_ALIASES`, `resolve_taxonomy_category()`, and `TAXONOMY_INFLUENCE_MAP` in `analysis/canonical_counts.py`; replaced legacy labels in `trend_detection.py`, `relevance_scorer.py`, `ablation_suite.py`, `import_influence_hypotheses.py`, and `pdf_report.py`. |
| **F5** | **Resolved** | Fixed TOC double prefix in `pdf_report_s27.py`, unified `_add_chart_block` figure numbering/TOC registration, added `"Showing X of N"` captions, and kept latest-run-only Trends table + single `"Not Yet Available"` table. |
| **F6** | **Resolved** | Added `"workbench"` to `interface/ui_guides.py` and ensured all 23 page guides have `purpose`, `how_to_read`, `limits`, `workflow`, `related_terms`, and `controls`. |
| **F7** | **Resolved** | Displayed `LOCAL_ONLY_NOTICE` in the sidebar on all pages and wired `assert_writable_db`, `require_acting_person`, and `require_confirmation` across all write-capable views. |
| **F8** | **Resolved** | Replaced `"validated"` in UI selectbox options and guide strings (`dashboard.py`, `scenario_view.py`, `ui_guides.py`) with `"well-formed"`. |
| **F9** | **Resolved** | Updated `docs_helper.py` (`discover_help_documents`) and `help_view.py` to render all `docs/*.md` files with search, added `"Research workflows"` tab, and showed `version` / `last_reviewed` with stale warnings. |
| **F10** | **Resolved** | Added rule-based **Next Actions** panel on the Dashboard backed by `evaluate_report_findings()`. |
| **F11** | **Resolved** | Synced `README.md`, `docs/methodology.md`, `docs/USER_GUIDE.md`, `docs/GLOSSARY.md` (removed `rolling_origin`, added UI terms), `docs/installation.md`, `docs/experiments.md`, `docs/TIMESERIES_GUIDE.md`, `docs/OASIOS_IMPLEMENTATION_STATUS.md`, `docs/CHANGELOG.md`, and `tools/check_docs.py`. |

---

## 10. Needs a human author

The following items require human authorship or governance decisions and were intentionally left unchanged:

### Pending Metric Definitions in `config/metrics.yaml` (`"Definition pending"` / `TODO`, 24 metrics)
- `experiments_count`: Experiments Count (`definition: TODO`, `how_to_read: TODO`)
- `scenarios_well_formed_count`: Well-Formed Scenarios Count (`definition: TODO`, `how_to_read: TODO`)
- `scenarios_rejected_count`: Rejected Scenarios Count (`definition: TODO`, `how_to_read: TODO`)
- `signals_count`: Signals Count (`definition: TODO`, `how_to_read: TODO`)
- `unclassified_share`: Unclassified Signal Share (`definition: TODO`, `how_to_read: TODO`)
- `source_concentration`: Top-Source Signal Share (`definition: TODO`, `how_to_read: TODO`)
- `corroboration_count`: Corroborated Story Groups (`definition: TODO`, `how_to_read: TODO`)
- `collection_coverage`: Weekly Collection Coverage (`definition: TODO`, `how_to_read: TODO`)
- `governance_readiness`: Source Governance Readiness (`definition: TODO`, `how_to_read: TODO`)
- `consistency_matrix_ratings`: Consistency Matrix Pairwise Ratings (`definition: TODO`, `how_to_read: TODO`)
- `multi_asi_rejection_rate`: Multi-ASI Rejection Rate (`definition: TODO`, `how_to_read: TODO`)
- `multi_asi_audit_findings`: Narrative Audit Findings (`definition: TODO`, `how_to_read: TODO`)
- `evolution_fitness`: Evolutionary Generation Fitness (`definition: TODO`, `how_to_read: TODO`)
- `evolution_novelty`: Evolutionary Novelty vs Fitness (`definition: TODO`, `how_to_read: TODO`)
- `indicator_adequacy`: World Indicator Adequacy & Series (`definition: TODO`, `how_to_read: TODO`)
- `indicator_mdc`: Minimum Detectable Change (MDC) (`definition: TODO`, `how_to_read: TODO`)
- `signal_coverage_adjusted`: Coverage-Adjusted Signal Series (`definition: TODO`, `how_to_read: TODO`)
- `claims_calibration_brier`: Claims Reliability & Brier Score (`definition: TODO`, `how_to_read: TODO`)
- `claims_skill_score`: Claims Brier Skill Score vs Baselines (`definition: TODO`, `how_to_read: TODO`)
- `signpost_alignment`: Signpost Alignment Counts (`definition: TODO`, `how_to_read: TODO`)
- `signpost_evidence_interval`: Signpost Evidence Interval vs Threshold (`definition: TODO`, `how_to_read: TODO`)
- `stress_test_coherence`: Stress Test Perturbation Coherence (`definition: TODO`, `how_to_read: TODO`)
- `simulation_trajectory`: Simulation Trajectory (`definition: TODO`, `how_to_read: TODO`)
- `backtest_hit_rate`: As-Of Backtest Hit Rate (`definition: TODO`, `how_to_read: TODO`)

### Pending Human Governance & Licensing Items
- **Source Registry `terms_url`s:** `29` reviewed sources in `source_registry` still require verified `terms_url` entries.
- **Consistency Matrix v2 Ratings:** `499` of `607` unique pairs in `config/consistency_matrix_v2.yaml` remain `unrated`.
- **Repository License:** No `LICENSE` file exists in the repository root.
- **Worked Examples:** `docs/TIMESERIES_GUIDE.md` Section 5 is reserved for user-supplied worked examples.
