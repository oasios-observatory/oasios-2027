"""Open Provenance Exporter (W3C PROV-JSON & RO-Crate), Verification, and Clean Rebuild."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from database.database import Database
from database.repositories.provenance_export_repository import (
    ProvenanceExportRepository,
)
from parameter_engine.evidence_generator import EvidenceParameterGenerator
from parameter_engine.speculative_generator import SpeculativeParameterGenerator

VALID_EXPORT_FORMATS = frozenset({"prov", "rocrate"})


class ProvenanceExportGovernanceError(PermissionError):
    """Raised when an export includes signals from an EXCLUDED source."""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_revision() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _enforce_signal_licences(
    signals: list[dict[str, Any]],
    source_registry: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Refuse EXCLUDED sources and strip full text where full_text_allowed == 0.
    Returns (sanitized_signals, licence_summary_list).
    """
    exported_signals: list[dict[str, Any]] = []
    used_sources: dict[str, dict[str, Any]] = {}

    for sig in signals:
        src = str(sig.get("source_name") or "").strip().lower()
        reg = source_registry.get(src)
        if reg is not None and str(reg.get("access_class") or "").upper() == "EXCLUDED":
            raise ProvenanceExportGovernanceError(
                f"Cannot export signal {sig.get('id')!r}: source {src!r} is EXCLUDED."
            )

        ft_allowed = bool(reg.get("full_text_allowed")) if reg else False
        attribution = str(reg.get("attribution") or src) if reg else src
        if reg is not None:
            used_sources[src] = {
                "source_id": src,
                "display_name": reg.get("display_name"),
                "access_class": reg.get("access_class"),
                "license": reg.get("license"),
                "attribution": attribution,
                "terms_url": reg.get("terms_url"),
                "metadata_allowed": bool(reg.get("metadata_allowed")),
                "full_text_allowed": ft_allowed,
            }

        exported_signals.append(
            {
                "id": sig.get("id"),
                "title": sig.get("title"),
                "description": sig.get("description") if ft_allowed else None,
                "content": sig.get("content") if ft_allowed else None,
                "full_text_allowed": ft_allowed,
                "full_text_redacted": not ft_allowed,
                "attribution": attribution,
                "source_name": src,
                "source_url": sig.get("source_url"),
                "publication_date": sig.get("publication_date"),
                "classification": sig.get("classification"),
                "relevance_score": sig.get("relevance_score"),
                "content_hash": sig.get("content_hash"),
                "metadata_json": sig.get("metadata_json") if ft_allowed else "{}",
            }
        )

    licence_summary = sorted(used_sources.values(), key=lambda x: str(x["source_id"]))
    return exported_signals, licence_summary


def _build_attribution_md(licence_summary: list[dict[str, Any]]) -> str:
    lines = [
        "# OASIOS Bundle Source Attribution & Licences",
        "",
        "Only sources permitted by `source_registry` are included. Restricted sources (`full_text_allowed = false`) contain metadata and attribution only.",
        "",
    ]
    if not licence_summary:
        lines.append("No external signal sources were linked to this release.")
    else:
        for src in licence_summary:
            lines.append(
                f"- **{src.get('display_name') or src['source_id']}** (`{src['source_id']}`): "
                f"access=`{src.get('access_class')}`, license=`{src.get('license')}`, "
                f"full_text_allowed=`{src.get('full_text_allowed')}` — {src.get('attribution')}"
            )
    return "\n".join(lines) + "\n"


