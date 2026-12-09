---
document: Reproducing an OASIOS Release from an Open Provenance Bundle
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Reproducing an OASIOS Release from an Open Provenance Bundle

This guide explains how to export, verify, and reproduce an OASIOS release bundle while respecting source licences.

---

## 1. Exporting a Release Bundle

Export a recorded release in either W3C PROV-JSON (`prov`) or RO-Crate 1.1 (`rocrate`) format:

```bash
python main.py export --release <RELEASE_ID> --format prov --out data/exports/my_bundle
# or RO-Crate:
python main.py export --release <RELEASE_ID> --format rocrate --out data/exports/my_crate
```

Every bundle contains:
- `manifest.json`: model name, pinned `model_digest`, prompt versions, `random_seed` list, configuration, `influence_model_version`, `consistency_matrix_version`, `snapshot_id`, `snapshot_content_hash`, `code_revision`, and SHA-256 hashes of all bundle files.
- `prov.json` or `ro-crate-metadata.json`: machine-readable provenance graph.
- `data/`: `scenarios.json`, `parameter_sets.json`, `validation_results.json`, `signals.json` (with `parameter_set_signals` and `scenario_signals` links), `indicators.json` (with observations and adequacy), and `hypotheses.json` (all versions).
- `ATTRIBUTION.md` and `LICENCE_SUMMARY.json`: per-source attribution and licence status. Signals from `EXCLUDED` sources are refused; sources with `full_text_allowed = false` include metadata and attribution only.

---

## 2. Verifying Bundle Integrity

Before using or reproducing a bundle, verify all SHA-256 checksums against `manifest.json`:

```bash
python main.py export verify data/exports/my_bundle
```

Verification exits with code `0` if every file matches its recorded hash, and exits with code `1` if any file is missing or modified.

---

## 3. Rebuilding Parameter Sets & Scenarios

1. Confirm the bundle passes `export verify`.
2. Pin the exact Ollama model digest listed in `manifest.json` (`model_digest`).
3. Run deterministic parameter regeneration in a clean environment using the bundle's `data/parameter_sets.json` seeds and `data/signals.json` provenance links (`rebuild_from_bundle` in `analysis/provenance_export.py`), then re-run scenario generation with `--cold` (`keep_alive=0`) and the recorded `prompt_version` and `random_seed` values.

## Verification Checklist

- Check database and Ollama health: `python main.py health`
- Verify snapshot integrity: `python main.py snapshot list`
- Verify exported PROV-JSON or RO-Crate bundle: `python main.py export verify <bundle_path>`
- Run documentation consistency checks: `python tools/check_docs.py`
