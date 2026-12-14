"""Tests for the single-source-of-truth OASIOS version module and CLI --version."""

from __future__ import annotations

import importlib.metadata
import subprocess
import sys
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib

from core.version import APP_VERSION, __version__, get_app_version


def test_core_version_matches_pyproject_toml() -> None:
    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    with pyproject_path.open("rb") as fh:
        expected = str(tomllib.load(fh)["project"]["version"]).strip()

    assert expected
    assert __version__ == expected
    assert APP_VERSION == expected
    assert get_app_version(pyproject_path=pyproject_path) == expected


def test_core_version_fallback_and_no_hardcoded_literal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def _not_found(_name: str) -> str:
        raise importlib.metadata.PackageNotFoundError("oasios")

    monkeypatch.setattr(importlib.metadata, "version", _not_found)
    assert get_app_version() == APP_VERSION

    missing = tmp_path / "missing_pyproject.toml"
    with pytest.raises(RuntimeError, match="not found"):
        get_app_version(pyproject_path=missing)


def test_cli_version_flag_prints_app_version() -> None:
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, str(root / "main.py"), "--version"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=True,
    )
    assert APP_VERSION in proc.stdout


def test_core_version_prefers_source_pyproject_over_stale_editable_metadata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import core.version as cv

    monkeypatch.setattr(
        importlib.metadata, "version", lambda _name: "0.0.0-stale-editable"
    )
    assert get_app_version() == APP_VERSION

    # When pyproject.toml is absent next to source tree, fall back to installed metadata
    monkeypatch.setattr(cv, "_DEFAULT_PYPROJECT", tmp_path / "missing_pyproject.toml")
    assert get_app_version() == "0.0.0-stale-editable"
