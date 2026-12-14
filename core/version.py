"""Single source of truth for the OASIOS application version."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path
from typing import Optional

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    import tomli as tomllib  # type: ignore[import-not-found,no-redef]

PACKAGE_NAME = "oasios"
_DEFAULT_PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def _read_version_from_pyproject(pyproject_path: Path) -> str:
    if not pyproject_path.is_file():
        raise RuntimeError(
            f"Cannot determine OASIOS version: {pyproject_path} not found."
        )
    with pyproject_path.open("rb") as fh:
        data = tomllib.load(fh)
    version = str((data.get("project") or {}).get("version") or "").strip()
    if not version:
        raise RuntimeError(
            f"Cannot determine OASIOS version: [project].version missing in {pyproject_path}."
        )
    return version


def get_app_version(pyproject_path: Optional[Path] = None) -> str:
    """Resolve the OASIOS version from pyproject.toml next to the source tree, else installed metadata."""
    if pyproject_path is not None:
        return _read_version_from_pyproject(Path(pyproject_path))
    if _DEFAULT_PYPROJECT.is_file():
        return _read_version_from_pyproject(_DEFAULT_PYPROJECT)
    try:
        installed = importlib.metadata.version(PACKAGE_NAME)
        if installed:
            return str(installed).strip()
    except importlib.metadata.PackageNotFoundError:
        pass
    return _read_version_from_pyproject(_DEFAULT_PYPROJECT)


__version__: str = get_app_version()
APP_VERSION: str = __version__

__all__ = ["APP_VERSION", "PACKAGE_NAME", "__version__", "get_app_version"]
