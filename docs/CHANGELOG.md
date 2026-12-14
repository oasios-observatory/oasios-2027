---
document: OASIOS Changelog
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Changelog

## [0.3.0] - 2026-12-14

### Added
- **Single Version Source (`core/version.py`):** Added `__version__`, `APP_VERSION`, and `get_app_version()` (preferring `pyproject.toml` next to the source tree, falling back to `importlib.metadata`) plus `python main.py --version` and `tests/test_version.py`.
- **Report Provenance (`analysis/pdf_report.py`, `analysis/pdf_report_sections.py`):** Added application version, influence-model version, consistency-matrix versions (`v1` & `v2`), persisted scenario prompt version(s), and SQLite schema/migration level to the cover provenance header and `Appendix C: Versions & Provenance`.
- **Source Independence & Nav-Chrome Filtering (`config/source_independence.yaml`, `signal_intelligence/connectors/credibility.py`, `signal_intelligence/connectors/public_reports.py`, `tools/cleanup_nav_chrome.py`):** Added `caisi -> nist` parent-organization mapping (applied at enrichment and aggregation time), shared `classify_nav_chrome` filtering across all `_PublicReportBaseConnector` subclasses and audit tooling, `sqlite3.Connection.backup()` overwrite-refusal guard, and `nav_chrome_provenance_links` info finding (`analysis/report_findings.py`).
- **Unified Taxonomy & Classifier Gate (`config/taxonomy.yaml`, `tools/evaluate_classifier.py`, `data/classifier_labeled_sample.json`, `config/classifier_baseline.json`):** Consolidated the 15-category ASI taxonomy into `config/taxonomy.yaml` and added a baseline precision/recall & unclassified-share gate.
- **CI Workflow (`.github/workflows/ci.yml`):** Added Python 3.12 CI running `ruff check .`, `pytest -q -n auto -p no:cacheprovider tests`, and `python tools/check_docs.py`.

### Changed
- **Version Resolution & Wiring:** Replaced hard-coded `"0.2.0"` references across CLI, API, dashboard, `tools/check_docs.py`, and `interface/docs_helper.py` with `core.version.APP_VERSION` / `get_app_version`.
- **Exclusion Propagation:** Enforced `COALESCE(excluded, 0) = 0` in `ablation_suite.fetch_signal_pool`, `SnapshotRepository.create_snapshot`, and `SignalRepository` query methods (`get_by_classification`, `get_by_type`, `get_by_source`, `search`).
- **Test Isolation:** Decoupled `tests/test_session5_collection_and_backups.py`, `tests/test_interface.py`, `tests/test_audit_multi_asi.py`, and `tests/test_audit_phase2_fixes.py` from live `data/oasios.db` and `config/source_registry.json`.

### Fixed
- **PDF Report Correctness (`analysis/pdf_report.py`, `analysis/pdf_report_sections.py`, `analysis/diversity.py`, `analysis/report_findings.py`):** Fixed multi-pass TOC page numbering, sequential `Figure N:` numbering via `ReportTracker.next_figure()`, bootstrap diversity CI `min_ci_n` suppression and bounds consistency (`ci_low <= estimate <= ci_high`), Evidence Sensitivity Tornado chart/table parity, and Section 14 stress-test run/scheme mismatch reporting.
- **HTML Script Stripping:** Stripped HTML comments, `<script>`, `<style>`, and `<noscript>` blocks (e.g., New Relic `NREUM`) before tag removal in `_PublicReportBaseConnector`.

### Removed
- **Registry Pinning (`tests/test_invariants.py`, `tests/invariants_pinned.json`):** Removed `test_source_registry_hash_and_decisions_match_pinned`, `source_registry_sha256`, and `source_registry_decisions` so deliberate `config/source_registry.json` updates do not break CI.

### Known issues
- Empirical tables on `data/oasios.db` remain empty (`forecast_claims`: `0`, `indicator_observations`: `0`, `collection_runs`: `0`).
- NIST/CAISI public-report connectors currently read index pages only and contribute `0` valid signals after `nav_chrome` cleanup.
- The `"super intelligence"` / `"SI"` terminology normalization policy for `SignalClassifier` and `RelevanceScorer` (R6b item 8) is pending maintainer approval.
- Existing `wildcard_runs` rows in `data/oasios.db` (latest `run_id`: `0430533b-25f8-49bc-ba02-b1c675dd5c68`, `2026-12-07T17:06:22Z`) pre-date `0.3.0` scheme tracking and should be regenerated.

### Release notes (0.3.0)
- **Database & Migrations:** Current schema/migration level is `25` (`database/migrations/001_initial_schema.sql` through `025_timeseries_workbench.sql`). `database/database.py` (`Database.migrate()`) applies pending numbered `.sql` migrations automatically; an existing `0.2.0` `data/oasios.db` already at migration `25` requires **no** migration steps for `0.3.0`.
- **Pinned Invariants:** `tests/invariants_pinned.json` retains `migrations_count: 25` and all 25 migration SHA-256 hashes unchanged (only the registry pin keys were removed earlier in `[0.2.0-task1c-unpin-registry]`). Corpus snapshot hashes remain 8-character SHA-256 prefixes.
- **Maintainer Data Operations (NOT part of the code release — run manually by the maintainer):**
  1. Soft-exclude persisted nav-chrome signals with verified backup:
     `python tools/cleanup_nav_chrome.py --db-path data/oasios.db --apply --backup-path data/backups/oasios_pre_r6_cleanup.db`
  2. Regenerate wildcard stress-test runs after cleanup:
     `python main.py wildcards run` (or `python main.py wildcards` from the CLI/Streamlit Wildcards view).

