"""Repository for immutable corpus snapshots and snapshot-backed signal reads."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from database.database import Database
from signal_intelligence.connectors.source_registry import SourceRegistry


class SnapshotIntegrityError(RuntimeError):
    """Raised when a snapshot archive is missing or fails SHA-256 verification."""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class SnapshotSignalRepository:
    """Read-only SignalRepository view backed by an immutable corpus snapshot."""

    def __init__(self, signals: Sequence[dict[str, Any]]) -> None:
        self._signals: list[dict[str, Any]] = [dict(s) for s in signals]
        self._by_id: dict[str, dict[str, Any]] = {
            str(s["id"]): s for s in self._signals if "id" in s
        }

    def _filtered(
        self,
        *,
        include_excluded: bool = False,
        reviewed_only: bool = False,
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for s in self._signals:
            if not include_excluded and int(s.get("excluded") or 0) != 0:
                continue
            if (
                reviewed_only
                and str(s.get("review_status_at_collection") or "") != "reviewed"
            ):
                continue
            out.append(dict(s))
        out.sort(
            key=lambda r: (str(r.get("created_at") or ""), str(r.get("id") or "")),
            reverse=True,
        )
        return out

    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
        include_excluded: bool = False,
        reviewed_only: bool = False,
    ) -> list[dict[str, Any]]:
        rows = self._filtered(
            include_excluded=include_excluded, reviewed_only=reviewed_only
        )
        if offset:
            rows = rows[offset:]
        if limit is not None:
            rows = rows[:limit]
        return rows

    def count(
        self,
        classification: Optional[str] = None,
        signal_type: Optional[str] = None,
        source_name: Optional[str] = None,
        include_excluded: bool = False,
        reviewed_only: bool = False,
    ) -> int:
        rows = self._filtered(
            include_excluded=include_excluded, reviewed_only=reviewed_only
        )
        if classification is not None:
            rows = [r for r in rows if r.get("classification") == classification]
        if signal_type is not None:
            rows = [r for r in rows if r.get("signal_type") == signal_type]
        if source_name is not None:
            rows = [r for r in rows if r.get("source_name") == source_name]
        return len(rows)

    def get_by_id(self, signal_id: str) -> Optional[dict[str, Any]]:
        row = self._by_id.get(str(signal_id))
        return dict(row) if row is not None else None

    def get_by_classification(
        self, classification: str, include_excluded: bool = False
    ) -> list[dict[str, Any]]:
        return [
            r
            for r in self._filtered(include_excluded=include_excluded)
            if r.get("classification") == classification
        ]

    def get_by_type(
        self, signal_type: str, include_excluded: bool = False
    ) -> list[dict[str, Any]]:
        return [
            r
            for r in self._filtered(include_excluded=include_excluded)
            if r.get("signal_type") == signal_type
        ]

    def get_by_source(
        self, source_name: str, include_excluded: bool = False
    ) -> list[dict[str, Any]]:
        return [
            r
            for r in self._filtered(include_excluded=include_excluded)
            if r.get("source_name") == source_name
        ]

    def search(
        self, query: str, include_excluded: bool = False
    ) -> list[dict[str, Any]]:
        q = str(query or "").strip().lower()
        return [
            r
            for r in self._filtered(include_excluded=include_excluded)
            if q in str(r.get("title") or "").lower()
            or q in str(r.get("description") or "").lower()
        ]


class SnapshotRepository:
    """SQLite and filesystem repository for immutable OASIOS corpus snapshots."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def _load_registry_rows(self) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM source_registry ORDER BY source_id ASC"
        )
        if rows:
            return [dict(r) for r in rows]
        reg = SourceRegistry()
        out: list[dict[str, Any]] = []
        for sid, entry in sorted(reg.all_entries().items()):
            out.append(
                {
                    "source_id": sid,
                    "access_class": entry.access_class,
                    "reviewed": 1 if entry.reviewed else 0,
                    "review_date": entry.review_date,
                    "reviewer": entry.reviewer,
                    "metadata_allowed": 1 if entry.metadata_allowed else 0,
                    "full_text_allowed": 1 if entry.full_text_allowed else 0,
                    "rate_limit_seconds": entry.rate_limit_seconds,
                    "notes": entry.notes,
                }
            )
        return out

    @staticmethod
    def _strip_disallowed_full_text(
        signal_row: dict[str, Any],
        full_text_map: dict[str, bool],
    ) -> dict[str, Any]:
        sig = dict(signal_row)
        src = str(sig.get("source_name") or "").strip().lower()
        allowed = bool(full_text_map.get(src, False))

        meta = (
            json.loads(sig.get("metadata_json") or "{}")
            if "metadata_json" in sig
            else dict(sig.get("metadata") or {})
        )
        if not allowed:
            sig["content"] = None
            for key in ("full_text", "raw_text", "body_text"):
                meta.pop(key, None)
        sig["metadata"] = meta
        sig.pop("metadata_json", None)
        return sig

    def create_snapshot(
        self,
        *,
        label: Optional[str] = None,
        snapshots_dir: str | Path = Path("data/snapshots"),
        taxonomy_version: str = "1.0",
        classifier_version: str = "1.0",
        influence_model_version: str = "influence-v1.0",
    ) -> dict[str, Any]:
        """Freeze current signals and registry state into an immutable gzipped JSONL snapshot."""
        snap_id = str(uuid.uuid4())
        created_at = _utc_now_iso()
        out_dir = Path(snapshots_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        gz_path = out_dir / f"{snap_id}.jsonl.gz"
        manifest_path = out_dir / f"{snap_id}.manifest.json"

        registry_rows = self._load_registry_rows()
        full_text_map = {
            str(r["source_id"])
            .strip()
            .lower(): bool(int(r.get("full_text_allowed") or 0))
            for r in registry_rows
        }
        registry_state_hash = _sha256_bytes(
            json.dumps(
                registry_rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")
        )

        mig_row = self.database.fetchone(
            "SELECT MAX(version) AS max_ver FROM schema_migrations"
        )
        schema_version = (
            str(mig_row["max_ver"])
            if mig_row and mig_row["max_ver"] is not None
            else "0"
        )

        raw_signals = self.database.fetchall(
            "SELECT * FROM signals WHERE COALESCE(excluded, 0) = 0 ORDER BY id ASC"
        )
        clean_signals = [
            self._strip_disallowed_full_text(dict(r), full_text_map)
            for r in raw_signals
        ]

        manifest = {
            "record_type": "manifest",
            "snapshot_id": snap_id,
            "created_at": created_at,
            "label": label,
            "signal_count": len(clean_signals),
            "registry_state_hash": registry_state_hash,
            "taxonomy_version": taxonomy_version,
            "classifier_version": classifier_version,
            "influence_model_version": influence_model_version,
            "schema_version": schema_version,
        }

        with open(gz_path, "wb") as raw_fh:
            with gzip.GzipFile(fileobj=raw_fh, mode="wb", mtime=0) as gz:
                gz.write(
                    (
                        json.dumps(
                            manifest,
                            sort_keys=True,
                            separators=(",", ":"),
                            ensure_ascii=False,
                        )
                        + "\n"
                    ).encode("utf-8")
                )
                for reg_row in registry_rows:
                    rec = {"record_type": "registry", **reg_row}
                    gz.write(
                        (
                            json.dumps(
                                rec,
                                sort_keys=True,
                                separators=(",", ":"),
                                ensure_ascii=False,
                            )
                            + "\n"
                        ).encode("utf-8")
                    )
                for sig_row in clean_signals:
                    rec = {"record_type": "signal", **sig_row}
                    gz.write(
                        (
                            json.dumps(
                                rec,
                                sort_keys=True,
                                separators=(",", ":"),
                                ensure_ascii=False,
                            )
                            + "\n"
                        ).encode("utf-8")
                    )

        content_hash = _sha256_bytes(gz_path.read_bytes())
        manifest_out = {
            **manifest,
            "content_hash": content_hash,
            "file_path": str(gz_path),
        }
        manifest_path.write_text(
            json.dumps(manifest_out, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO corpus_snapshots (
                    id, created_at, label, signal_count, registry_state_hash,
                    taxonomy_version, classifier_version, influence_model_version,
                    schema_version, content_hash, file_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap_id,
                    created_at,
                    label,
                    len(clean_signals),
                    registry_state_hash,
                    taxonomy_version,
                    classifier_version,
                    influence_model_version,
                    schema_version,
                    content_hash,
                    str(gz_path),
                ),
            )
        row = self.get_snapshot(snap_id)
        assert row is not None
        return row

    def get_snapshot(self, snapshot_id: str) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM corpus_snapshots WHERE id = ?", (snapshot_id,)
        )
        return dict(row) if row is not None else None

    def get_latest_snapshot(self) -> Optional[dict[str, Any]]:
        row = self.database.fetchone(
            "SELECT * FROM corpus_snapshots ORDER BY created_at DESC LIMIT 1"
        )
        return dict(row) if row is not None else None

    def list_snapshots(self) -> list[dict[str, Any]]:
        rows = self.database.fetchall(
            "SELECT * FROM corpus_snapshots ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]

    def verify_snapshot(
        self, snapshot_id: str, *, raise_on_error: bool = False
    ) -> dict[str, Any]:
        snap = self.get_snapshot(snapshot_id)
        if snap is None:
            if raise_on_error:
                raise SnapshotIntegrityError(f"Unknown snapshot_id: {snapshot_id!r}")
            return {
                "snapshot_id": snapshot_id,
                "valid": False,
                "reason": "snapshot_not_found",
            }

        fpath = Path(str(snap["file_path"]))
        if not fpath.exists():
            if raise_on_error:
                raise SnapshotIntegrityError(f"Snapshot file missing: {fpath}")
            return {
                "snapshot_id": snapshot_id,
                "valid": False,
                "reason": "file_missing",
                "file_path": str(fpath),
            }

        actual_hash = _sha256_bytes(fpath.read_bytes())
        expected_hash = str(snap["content_hash"])
        valid = actual_hash == expected_hash
        if not valid and raise_on_error:
            raise SnapshotIntegrityError(
                f"Snapshot {snapshot_id} failed hash verification: expected {expected_hash}, got {actual_hash}."
            )
        return {
            "snapshot_id": snapshot_id,
            "valid": valid,
            "expected_hash": expected_hash,
            "actual_hash": actual_hash,
            "file_path": str(fpath),
        }

    def export_snapshot(self, snapshot_id: str, dest_path: str | Path) -> Path:
        self.verify_snapshot(snapshot_id, raise_on_error=True)
        snap = self.get_snapshot(snapshot_id)
        assert snap is not None
        src = Path(str(snap["file_path"]))
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if str(dest).endswith(".jsonl"):
            with gzip.open(src, "rb") as gz_in:
                dest.write_bytes(gz_in.read())
        else:
            shutil.copy2(src, dest)
        return dest

    def load_snapshot_payload(self, snapshot_id: str) -> dict[str, Any]:
        self.verify_snapshot(snapshot_id, raise_on_error=True)
        snap = self.get_snapshot(snapshot_id)
        assert snap is not None
        src = Path(str(snap["file_path"]))
        manifest: Optional[dict[str, Any]] = None
        registry: list[dict[str, Any]] = []
        signals: list[dict[str, Any]] = []
        with gzip.open(src, "rt", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rec = json.loads(line)
                rtype = rec.pop("record_type", None)
                if rtype == "manifest":
                    manifest = rec
                elif rtype == "registry":
                    registry.append(rec)
                elif rtype == "signal":
                    signals.append(rec)
        return {
            "snapshot": snap,
            "manifest": manifest,
            "registry": registry,
            "signals": signals,
        }

    def _report_runs_has_delta_cols(self) -> bool:
        rows = self.database.fetchall("PRAGMA table_info(report_runs)")
        cols = {str(r["name"]) for r in rows}
        return {"scope", "summary_json", "findings_json"}.issubset(cols)

    def record_report_run(
        self,
        *,
        snapshot_id: Optional[str],
        report_type: str,
        output_path: str | Path,
        sections: Sequence[str],
        scope: str = "reviewed_only",
        summary: Optional[dict[str, Any]] = None,
        findings: Optional[Sequence[Any]] = None,
    ) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        has_delta = self._report_runs_has_delta_cols()
        with self.database.transaction():
            if has_delta:
                self.database.execute(
                    """
                    INSERT INTO report_runs (
                        id, snapshot_id, report_type, output_path, sections_json,
                        scope, summary_json, findings_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rid,
                        snapshot_id,
                        report_type,
                        str(output_path),
                        json.dumps(list(sections)),
                        scope,
                        json.dumps(summary or {}, default=str),
                        json.dumps(list(findings or []), default=str),
                    ),
                )
            else:
                self.database.execute(
                    """
                    INSERT INTO report_runs (id, snapshot_id, report_type, output_path, sections_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        rid,
                        snapshot_id,
                        report_type,
                        str(output_path),
                        json.dumps(list(sections)),
                    ),
                )
        row = self.database.fetchone("SELECT * FROM report_runs WHERE id = ?", (rid,))
        return dict(row) if row is not None else {"id": rid}

    def list_report_runs(
        self,
        *,
        report_type: Optional[str] = None,
        scope: Optional[str] = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        has_delta = self._report_runs_has_delta_cols()
        clauses: list[str] = []
        params: list[Any] = []
        if report_type:
            clauses.append("report_type = ?")
            params.append(report_type)
        if scope and has_delta:
            clauses.append("scope = ?")
            params.append(scope)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.database.fetchall(
            f"SELECT * FROM report_runs {where} ORDER BY created_at DESC LIMIT ?",
            (*params, int(limit)),
        )
        return [dict(r) for r in rows]

    def get_previous_report_run(
        self,
        *,
        report_type: str,
        scope: str = "reviewed_only",
    ) -> Optional[dict[str, Any]]:
        runs = self.list_report_runs(report_type=report_type, scope=scope, limit=1)
        return runs[0] if runs else None

    def record_analysis_run(
        self,
        *,
        snapshot_id: Optional[str],
        summary: dict[str, Any],
    ) -> dict[str, Any]:
        aid = str(uuid.uuid4())
        with self.database.transaction():
            self.database.execute(
                """
                INSERT INTO analysis_runs (id, snapshot_id, summary_json)
                VALUES (?, ?, ?)
                """,
                (aid, snapshot_id, json.dumps(summary, default=str)),
            )
        row = self.database.fetchone("SELECT * FROM analysis_runs WHERE id = ?", (aid,))
        return dict(row) if row is not None else {"id": aid}
