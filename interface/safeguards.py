"""Shared UI safeguards: local-only notice, demo-DB write lock, acting-person & confirmation checks."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from interface import ServiceContext

LOCAL_ONLY_NOTICE = "Local-only notice: This app has no login or authentication and must run locally only."
DEMO_DB_FILENAMES: frozenset[str] = frozenset({"oasios_demo.db"})


def is_demo_db(db_path: Path | str) -> bool:
    """Return True when db_path points to the read-only demo database."""
    return Path(db_path).name.lower() in DEMO_DB_FILENAMES


def assert_writable_db(db_path: Path | str) -> None:
    """Raise PermissionError when attempting a write on the read-only demo database."""
    if is_demo_db(db_path):
        raise PermissionError(
            "Write actions are disabled on the read-only demo database (oasios_demo.db)."
        )


def require_acting_person(
    name: Optional[str], action_label: str = "this action"
) -> str:
    """Validate that a non-empty acting person name was provided and return it stripped."""
    clean = str(name or "").strip()
    if not clean:
        raise ValueError(f"Acting person's name is required for {action_label}.")
    return clean


def require_confirmation(confirmed: bool, action_label: str = "this action") -> None:
    """Require explicit confirmation before performing a write action."""
    if not confirmed:
        raise ValueError(f"Confirmation is required before {action_label}.")


def render_security_banner(ctx: "ServiceContext") -> bool:
    """Render the local-only notice and demo-DB read-only warning. Returns True if read-only."""
    import streamlit as st

    st.info(LOCAL_ONLY_NOTICE)
    if is_demo_db(ctx.db_path):
        st.warning(
            "Read-only demo database active (`oasios_demo.db`): all write actions are disabled."
        )
        return True
    return False
