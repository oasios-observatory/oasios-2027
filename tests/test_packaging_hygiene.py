"""Session 4 tests: Makefile, Dockerfile, .dockerignore, .env.example, release archive, and git hygiene."""

from __future__ import annotations

import fnmatch
import subprocess
import zipfile
from pathlib import Path

import pytest

from tools.make_release_archive import make_release_archive

ROOT = Path(__file__).resolve().parent.parent


def test_no_env_db_or_backup_files_tracked_by_git():
    if not (ROOT / ".git").exists():
        pytest.skip("Not a git checkout")
    tracked = subprocess.check_output(
        ["git", "ls-files"], cwd=str(ROOT), text=True
    ).splitlines()

    bad: list[str] = []
    allowed_tracked = {"data/fixture_oasios.db"}
    for rel in tracked:
        if rel in allowed_tracked:
            continue
        name = Path(rel).name
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            bad.append(rel)
        elif fnmatch.fnmatch(name, "*.db") or fnmatch.fnmatch(name, "*.db-*"):
            bad.append(rel)
        elif fnmatch.fnmatch(name, "*.bak-*"):
            bad.append(rel)

    assert not bad, f"Sensitive/runtime files must not be tracked by git: {bad}"


def test_packaging_hygiene_files_present():
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in (
        "install:",
        "test:",
        "lint:",
        "format:",
        "docs-check:",
        "run-ui:",
        "collect:",
        "clean:",
    ):
        assert target in makefile

    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    for entry in (".env", "data/", "*.bak-*", "*.db"):
        assert entry in dockerignore

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "OLLAMA_HOST" in dockerfile
    assert "VOLUME" in dockerfile
    assert "COPY . ." not in dockerfile

    env_ex = (ROOT / ".env.example").read_text(encoding="utf-8")
    for var in (
        "OLLAMA_HOST",
        "OLLAMA_MODEL",
        "OLLAMA_TIMEOUT",
        "OLLAMA_RETRIES",
        "DATABASE_PATH",
        "LOG_LEVEL",
        "GITHUB_TOKEN",
        "OPENAI_API_KEY",
        "OASIOS_API_RATE_LIMIT_PER_MIN",
        "OASIOS_API_READER_TOKENS",
        "OASIOS_API_REVIEWER_TOKENS",
        "RUN_LIVE_CONNECTOR_TESTS",
    ):
        assert var in env_ex


def test_make_release_archive_excludes_snapshots_and_respects_dirty_guard(tmp_path):
    # Test on an isolated temporary git repo so dirty state in working tree never interferes
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=repo, check=True
    )

    (repo / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (repo / ".env.example").write_text(
        "OLLAMA_HOST=http://localhost:11434\n", encoding="utf-8"
    )
    (repo / "data" / "snapshots").mkdir(parents=True)
    (repo / "data" / "snapshots" / "snap.json").write_text("{}", encoding="utf-8")
    (repo / "data" / "local.db").write_text("db", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init", "--quiet"], cwd=repo, check=True)

    # Dirty tree must refuse without --allow-dirty
    (repo / "untracked.txt").write_text("dirty\n", encoding="utf-8")
    out_zip = tmp_path / "release.zip"
    with pytest.raises(RuntimeError, match="uncommitted changes"):
        make_release_archive(repo, out_zip, allow_dirty=False)

    # With --allow-dirty, packs tracked non-excluded files only and reports exclusions
    res = make_release_archive(repo, out_zip, allow_dirty=True)
    assert "app.py" in res["included"]
    assert ".env.example" in res["included"]
    assert "untracked.txt" not in res["included"]
    assert "data/snapshots/snap.json" in res["excluded"]
    assert "data/local.db" in res["excluded"]

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())
    assert names == {"app.py", ".env.example"}
