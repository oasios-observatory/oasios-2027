---
document: OASIOS Changelog
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Changelog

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