def export_release_bundle(
    db: Database,
    *,
    release_id: str,
    fmt: str = "prov",
    output_dir: Optional[Path | str] = None,
) -> dict[str, Any]:
    """Export a release into a self-contained, verifiable PROV-JSON or RO-Crate bundle."""
    clean_fmt = str(fmt or "prov").strip().lower()
    if clean_fmt not in VALID_EXPORT_FORMATS:
        raise ValueError(
            f"Unsupported export format {fmt!r}; expected 'prov' or 'rocrate'."
        )

    repo = ProvenanceExportRepository(db)
    inputs = repo.load_release_bundle_inputs(release_id)
    release = inputs["release"]
    snapshot = inputs["snapshot"]

    exported_signals, licence_summary = _enforce_signal_licences(
        inputs["signals"], inputs["source_registry"]
    )

    bundle_path = (
        Path(output_dir)
        if output_dir is not None
        else Path("data") / "exports" / f"release_{release_id}_{clean_fmt}"
    )
    data_dir = bundle_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    payload_files: dict[str, bytes] = {
        "data/scenarios.json": json.dumps(
            inputs["scenarios"], indent=2, sort_keys=True, default=str
        ).encode("utf-8"),
        "data/parameter_sets.json": json.dumps(
            inputs["parameter_sets"], indent=2, sort_keys=True, default=str
        ).encode("utf-8"),
        "data/validation_results.json": json.dumps(
            inputs["validation_results"], indent=2, sort_keys=True, default=str
        ).encode("utf-8"),
        "data/signals.json": json.dumps(
            {
                "signals": exported_signals,
                "parameter_set_signals": inputs["parameter_set_signals"],
                "scenario_signals": inputs["scenario_signals"],
            },
            indent=2,
            sort_keys=True,
            default=str,
        ).encode("utf-8"),
        "data/indicators.json": json.dumps(
            {
                "indicators": inputs["indicators"],
                "observations": inputs["indicator_observations"],
                "adequacy": inputs["indicator_adequacy"],
            },
            indent=2,
            sort_keys=True,
            default=str,
        ).encode("utf-8"),
        "data/hypotheses.json": json.dumps(
            {
                "hypotheses": inputs["hypotheses"],
                "hypothesis_links": inputs["hypothesis_links"],
            },
            indent=2,
            sort_keys=True,
            default=str,
        ).encode("utf-8"),
        "LICENCE_SUMMARY.json": json.dumps(
            licence_summary, indent=2, sort_keys=True
        ).encode("utf-8"),
        "ATTRIBUTION.md": _build_attribution_md(licence_summary).encode("utf-8"),
    }

    if clean_fmt == "prov":
        prov_doc = {
            "prefix": {"oasios": "https://oasios.local/prov/"},
            "entity": {
                f"oasios:snapshot/{release['snapshot_id']}": {
                    "oasios:content_hash": (
                        snapshot.get("content_hash") if snapshot else None
                    )
                },
                f"oasios:release/{release_id}": {
                    "oasios:model_digest": release.get("model_digest"),
                    "oasios:influence_model_version": release.get(
                        "influence_model_version"
                    ),
                    "oasios:consistency_matrix_version": release.get(
                        "consistency_matrix_version"
                    ),
                },
            },
            "activity": {
                f"oasios:run/{release_id}": {
                    "prov:startTime": release.get("created_at"),
                    "oasios:prompt_version": release.get("prompt_version"),
                }
            },
            "used": {
                "_:u1": {
                    "prov:activity": f"oasios:run/{release_id}",
                    "prov:entity": f"oasios:snapshot/{release['snapshot_id']}",
                }
            },
            "wasGeneratedBy": {
                "_:g1": {
                    "prov:entity": f"oasios:release/{release_id}",
                    "prov:activity": f"oasios:run/{release_id}",
                }
            },
        }
        payload_files["prov.json"] = json.dumps(
            prov_doc, indent=2, sort_keys=True
        ).encode("utf-8")
    else:
        rocrate_doc = {
            "@context": "https://w3id.org/ro/crate/1.1/context",
            "@graph": [
                {
                    "@id": "ro-crate-metadata.json",
                    "@type": "CreativeWork",
                    "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
                    "about": {"@id": "./"},
                },
                {
                    "@id": "./",
                    "@type": "Dataset",
                    "name": f"OASIOS Release {release_id}",
                    "datePublished": release.get("created_at"),
                    "hasPart": [{"@id": k} for k in sorted(payload_files.keys())],
                },
            ],
        }
        payload_files["ro-crate-metadata.json"] = json.dumps(
            rocrate_doc, indent=2, sort_keys=True
        ).encode("utf-8")

    file_hashes: dict[str, str] = {}
    for rel_path, content_bytes in sorted(payload_files.items()):
        target = bundle_path / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content_bytes)
        file_hashes[rel_path] = _sha256_bytes(content_bytes)

    seeds = sorted(
        {
            int(ps["random_seed"])
            for ps in inputs["parameter_sets"]
            if ps.get("random_seed") is not None
        }
        | {
            int(sc["random_seed"])
            for sc in inputs["scenarios"]
            if sc.get("random_seed") is not None
        }
    )
    prompt_versions = sorted(
        {str(release.get("prompt_version") or "")}
        | {
            str(sc.get("prompt_version") or "")
            for sc in inputs["scenarios"]
            if sc.get("prompt_version")
        }
    )

    manifest = {
        "bundle_version": "1.0",
        "format": clean_fmt,
        "release_id": release_id,
        "exported_at": _utc_now_iso(),
        "model_name": release.get("model_name"),
        "model_digest": release.get("model_digest"),
        "prompt_versions": [p for p in prompt_versions if p],
        "seeds": seeds,
        "configuration": release.get("config") or {},
        "influence_model_version": release.get("influence_model_version"),
        "consistency_matrix_version": release.get("consistency_matrix_version"),
        "snapshot_id": release.get("snapshot_id"),
        "snapshot_content_hash": snapshot.get("content_hash") if snapshot else None,
        "schema_versions": sorted(
            {str(ps.get("schema_version") or "1.0") for ps in inputs["parameter_sets"]}
            | {str(sc.get("schema_version") or "1.0") for sc in inputs["scenarios"]}
        ),
        "multi_asi_blocks": [
            {
                "parameter_set_id": ps.get("id"),
                "schema_version": ps.get("schema_version") or "1.0",
                "multi_asi": (
                    json.loads(ps["multi_asi_json"])
                    if ps.get("multi_asi_json")
                    else json.loads(ps.get("parameters_json") or "{}").get("multi_asi")
                ),
            }
            for ps in inputs["parameter_sets"]
        ],
        "multi_asi_exploration_summary": {
            "schema_versions_count": len(
                {
                    str(ps.get("schema_version") or "1.0")
                    for ps in inputs["parameter_sets"]
                }
            ),
            "specified_multi_asi_count": sum(
                1
                for ps in inputs["parameter_sets"]
                if (
                    json.loads(ps["multi_asi_json"])
                    if ps.get("multi_asi_json")
                    else json.loads(ps.get("parameters_json") or "{}").get("multi_asi")
                    or {}
                ).get("number_of_asis")
                in ("one", "two_to_three", "many")
            ),
        },
        "code_revision": _git_revision(),
        "files": file_hashes,
    }
    manifest_path = bundle_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )

    return {
        "bundle_dir": str(bundle_path),
        "format": clean_fmt,
        "release_id": release_id,
        "file_count": len(file_hashes),
        "manifest": manifest,
    }