## Development history (pre-0.3.0)

## [0.2.0-r6-source-independence-and-nav-filter] - 2026-12-13

### Source Independence Mapping, Nav-Chrome Filtering & Exclusion Propagation (R6)
- **Config (`config/source_independence.yaml`):** Added `source_independence` (`caisi: nist`) and `public_reports_filter` (`min_title_length: 20`, `min_content_length: 120`, `nav_denylist`, `denied_url_path_segments`, and updated `nist`/`caisi` `allowed_url_patterns` covering `nist.gov/caissi/...`, `nist.gov/blogs/caissi-research-blog/...`, `nist.gov/super-intelligence`, `nist.gov/ai`, plus substantive landing pages).
- **Credibility, Corroboration & Shared Filter (`signal_intelligence/connectors/credibility.py`):** Added mtime-cached `load_source_independence_config`, `resolve_independence_source`, `resolve_independence_group`, and single shared `classify_nav_chrome` (with `min_description_length` deprecated alias and `content`-first precedence); applied independence mapping in `tag_signal_credibility`, `count_corroboration_by_group`, and `coverage_report_by_source`.
- **Public Reports Filter & Run Counters (`signal_intelligence/connectors/public_reports.py`, `signal_intelligence/scheduled_collector.py`):** Stripped HTML comments, `<script>`, `<style>`, and `<noscript>` blocks (e.g. New Relic `NREUM`) before tag removal; used `classify_nav_chrome`; tracked/logged `links_seen`, `rejected_by_reason`, `kept` (WARNING when all links rejected) and persisted rejection counters in `collection_runs`.
- **Audit, Backup Guard & Exclusion Propagation (`tools/cleanup_nav_chrome.py`, `ablation_suite.py`, `database/repositories/snapshot_repository.py`, `database/repositories/signal_repository.py`, `analysis/report_findings.py`):** Added `sqlite3.Connection.backup()` overwrite-refusal & row-count verification; propagated `COALESCE(excluded, 0) = 0` to `ablation_suite.fetch_signal_pool`, `SnapshotRepository.create_snapshot`, and `SignalRepository` query methods; added `nav_chrome_provenance_links` info finding.
- **Tests (`tests/test_r6_source_independence_and_nav_filter.py`):** Added tests for CAISSI URLs, NREUM stripping, per-run counters, mtime cache, backup guard, exclusion propagation across canonical counts/trends/snapshots/sensitivity/ablation/KG, and provenance finding.

## [0.2.0-task3-report-provenance] - 2026-12-13

### PDF Report Provenance & Version Tracking
- **Cover Header & Appendix C (`analysis/pdf_report.py`, `analysis/pdf_report_sections.py`):** Added application version (`core.version.APP_VERSION`), influence-model version, consistency-matrix versions (`v1` & `v2`), persisted scenario prompt version(s), and schema/migration level (`ctx.database.get_schema_version()`) to both the cover provenance header and `Appendix C: Versions & Provenance`.
- **Tests (`tests/test_pdf_toc_and_figures.py`):** Added `test_pdf_report_cover_and_appendix_include_provenance_versions` verifying all provenance fields appear on the cover page and in Appendix C.

## [0.2.0-task2-version-ssot] - 2026-12-13

### Single Source of Truth for Application Version
- **Version Module (`core/version.py`):** Added `__version__`, `APP_VERSION`, and `get_app_version()` resolving from `importlib.metadata` when installed and falling back to `pyproject.toml` via `tomllib`/`tomli` (never a hard-coded literal).
- **CLI, API, Dashboard & Docs (`cli/parser.py`, `api/app.py`, `interface/dashboard.py`, `tools/check_docs.py`, `interface/docs_helper.py`):** Replaced hard-coded `"0.2.0"` references with `APP_VERSION` / `get_app_version` and added `python main.py --version`.
- **Tests (`tests/test_version.py`, `tests/test_session24_help_docs.py`):** Added version SSOT and CLI `--version` tests and replaced hard-coded `"0.2.0"` assertions in help/docs tests with `APP_VERSION`.

## [0.2.0-report-fixes-r1-r3-r4-r5] - 2026-12-13

