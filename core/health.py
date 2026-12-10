"""System health diagnostics, stale-run detection, and database backup helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from core.resource_manager import ResourceManager
from interface import open_services


def _parse_utc_iso(raw: Optional[str]) -> Optional[Any]:
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _find_stale_running_experiments(
    ctx: Any,
    *,
    stale_hours: float = 24.0,
) -> list[dict[str, Any]]:
    running = ctx.experiments.get_by_status("running")
    if not running:
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(hours=float(stale_hours))
    stale: list[dict[str, Any]] = []
    for exp in running:
        exp_id = str(exp.get("id") or "")
        latest_cp: Optional[str] = None
        try:
            row = ctx.database.fetchone(
                "SELECT MAX(updated_at) AS latest_cp FROM run_checkpoints WHERE experiment_id = ?",
                (exp_id,),
            )
            if row is not None:
                latest_cp = row["latest_cp"]
        except Exception:
            latest_cp = None

        last_activity = (
            latest_cp
            or exp.get("started_at")
            or exp.get("updated_at")
            or exp.get("created_at")
        )
        last_dt = _parse_utc_iso(last_activity)
        if last_dt is None or last_dt < cutoff:
            stale.append(
                {
                    "id": exp_id,
                    "name": exp.get("name"),
                    "status": exp.get("status"),
                    "created_at": exp.get("created_at"),
                    "last_checkpoint_at": latest_cp,
                    "last_activity_at": last_activity,
                    "suggested_command": f"python main.py mark-abandoned {exp_id}",
                }
            )
    return stale


def _cmd_health(
    db_path: Optional[str],
    check_ollama: bool,
    stale_hours: float = 24.0,
) -> dict[str, Any]:
    ctx = open_services(db_path=db_path, with_ollama=check_ollama)
    try:
        snap = ResourceManager().snapshot("health")
        ollama_status: dict[str, Any] = {
            "checked": check_ollama,
            "model": ctx.config.get("ollama.model", "Gemma3:4b"),
        }
        if check_ollama and ctx.ollama_client is not None:
            try:
                ctx.ollama_client.require_connection()
                ollama_status["connected"] = True
            except Exception as exc:
                ollama_status["connected"] = False
                ollama_status["error"] = str(exc)

        stale_running = _find_stale_running_experiments(ctx, stale_hours=stale_hours)

        return {
            "status": "ok",
            "database": {
                "path": str(ctx.db_path),
                "experiments": ctx.experiments.count(),
                "parameter_sets": ctx.parameters.count(),
                "scenarios": ctx.scenarios.count(),
                "scenarios_validated": ctx.scenarios.count(status="validated"),
                "signals": ctx.signals.count(),
                "evolution_generations": ctx.evolution.count_generations(),
            },
            "stale_running_experiments": stale_running,
            "resource_telemetry": {
                "process_rss_mb": snap.process_rss_mb,
                "system_available_mb": snap.system_available_mb,
                "load_avg_1m": snap.load_avg_1m,
            },
            "ollama": ollama_status,
        }
    finally:
        ctx.close()


def _cmd_mark_abandoned(
    experiment_id: str,
    db_path: Optional[str],
    assume_yes: bool = False,
) -> tuple[int, dict[str, Any]]:
    ctx = open_services(db_path=db_path, with_ollama=False)
    try:
        exp = ctx.experiments.get_by_id(experiment_id)
        if exp is None:
            return 1, {
                "status": "error",
                "error": f"Experiment not found: {experiment_id}",
            }
        if exp.get("status") != "running":
            return 1, {
                "status": "error",
                "error": (
                    f"Experiment {experiment_id} has status {exp.get('status')!r}, "
                    "not 'running'."
                ),
            }
        if not assume_yes:
            try:
                ans = input(
                    f"Mark running experiment {experiment_id} ({exp.get('name')}) "
                    "as abandoned (status='cancelled')? [y/N]: "
                )
            except (EOFError, KeyboardInterrupt):
                ans = ""
            if ans.strip().lower() not in {"y", "yes"}:
                return 1, {
                    "status": "aborted",
                    "experiment_id": experiment_id,
                    "experiment_status": "running",
                }
        ctx.experiments.update_status(experiment_id, "cancelled")
        return 0, {
            "status": "ok",
            "experiment_id": experiment_id,
            "previous_status": "running",
            "new_status": "cancelled",
        }
    finally:
        ctx.close()


def _resolve_db_path(db_path: Optional[str]) -> Path:
    if db_path:
        return Path(db_path)
    from core.config_manager import ConfigManager

    cfg = ConfigManager()
    return Path(str(cfg.get("database.path", "data/oasios.db")))


def _list_db_backups(db_file: Path) -> list[Path]:
    pattern = f"{db_file.name}.bak-*"
    candidates = [p for p in db_file.parent.glob(pattern) if p.is_file()]
    candidates.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return candidates


def _cmd_backup(db_path: Optional[str]) -> tuple[int, dict[str, Any]]:
    import sqlite3

    db_file = _resolve_db_path(db_path)
    if not db_file.exists():
        return 1, {"status": "error", "error": f"Database not found: {db_file}"}

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bak_path = db_file.with_name(f"{db_file.name}.bak-{ts}")
    idx = 1
    while bak_path.exists():
        bak_path = db_file.with_name(f"{db_file.name}.bak-{ts}-{idx}")
        idx += 1

    src_conn = sqlite3.connect(str(db_file))
    dst_conn = sqlite3.connect(str(bak_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return 0, {
        "status": "ok",
        "database": str(db_file),
        "backup_path": str(bak_path),
        "size_bytes": bak_path.stat().st_size,
    }


def _cmd_backups(
    db_path: Optional[str],
    *,
    prune: bool = False,
    keep: Optional[int] = None,
    assume_yes: bool = False,
) -> tuple[int, dict[str, Any]]:
    db_file = _resolve_db_path(db_path)
    backups = _list_db_backups(db_file) if db_file.parent.exists() else []

    if not prune:
        return 0, {
            "database": str(db_file),
            "count": len(backups),
            "backups": [
                {
                    "path": str(b),
                    "name": b.name,
                    "size_bytes": b.stat().st_size,
                }
                for b in backups
            ],
        }

    if keep is None or keep < 0:
        return 1, {
            "status": "error",
            "error": "--prune requires --keep N with N >= 0.",
        }

    to_keep = backups[:keep]
    to_delete = backups[keep:]
    if not to_delete:
        return 0, {
            "status": "ok",
            "database": str(db_file),
            "kept": [str(b) for b in to_keep],
            "deleted": [],
            "message": "Nothing to prune.",
        }

    print("Backups scheduled for deletion:")
    for b in to_delete:
        print(f"  - {b} ({b.stat().st_size} bytes)")

    if not assume_yes:
        try:
            ans = input(f"Delete {len(to_delete)} backup file(s)? [y/N]: ")
        except (EOFError, KeyboardInterrupt):
            ans = ""
        if ans.strip().lower() not in {"y", "yes"}:
            return 1, {
                "status": "aborted",
                "database": str(db_file),
                "would_delete": [str(b) for b in to_delete],
                "deleted": [],
            }

    deleted: list[str] = []
    for b in to_delete:
        b.unlink()
        deleted.append(str(b))

    return 0, {
        "status": "ok",
        "database": str(db_file),
        "kept": [str(b) for b in to_keep],
        "deleted": deleted,
    }


check_system_health = _cmd_health
