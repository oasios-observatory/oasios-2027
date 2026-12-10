"""Tests for OS scheduler helper (cron / systemd --user) used by the Dashboard UI."""

from __future__ import annotations

import subprocess

from interface.scheduler_helper import (
    CRON_MARKER,
    SERVICE_NAME,
    TIMER_NAME,
    build_cron_line,
    build_systemd_units,
    get_scheduler_status,
    install_cron,
    install_systemd_timer,
    remove_cron,
    remove_systemd_timer,
)


def test_build_cron_line_and_systemd_units(tmp_path):
    line = build_cron_line(
        repo_root=tmp_path,
        python_exe="/usr/bin/python3",
        cadence="weekly",
        weekday="Sunday",
        hour=3,
        minute=15,
    )
    assert line.startswith("15 3 * * 0 ")
    assert "main.py collect --all-reviewed" in line
    assert CRON_MARKER in line

    svc, tmr = build_systemd_units(
        repo_root=tmp_path,
        python_exe="/usr/bin/python3",
        cadence="daily",
        hour=4,
        minute=5,
    )
    assert "ExecStart=/usr/bin/python3 main.py collect --all-reviewed" in svc
    assert "OnCalendar=*-*-* 04:05:00" in tmr


def test_install_and_remove_cron_preserves_other_entries(tmp_path):
    store = {"crontab": "0 1 * * * /usr/local/bin/other_job\n"}
    calls: list[list[str]] = []

    def fake_runner(cmd: list[str], *, input_text: str | None = None):
        calls.append(cmd)
        if cmd == ["crontab", "-l"]:
            return subprocess.CompletedProcess(
                cmd, 0, stdout=store["crontab"], stderr=""
            )
        if cmd == ["crontab", "-"]:
            store["crontab"] = input_text or ""
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        raise AssertionError(f"Unexpected cmd: {cmd}")

    # Dry-run must not touch crontab
    dry = install_cron(
        repo_root=tmp_path,
        python_exe="/venv/bin/python",
        dry_run=True,
        runner=fake_runner,
    )
    assert dry["status"] == "dry_run"
    assert calls == []

    # Install adds OASIOS line while keeping other_job
    res = install_cron(
        repo_root=tmp_path,
        python_exe="/venv/bin/python",
        dry_run=False,
        runner=fake_runner,
    )
    assert res["status"] == "ok"
    assert res["installed"] is True
    assert "/usr/local/bin/other_job" in store["crontab"]
    assert CRON_MARKER in store["crontab"]

    status = get_scheduler_status(systemd_dir=tmp_path / "systemd", runner=fake_runner)
    assert status["cron_installed"] is True

    # Remove deletes only OASIOS line
    rem = remove_cron(dry_run=False, runner=fake_runner)
    assert rem["status"] == "ok"
    assert rem["removed"] is True
    assert "/usr/local/bin/other_job" in store["crontab"]
    assert CRON_MARKER not in store["crontab"]


def test_install_and_remove_systemd_timer(tmp_path):
    unit_dir = tmp_path / "systemd_user"
    cmds: list[list[str]] = []

    def fake_runner(cmd: list[str], *, input_text: str | None = None):
        cmds.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="enabled\n", stderr="")

    res = install_systemd_timer(
        repo_root=tmp_path,
        python_exe="/venv/bin/python",
        systemd_dir=unit_dir,
        dry_run=False,
        runner=fake_runner,
    )
    assert res["status"] == "ok"
    assert (unit_dir / SERVICE_NAME).exists()
    assert (unit_dir / TIMER_NAME).exists()
    assert ["systemctl", "--user", "daemon-reload"] in cmds
    assert ["systemctl", "--user", "enable", "--now", TIMER_NAME] in cmds

    status = get_scheduler_status(systemd_dir=unit_dir, runner=fake_runner)
    assert status["systemd_files_present"] is True
    assert status["systemd_enabled"] is True

    rem = remove_systemd_timer(systemd_dir=unit_dir, dry_run=False, runner=fake_runner)
    assert rem["status"] == "ok"
    assert rem["removed"] is True
    assert not (unit_dir / SERVICE_NAME).exists()
    assert not (unit_dir / TIMER_NAME).exists()