### PDF Report, Diversity CI, Tornado & Stress-Test Fixes
- **R1 — Stabilized TOC & Figure Numbering (`analysis/pdf_report.py`, `analysis/pdf_report_sections.py`):** Stabilized multi-pass TOC page numbers after TOC table + `PageBreak()` rendering so TOC page numbers match final PDF pages; normalized `"Visualization:"` / `"Visualization N:"` prefixes so `ReportTracker.next_figure()` assigns unique sequential `Figure N:` numbers.
- **R3 — Diversity CI Consistency (`analysis/diversity.py`, `analysis/pdf_report.py`):** Added `min_ci_n: int = 20` suppression (`"n too small for an interval"`) when sample size is below threshold, and computed `ci["mean"]`, `ci_low`, and `ci_high` from the same bootstrap resamples when `n >= min_ci_n` so `ci_low <= estimate <= ci_high` always holds.
- **R4 — Tornado Chart & Table Parity (`analysis/pdf_report.py`):** Built both the Evidence Sensitivity Tornado chart and table from the same `top_t` list (removing the `[:8]` truncation) and clarified the caption as deterministic normalized influence-model deltas.
- **R5 — Stress-Test Run Metadata & Scheme Mismatch (`interface/wildcards_view.py`, `analysis/pdf_report.py`, `analysis/report_findings.py`):** Labeled Section 14 with the latest `run_id`, timestamp, and archetype scheme `k`, and added `stress_test_archetype_scheme_mismatch` finding + next action when stress-test `k` differs from Section 6 analysis `k`.
- **Tests (`tests/test_pdf_toc_and_figures.py`, `tests/test_consistency_and_diversity.py`):** Added fixture-DB `pypdf` TOC/figure, tornado parity, stress-test scheme, and diversity CI bounds/suppression tests.

## [0.2.0-task4-classifier-gate] - 2026-12-13

### Classifier Evaluation & Precision Gate
- **Labeled Sample & Baseline (`data/classifier_labeled_sample.json`, `config/classifier_baseline.json`):** Added an extended copy of `data/kg_labeled_sample.json` with `expected_category` labels (`n=55`) and stored the baseline accuracy (`0.4727`, `tolerance=0.05`, `unclassified_share=0.1455`).
- **Evaluator & Gate (`tools/evaluate_classifier.py`, `tests/test_classifier_evaluation.py`):** Added per-category precision/recall and unclassified-share evaluation writing `reports/classifier_evaluation.json`, refusing per-category scores when `support < 5`, and failing if overall accuracy drops below `baseline_accuracy - tolerance`.

## [0.2.0-task3-taxonomy-unification] - 2026-12-13

### Single Taxonomy Source
- **Unified Taxonomy (`config/taxonomy.yaml`, `core/config_manager.py`):** Consolidated the 15-category ASI taxonomy, unioned keyword lists, fallback `"unclassified"`, and `legacy_aliases` into `config/taxonomy.yaml`, loaded via `ConfigManager.load_taxonomy()`.
- **Shared Classifier & Credibility (`signal_intelligence/signal_classifier.py`, `signal_intelligence/connectors/credibility.py`, `analysis/canonical_counts.py`):** Updated `SignalClassifier` (with token + underscore/space/hyphen phrase matching), `classify_asi_taxonomy` (delegating to `SignalClassifier`), and `LEGACY_TAXONOMY_ALIASES` to read from `config/taxonomy.yaml`.
- **Characterization Tests (`tests/test_taxonomy_unification.py`):** Verified `SignalClassifier` and `classify_asi_taxonomy` agree across all 55 signals in `data/kg_labeled_sample.json` and all signals in `data/fixture_oasios.db`.

## [0.2.0-task2-ci-workflow] - 2026-12-13

### Continuous Integration
- **GitHub Actions (`.github/workflows/ci.yml`):** Added Python 3.12 CI workflow running `pip install -e ".[dev]"`, `ruff check .`, `pytest -q -n auto -p no:cacheprovider tests`, and `python tools/check_docs.py` with no network or Ollama dependencies.

## [0.2.0-task1c-unpin-registry] - 2026-12-13

### Invariant Pinning Update
- **Registry Pin Removal (`tests/test_invariants.py`, `tests/invariants_pinned.json`):** Removed `test_source_registry_hash_and_decisions_match_pinned`, `source_registry_sha256`, and `source_registry_decisions` so deliberate human updates to `config/source_registry.json` do not break CI.

## [0.2.0-task1-decouple-tests] - 2026-12-13

### Test Isolation & Fixture Decoupling
- **Registry Isolation (`tests/test_session5_collection_and_backups.py`):** Added `_make_isolated_registry` in `tmp_path` so `test_collect_partial_failure_and_alert_creation` and `test_collect_enforces_rate_limit_terms_warning_and_refuses_unreviewed` no longer depend on live `config/source_registry.json`.
- **Feed Catalog Count (`tests/test_interface.py`):** Updated `test_feed_presets_and_custom_feed_catalog` to derive `expected_count` from `config/feeds.json`'s `sources` list instead of hard-coding `28`.
- **Fixture DB Decoupling (`tests/test_audit_multi_asi.py`, `tests/test_audit_phase2_fixes.py`):** Updated `test_audit_writes_40_row_sample_with_empty_human_label` to seed 40 active scenarios in a `tmp_path` copy of `data/fixture_oasios.db`, and updated `test_canonical_counts_consistency_across_views` and `test_next_actions_rule_based` to copy `data/fixture_oasios.db` instead of `data/oasios.db`.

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
