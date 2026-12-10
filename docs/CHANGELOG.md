---
document: OASIOS Changelog
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Changelog

## [0.2.0-test-suite-green] - 2026-12-09

### Test Suite & Code Fixes
- **Legacy `schema_version` (`tests/test_multi_asi_extension.py`):** Updated `test_legacy_unchanged_after_migration_and_byte_identical_default` so legacy parameter sets (`number_of_asis == "not_specified"`) must remain `"1.0"` while explicit multi-ASI parameter sets are `"2.0"`.
- **Snapshot Hash Length (`tests/test_corpus_snapshots.py`, `analysis/pdf_report.py`):** Aligned `test_report_from_snapshot_reproducible_and_isolated_from_live_db_writes` on the 8-character SHA-256 prefix (`[:8]`) already used in `analysis/pdf_report.py` (`_file_sha256_short`, `snap['id'][:8]`, `snap['content_hash'][:8]`).
- **`st.tabs` Mock & Guard (`interface/experiment_view.py`, `tests/test_interface.py`):** Guarded `st.tabs(...)` unpacking in `interface/experiment_view.py` with `contextlib.nullcontext()` fallbacks when mocked/empty, and set `fake_st.tabs.side_effect` in `tests/test_interface.py`.
- **Reviewed Signal Fixture (`tests/test_interface.py`):** Set `review_status_at_collection="reviewed"` on the seeded signal in `seeded_ctx` to match `dashboard._canonical_dashboard_counts(ctx)` (`reviewed_only=True`).
- **Help Docs & Glossary (`docs/GLOSSARY.md`, `tests/test_session24_help_docs.py`):** Replaced `"forecasts"` with `"never probability estimates"` in `docs/GLOSSARY.md`; added `docs/TIMESERIES_GUIDE.md` to the complete-docs temp fixture and tested `stale_review` on an isolated temp `project_root` in `tests/test_session24_help_docs.py`.
- **Multi-ASI Strata Fixture (`tests/test_session25_multi_asi_ui.py`):** Added explicit `"schema_version"` (`"2.0"` vs `"1.0"`) to synthetic scenarios in `test_strata_observed_counts_and_example_exclusion` to match `compute_strata_table`'s `2.0` filter.
- **Indicator Series Chart Filter (`analysis/chart_builders.py`):** Fixed `build_indicator_series_chart()` filtering rows by `r.get("period") and r.get("classification")` instead of `isinstance(r.get("value"), (int, float))`.

### Verification (`2026-12-09`)
- **VM Python Shim:** `462` passed, `1` skipped (`test_live_arxiv_smoke` / network-disabled), `0` code/test failures (`test_ollama_client.py` `mock_sleep` verified separately with fixture support). Note: `pytest`, `black`, and `ruff` are not installed in the VM sandbox; local `pytest -q -n 6 -p no:cacheprovider tests` run pending via `changes_test_green_20261209.patch`.
- **Docs Check (`python3 tools/check_docs.py`):** `PASS (0 error(s), 0 warning(s))`.

## [0.2.0-audit-sync] - 2026-12-09

### Phase 1: Project Audit
- Added `docs/AUDIT_REPORT.md` covering the full inventory (23 UI pages, 28 CLI subcommands, 25 migrations, 54 database tables), interface audit, number consistency audit, chart audit, taxonomy label audit, documentation audit, prioritized findings (F1–F11), and human-decision questions.