def verify_bundle(bundle_dir: Path | str) -> dict[str, Any]:
    """Verify manifest structure, required files, and SHA-256 hashes of every file."""
    bdir = Path(bundle_dir)
    errors: list[str] = []
    manifest_path = bdir / "manifest.json"
    if not manifest_path.exists():
        return {
            "valid": False,
            "bundle_dir": str(bdir),
            "checked_files": 0,
            "errors": ["Missing manifest.json"],
        }

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "valid": False,
            "bundle_dir": str(bdir),
            "checked_files": 0,
            "errors": [f"Invalid manifest.json: {exc}"],
        }

    fmt = str(manifest.get("format") or "")
    if fmt not in VALID_EXPORT_FORMATS:
        errors.append(f"Invalid format in manifest: {fmt!r}")

    files_map = manifest.get("files") or {}
    expected_fmt_file = "prov.json" if fmt == "prov" else "ro-crate-metadata.json"
    for req in ("ATTRIBUTION.md", "LICENCE_SUMMARY.json", expected_fmt_file):
        if req not in files_map:
            errors.append(f"Required file missing from manifest: {req}")

    checked = 0
    for rel_path, expected_hash in sorted(files_map.items()):
        fpath = bdir / rel_path
        if not fpath.exists():
            errors.append(f"Missing bundle file: {rel_path}")
            continue
        actual_hash = _sha256_bytes(fpath.read_bytes())
        checked += 1
        if actual_hash != expected_hash:
            errors.append(
                f"Hash mismatch for {rel_path}: expected {expected_hash}, got {actual_hash}"
            )

    return {
        "valid": len(errors) == 0,
        "bundle_dir": str(bdir),
        "format": fmt,
        "release_id": manifest.get("release_id"),
        "checked_files": checked,
        "errors": errors,
    }


def rebuild_from_bundle(bundle_dir: Path | str) -> dict[str, Any]:
    """
    Verify a provenance bundle and deterministically rebuild parameter sets
    from the bundle's seeds and signals, comparing against exported parameter_sets.json.
    """
    ver = verify_bundle(bundle_dir)
    if not ver["valid"]:
        raise ValueError(f"Bundle verification failed: {ver['errors']}")

    bdir = Path(bundle_dir)
    manifest = json.loads((bdir / "manifest.json").read_text(encoding="utf-8"))
    param_sets = json.loads(
        (bdir / "data" / "parameter_sets.json").read_text(encoding="utf-8")
    )
    sig_payload = json.loads(
        (bdir / "data" / "signals.json").read_text(encoding="utf-8")
    )
    signals_by_id = {str(s["id"]): s for s in (sig_payload.get("signals") or [])}
    pss_rows = sig_payload.get("parameter_set_signals") or []

    pss_by_ps: dict[str, list[dict[str, Any]]] = {}
    for link in pss_rows:
        ps_id = str(link["parameter_set_id"])
        sig = signals_by_id.get(str(link["signal_id"]))
        if sig is not None:
            pss_by_ps.setdefault(ps_id, []).append(sig)

    spec_gen = SpeculativeParameterGenerator()
    ev_gen = EvidenceParameterGenerator()
    mismatches: list[dict[str, Any]] = []
    checked = 0

    for ps in param_sets:
        ps_id = str(ps["id"])
        method = str(ps.get("generation_method") or "")
        seed = ps.get("random_seed")
        if seed is None or method not in ("speculative", "evidence_based"):
            continue
        checked += 1
        orig = json.loads(ps.get("parameters_json") or "{}")
        if method == "speculative":
            rebuilt = spec_gen.generate_parameters(random_seed=int(seed))
        else:
            linked_sigs = pss_by_ps.get(ps_id, [])
            rebuilt = ev_gen.generate_parameters(
                signals=linked_sigs, random_seed=int(seed)
            )
        if rebuilt != orig:
            mismatches.append(
                {
                    "parameter_set_id": ps_id,
                    "method": method,
                    "seed": seed,
                }
            )

    return {
        "rebuilt_ok": len(mismatches) == 0,
        "checked_parameter_sets": checked,
        "mismatches": mismatches,
        "model_digest": manifest.get("model_digest"),
        "snapshot_id": manifest.get("snapshot_id"),
        "influence_model_version": manifest.get("influence_model_version"),
    }
