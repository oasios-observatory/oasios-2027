"""OS scheduler (Linux cron / systemd --user) helpers for unattended OASIOS collection."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Optional

CRON_MARKER = "# OASIOS-SCHEDULED-COLLECT"
SERVICE_NAME = "oasios-collect.service"
TIMER_NAME = "oasios-collect.timer"

_WEEKDAYS_CRON = {
    "Sunday": 0,
    "Monday": 1,
    "Tuesday": 2,
    "Wednesday": 3,
    "Thursday": 4,
    "Friday": 5,
    "Saturday": 6,
}

_WEEKDAYS_SYSTEMD = {
    "Sunday": "Sun",
    "Monday": "Mon",
    "Tuesday": "Tue",
    "Wednesday": "Wed",
    "Thursday": "Thu",
    "Friday": "Fri",
    "Saturday": "Sat",
}

CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


def _default_runner(
    cmd: list[str], *, input_text: Optional[str] = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
    )


def build_cron_line(
    *,
    repo_root: Path,
    python_exe: Optional[str] = None,
    cadence: str = "weekly",
    weekday: str = "Sunday",
    hour: int = 3,
    minute: int = 0,
) -> str:
    """Build a crontab line for `python main.py collect --all-reviewed`."""
    py = python_exe or sys.executable
    root = repo_root.resolve()
    log_path = root / "logs" / "scheduled_collect.log"
    dow = "*" if cadence == "daily" else str(_WEEKDAYS_CRON.get(weekday, 0))
    return (
        f"{int(minute)} {int(hour)} * * {dow} "
        f"cd {root} && {py} main.py collect --all-reviewed >> {log_path} 2>&1 "
        f"{CRON_MARKER}"
    )


def build_systemd_units(
    *,
    repo_root: Path,
    python_exe: Optional[str] = None,
    cadence: str = "weekly",
    weekday: str = "Sunday",
    hour: int = 3,
    minute: int = 0,
) -> tuple[str, str]:
    """Build (service_unit, timer_unit) contents for systemd --user."""
    py = python_exe or sys.executable
    root = repo_root.resolve()
    log_path = root / "logs" / "scheduled_collect.log"
    hh = f"{int(hour):02d}"
    mm = f"{int(minute):02d}"
    if cadence == "daily":
        on_cal = f"*-*-* {hh}:{mm}:00"
    else:
        day_abbr = _WEEKDAYS_SYSTEMD.get(weekday, "Sun")
        on_cal = f"{day_abbr} *-*-* {hh}:{mm}:00"

    service = (
        "[Unit]\n"
        "Description=OASIOS Reviewed Signal Collection\n\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"WorkingDirectory={root}\n"
        f"ExecStart={py} main.py collect --all-reviewed\n"
        f"StandardOutput=append:{log_path}\n"
        f"StandardError=append:{log_path}\n"
    )
    timer = (
        "[Unit]\n"
        "Description=Run OASIOS Reviewed Signal Collection on Schedule\n\n"
        "[Timer]\n"
        f"OnCalendar={on_cal}\n"
        "Persistent=true\n\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )
    return service, timer


def get_scheduler_status(
    *,
    systemd_dir: Optional[Path] = None,
    runner: Optional[CommandRunner] = None,
) -> dict[str, Any]:
    """Inspect current cron and systemd --user timer status without modifying anything."""
    run = runner or _default_runner
    cron_available = shutil.which("crontab") is not None
    cron_entries: list[str] = []
    if cron_available or runner is not None:
        try:
            proc = run(["crontab", "-l"])
            if proc.returncode == 0:
                cron_entries = [
                    ln
                    for ln in proc.stdout.splitlines()
                    if CRON_MARKER in ln or "main.py collect --all-reviewed" in ln
                ]
        except Exception:
            cron_entries = []

    unit_dir = systemd_dir or (Path.home() / ".config" / "systemd" / "user")
    timer_file = unit_dir / TIMER_NAME
    service_file = unit_dir / SERVICE_NAME
    systemd_available = shutil.which("systemctl") is not None
    systemd_enabled = False
    if timer_file.exists() and (systemd_available or runner is not None):
        try:
            proc = run(["systemctl", "--user", "is-enabled", TIMER_NAME])
            systemd_enabled = proc.returncode == 0
        except Exception:
            systemd_enabled = False

    return {
        "cron_available": cron_available,
        "cron_installed": bool(cron_entries),
        "cron_entries": cron_entries,
        "systemd_available": systemd_available,
        "systemd_files_present": timer_file.exists() and service_file.exists(),
        "systemd_enabled": systemd_enabled,
        "systemd_dir": str(unit_dir),
    }


def install_cron(
    *,
    repo_root: Path,
    python_exe: Optional[str] = None,
    cadence: str = "weekly",
    weekday: str = "Sunday",
    hour: int = 3,
    minute: int = 0,
    dry_run: bool = False,
    runner: Optional[CommandRunner] = None,
) -> dict[str, Any]:
    """Install or update the OASIOS collection cron entry while preserving other lines."""
    line = build_cron_line(
        repo_root=repo_root,
        python_exe=python_exe,
        cadence=cadence,
        weekday=weekday,
        hour=hour,
        minute=minute,
    )
    if dry_run:
        return {
            "status": "dry_run",
            "backend": "cron",
            "preview": line,
            "installed": False,
        }

    run = runner or _default_runner
    if runner is None and shutil.which("crontab") is None:
        return {
            "status": "error",
            "backend": "cron",
            "error": "`crontab` command not found on this system.",
        }

    existing_proc = run(["crontab", "-l"])
    existing_lines = (
        existing_proc.stdout.splitlines() if existing_proc.returncode == 0 else []
    )
    kept = [
        ln
        for ln in existing_lines
        if CRON_MARKER not in ln and "main.py collect --all-reviewed" not in ln
    ]
    kept.append(line)
    new_crontab = "\n".join(kept).rstrip() + "\n"

    (repo_root.resolve() / "logs").mkdir(parents=True, exist_ok=True)
    write_proc = run(["crontab", "-"], input_text=new_crontab)
    if write_proc.returncode != 0:
        return {
            "status": "error",
            "backend": "cron",
            "error": write_proc.stderr.strip() or "Failed to update crontab.",
        }
    return {
        "status": "ok",
        "backend": "cron",
        "preview": line,
        "installed": True,
    }


def remove_cron(
    *,
    dry_run: bool = False,
    runner: Optional[CommandRunner] = None,
) -> dict[str, Any]:
    """Remove the OASIOS collection cron entry while preserving all other entries."""
    if dry_run:
        return {"status": "dry_run", "backend": "cron", "removed": False}

    run = runner or _default_runner
    if runner is None and shutil.which("crontab") is None:
        return {
            "status": "error",
            "backend": "cron",
            "error": "`crontab` command not found on this system.",
        }

    existing_proc = run(["crontab", "-l"])
    if existing_proc.returncode != 0:
        return {"status": "ok", "backend": "cron", "removed": False}

    existing_lines = existing_proc.stdout.splitlines()
    kept = [
        ln
        for ln in existing_lines
        if CRON_MARKER not in ln and "main.py collect --all-reviewed" not in ln
    ]
    if len(kept) == len(existing_lines):
        return {"status": "ok", "backend": "cron", "removed": False}

    new_crontab = ("\n".join(kept).rstrip() + "\n") if kept else ""
    write_proc = run(["crontab", "-"], input_text=new_crontab)
    if write_proc.returncode != 0:
        return {
            "status": "error",
            "backend": "cron",
            "error": write_proc.stderr.strip() or "Failed to update crontab.",
        }
    return {"status": "ok", "backend": "cron", "removed": True}


def install_systemd_timer(
    *,
    repo_root: Path,
    python_exe: Optional[str] = None,
    cadence: str = "weekly",
    weekday: str = "Sunday",
    hour: int = 3,
    minute: int = 0,
    systemd_dir: Optional[Path] = None,
    dry_run: bool = False,
    runner: Optional[CommandRunner] = None,
) -> dict[str, Any]:
    """Write ~/.config/systemd/user/oasios-collect.{service,timer} and enable the timer."""
    service_txt, timer_txt = build_systemd_units(
        repo_root=repo_root,
        python_exe=python_exe,
        cadence=cadence,
        weekday=weekday,
        hour=hour,
        minute=minute,
    )
    unit_dir = systemd_dir or (Path.home() / ".config" / "systemd" / "user")
    if dry_run:
        return {
            "status": "dry_run",
            "backend": "systemd",
            "systemd_dir": str(unit_dir),
            "service": service_txt,
            "timer": timer_txt,
            "installed": False,
        }

    run = runner or _default_runner
    if runner is None and shutil.which("systemctl") is None:
        return {
            "status": "error",
            "backend": "systemd",
            "error": "`systemctl` command not found on this system.",
        }

    (repo_root.resolve() / "logs").mkdir(parents=True, exist_ok=True)
    unit_dir.mkdir(parents=True, exist_ok=True)
    (unit_dir / SERVICE_NAME).write_text(service_txt, encoding="utf-8")
    (unit_dir / TIMER_NAME).write_text(timer_txt, encoding="utf-8")

    reload_proc = run(["systemctl", "--user", "daemon-reload"])
    if reload_proc.returncode != 0:
        return {
            "status": "error",
            "backend": "systemd",
            "error": reload_proc.stderr.strip()
            or "systemctl --user daemon-reload failed.",
        }
    enable_proc = run(["systemctl", "--user", "enable", "--now", TIMER_NAME])
    if enable_proc.returncode != 0:
        return {
            "status": "error",
            "backend": "systemd",
            "error": enable_proc.stderr.strip()
            or f"systemctl --user enable --now {TIMER_NAME} failed.",
        }
    return {
        "status": "ok",
        "backend": "systemd",
        "systemd_dir": str(unit_dir),
        "service": service_txt,
        "timer": timer_txt,
        "installed": True,
    }


def remove_systemd_timer(
    *,
    systemd_dir: Optional[Path] = None,
    dry_run: bool = False,
    runner: Optional[CommandRunner] = None,
) -> dict[str, Any]:
    """Disable and remove ~/.config/systemd/user/oasios-collect.{service,timer}."""
    unit_dir = systemd_dir or (Path.home() / ".config" / "systemd" / "user")
    if dry_run:
        return {
            "status": "dry_run",
            "backend": "systemd",
            "systemd_dir": str(unit_dir),
            "removed": False,
        }

    run = runner or _default_runner
    if runner is not None or shutil.which("systemctl") is not None:
        run(["systemctl", "--user", "disable", "--now", TIMER_NAME])

    removed_any = False
    for fname in (TIMER_NAME, SERVICE_NAME):
        fpath = unit_dir / fname
        if fpath.exists():
            fpath.unlink()
            removed_any = True

    if removed_any and (runner is not None or shutil.which("systemctl") is not None):
        run(["systemctl", "--user", "daemon-reload"])

    return {
        "status": "ok",
        "backend": "systemd",
        "systemd_dir": str(unit_dir),
        "removed": removed_any,
    }