### Phase 2: Interface, Charts & Report Fixes
- **Canonical Counts (`analysis/canonical_counts.py`):** Unified scenario status counts (`83` non-excluded: `82` well-formed, `1` rejected), deduplicated registry counts (`32` total, `29` missing `terms_url`), deduplicated Consistency Matrix v2 unique pairs (`607` total, `499` unrated), `schema_version == "2.0"` Multi-ASI strata counts (`3` multi-ASI scenarios), signal/corroboration counts, and silhouette-selected archetype clustering (`k=2` via `archetype_analysis.py` in `wildcard_stress.py`). Wired canonical counts into `interface/dashboard.py`, `interface/governance_view.py`, `interface/consistency_view.py`, `interface/multi_asi_view.py`, `interface/signal_view.py`, `interface/analysis_view.py`, and `analysis/pdf_report.py`.
- **Taxonomy & Wording:** Added `LEGACY_TAXONOMY_ALIASES`, `resolve_taxonomy_category()`, and `TAXONOMY_INFLUENCE_MAP` (mapping every 15-category label to `_CLASSIFICATION_DELTAS` or explicit `none` without modifying any delta). Replaced legacy taxonomy labels in `analysis/trend_detection.py`, `analysis/pdf_report.py`, `signal_intelligence/relevance_scorer.py`, `ablation_suite.py`, and `tools/import_influence_hypotheses.py`. Replaced `"validated"` with `"well-formed"` in UI filter dropdowns and guides (`interface/dashboard.py`, `interface/scenario_view.py`, `interface/ui_guides.py`).
- **Charts & PDF Layout (`analysis/chart_builders.py`, `analysis/pdf_report.py`, `analysis/pdf_report_s27.py`):** Fixed `build_multi_asi_rejection_chart()` grouping (`Method:` / `Cell:`), fixed `build_signal_coverage_adjusted_chart()` to plot weekly category shares rather than UUID counts, fixed TOC double `"Figure Figure"` / `"Table Table"` prefixes, deduplicated Page 1 Registry Warning (`29` sources), ensured Table 1 includes experiments with `scenarios_rejected > 0`, and added `"Showing X of N"` captions.
- **Page Guides & Help (`interface/ui_guides.py`, `interface/docs_helper.py`, `interface/help_view.py`):** Added the `workbench` guide and `controls` key across all 23 page guides; updated Help & Docs to discover and render all `docs/*.md` files with search, added the `"Research workflows"` tab, and displayed `version` / `last_reviewed` warnings when older than app version `0.2.0`.
- **Next Actions & Safeguards:** Added a rule-based **Next Actions** panel on the Dashboard (`evaluate_report_findings`), displayed `LOCAL_ONLY_NOTICE` in the sidebar on all pages, and wired `assert_writable_db`, `require_acting_person`, and `require_confirmation` across all write-capable views.
- **Tests:** Added `tests/test_audit_phase2_fixes.py` and updated `tests/test_session24_help_docs.py` and `tests/test_session25_multi_asi_ui.py`.

### Phase 3: Documentation Sync
- Updated `README.md`, `docs/methodology.md`, `docs/USER_GUIDE.md`, `docs/GLOSSARY.md` (removed `rolling_origin`, added all UI terms), `docs/installation.md`, `docs/experiments.md`, `docs/TIMESERIES_GUIDE.md`, `docs/OASIOS_IMPLEMENTATION_STATUS.md`, and `docs/AUDIT_REPORT.md` (`Resolved / Not resolved` + `"Needs a human author"` metric list).
- Added YAML front matter (`document`, `version`, `last_reviewed`, `applies_to`) to all `docs/*.md` files and updated `tools/check_docs.py` to enforce all Phase 3 checks.

### Verification & Audit Notes (`2026-12-09`)
- Regenerated and inspected the 37-page full PDF report against a read-only copy of `data/oasios.db` (`/tmp/oasios_audit_ro.db`).
- Verified Page 1 Registry Warning (`29` reviewed sources), Table 1 (`1` rejected scenario), sequential TOC figure numbering, and `build_signal_coverage_adjusted_chart` weekly category shares.
- Executed `tests/test_audit_phase2_fixes.py` (`8/8` passed via Python shim) and `tools/check_docs.py`.
- Left `data/oasios.db`, influence-model deltas, schema, and `config/metrics.yaml` pending definitions untouched.
- Exported final diff from `baseline` to `changes.patch`.

### Files Touched Summary
- **Analysis & Charts:** `analysis/canonical_counts.py`, `analysis/multi_asi_helpers.py`, `analysis/wildcard_stress.py`, `analysis/trend_detection.py`, `analysis/chart_builders.py`, `analysis/pdf_report.py`, `analysis/pdf_report_s27.py`.
- **Signal & Tools:** `signal_intelligence/relevance_scorer.py`, `ablation_suite.py`, `tools/import_influence_hypotheses.py`, `tools/check_docs.py`.
- **Interface & Tests:** `interface/*.py` (canonical counts, safeguards, 23 page guides, Help & Docs, Next Actions), `tests/test_audit_phase2_fixes.py`, `tests/test_session24_help_docs.py`, `tests/test_session25_multi_asi_ui.py`.
- **Documentation:** `README.md`, `docs/methodology.md`, `docs/USER_GUIDE.md`, `docs/GLOSSARY.md`, `docs/installation.md`, `docs/experiments.md`, `docs/TIMESERIES_GUIDE.md`, `docs/OASIOS_IMPLEMENTATION_STATUS.md`, `docs/AUDIT_REPORT.md`, `docs/CHANGELOG.md`, plus front matter across `docs/*.md`.
