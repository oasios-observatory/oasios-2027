"""Tests for Session 19: Open provenance export (PROV-JSON, RO-Crate), licence enforcement, and rebuild."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from analysis.provenance_export import (
    ProvenanceExportGovernanceError,
    export_release_bundle,
    rebuild_from_bundle,
    verify_bundle,
)
from database.database import Database
from parameter_engine.speculative_generator import SpeculativeParameterGenerator


def _seed_release_db(
    tmp_path: Path, *, include_excluded_signal: bool = False
) -> tuple[Database, str]:
    db_path = tmp_path / "prov_export_test.db"
    db = Database(str(db_path))
    db.initialize()

    exp_id = str(uuid.uuid4())
    ps_id = str(uuid.uuid4())
    scen_id = str(uuid.uuid4())
    snap_id = "snap-exp-1"
    rel_id = "rel-exp-1"

    params = SpeculativeParameterGenerator().generate_parameters(random_seed=202)

    with db.transaction():
        db.execute(
            """
            INSERT OR IGNORE INTO source_registry (
                source_id, display_name, access_class, reviewed, review_date, reviewer,
                license, attribution, metadata_allowed, full_text_allowed
            ) VALUES
                ('src_open', 'Open ArXiv', 'OPEN', 1, '2026-12-06', 'Mike', 'CC-BY-4.0', 'Open ArXiv Attribution', 1, 1),
                ('src_restricted', 'Restricted Feed', 'CONDITIONAL', 1, '2026-12-06', 'Mike', 'Metadata-Only', 'Restricted Feed Attribution', 1, 0),
                ('src_excluded', 'Excluded Source', 'EXCLUDED', 1, '2026-12-06', 'Mike', 'Restricted-No-Redist', 'Excluded Attribution', 0, 0)
            """
        )
        db.execute(
            """
            INSERT INTO corpus_snapshots (
                id, label, signal_count, registry_state_hash, taxonomy_version,
                classifier_version, influence_model_version, schema_version, content_hash, file_path
            ) VALUES (?, 'release-snap', 2, 'rhash', 'v1', 'v1', 'v1', '1.0', 'snap_chash', 'data/snapshots/s1.json')
            """,
            (snap_id,),
        )
        db.execute(
            """
            INSERT INTO scenario_releases (
                release_id, cadence, snapshot_id, model_name, model_digest,
                influence_model_version, consistency_matrix_version, prompt_version,
                config_json, experiment_ids_json, parameter_sets_json, scenario_count, dry_run
            ) VALUES (?, 'monthly', ?, 'Gemma3:4b', 'sha256:pinned_gemma3_4b', 'inf_v1', 'cm_v1', 'v1.1',
                      '{"cold": true}', ?, ?, 1, 0)
            """,
            (rel_id, snap_id, json.dumps([exp_id]), json.dumps([ps_id])),
        )
        db.execute(
            """
            INSERT INTO experiments (id, name, generation_method, random_seed, status, snapshot_id, release_id)
            VALUES (?, 'rel-exp', 'speculative', 202, 'completed', ?, ?)
            """,
            (exp_id, snap_id, rel_id),
        )
        db.execute(
            """
            INSERT INTO parameter_sets (id, experiment_id, generation_method, parameters_json, random_seed)
            VALUES (?, ?, 'speculative', ?, 202)
            """,
            (ps_id, exp_id, json.dumps(params)),
        )
        db.execute(
            """
            INSERT INTO scenarios (
                id, experiment_id, parameter_set_id, title, summary, narrative,
                structured_data_json, generation_method, model_name, model_version,
                prompt_version, schema_version, random_seed, status
            ) VALUES (?, ?, ?, 'Release Scenario', 'Summary', 'Narrative text', '{}',
                      'speculative', 'Gemma3:4b', 'sha256:pinned_gemma3_4b', 'v1.1', '1.0', 202, 'validated')
            """,
            (scen_id, exp_id, ps_id),
        )
        db.execute(
            """
            INSERT INTO signals (
                id, title, description, source_name, source_url, signal_type,
                classification, relevance_score, classification_confidence,
                content, content_hash, review_status_at_collection, excluded
            ) VALUES
                ('sig-open-1', 'Open Paper', 'Open desc', 'src_open', 'https://open.org/1', 'weak_signal', 'ai_capability', 0.8, 0.9, 'Open full text', 'h1', 'reviewed', 0),
                ('sig-restr-1', 'Restricted Item', 'SECRET_RESTRICTED_DESC', 'src_restricted', 'https://restr.org/1', 'weak_signal', 'ai_capability', 0.7, 0.8, 'SECRET_RESTRICTED_FULLTEXT', 'h2', 'reviewed', 0)
            """
        )
        db.execute(
            "INSERT INTO scenario_signals (scenario_id, signal_id, relationship_description) VALUES (?, 'sig-open-1', 'Used')",
            (scen_id,),
        )
        db.execute(
            "INSERT INTO scenario_signals (scenario_id, signal_id, relationship_description) VALUES (?, 'sig-restr-1', 'Used')",
            (scen_id,),
        )
        if include_excluded_signal:
            db.execute(
                """
                INSERT INTO signals (
                    id, title, description, source_name, source_url, signal_type,
                    classification, relevance_score, classification_confidence,
                    content, content_hash, review_status_at_collection, excluded
                ) VALUES ('sig-excl-1', 'Excluded', 'Excl', 'src_excluded', 'https://excl.org/1', 'weak_signal', 'ai_capability', 0.5, 0.5, 'Excl', 'h3', 'excluded', 0)
                """
            )
            db.execute(
                "INSERT INTO scenario_signals (scenario_id, signal_id, relationship_description) VALUES (?, 'sig-excl-1', 'Used')",
                (scen_id,),
            )

    return db, rel_id


def test_no_restricted_full_text_appears_in_bundle(tmp_path: Path) -> None:
    db, rel_id = _seed_release_db(tmp_path)
    try:
        for fmt in ("prov", "rocrate"):
            out_dir = tmp_path / f"bundle_{fmt}"
            res = export_release_bundle(
                db, release_id=rel_id, fmt=fmt, output_dir=out_dir
            )
            assert res["format"] == fmt
            assert (out_dir / "ATTRIBUTION.md").exists()
            assert (out_dir / "LICENCE_SUMMARY.json").exists()
            assert (
                out_dir / ("prov.json" if fmt == "prov" else "ro-crate-metadata.json")
            ).exists()

            for file_path in out_dir.rglob("*"):
                if file_path.is_file():
                    txt = file_path.read_text(encoding="utf-8")
                    assert "SECRET_RESTRICTED_FULLTEXT" not in txt
                    assert "SECRET_RESTRICTED_DESC" not in txt
    finally:
        db.close()


def test_excluded_source_signals_refused(tmp_path: Path) -> None:
    db, rel_id = _seed_release_db(tmp_path, include_excluded_signal=True)
    try:
        try:
            export_release_bundle(
                db, release_id=rel_id, fmt="prov", output_dir=tmp_path / "bad_bundle"
            )
            raise AssertionError("Expected ProvenanceExportGovernanceError")
        except ProvenanceExportGovernanceError:
            pass
    finally:
        db.close()


def test_verify_fails_if_any_file_changes(tmp_path: Path) -> None:
    db, rel_id = _seed_release_db(tmp_path)
    try:
        out_dir = tmp_path / "bundle_verify"
        export_release_bundle(db, release_id=rel_id, fmt="prov", output_dir=out_dir)
        ok = verify_bundle(out_dir)
        assert ok["valid"] is True
        assert ok["errors"] == []

        # Tamper with data/scenarios.json
        scen_file = out_dir / "data" / "scenarios.json"
        scen_file.write_text(
            scen_file.read_text(encoding="utf-8") + "\n ", encoding="utf-8"
        )
        bad = verify_bundle(out_dir)
        assert bad["valid"] is False
        assert any("Hash mismatch" in e for e in bad["errors"])
    finally:
        db.close()


def test_rebuild_from_bundle_reproduces_parameter_sets(tmp_path: Path) -> None:
    db, rel_id = _seed_release_db(tmp_path)
    try:
        out_dir = tmp_path / "bundle_rebuild"
        export_release_bundle(db, release_id=rel_id, fmt="rocrate", output_dir=out_dir)
        rebuilt = rebuild_from_bundle(out_dir)
        assert rebuilt["rebuilt_ok"] is True
        assert rebuilt["checked_parameter_sets"] == 1
        assert rebuilt["mismatches"] == []
        assert rebuilt["model_digest"] == "sha256:pinned_gemma3_4b"
        assert rebuilt["snapshot_id"] == "snap-exp-1"
    finally:
        db.close()


def test_no_banned_terms_in_provenance_export_modules() -> None:
    banned = re.compile(r"\b(forecast\w*|predict\w*|validated)\b", re.IGNORECASE)
    for cf in (
        "analysis/provenance_export.py",
        "database/repositories/provenance_export_repository.py",
        "docs/REPRODUCING.md",
    ):
        text = Path(cf).read_text(encoding="utf-8")
        assert not banned.search(text), f"Banned term found in {cf}"
