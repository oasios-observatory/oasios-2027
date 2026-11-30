"""Safe report writing helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def write_json(path: Path, data: Any) -> None:
    write_text(
        path,
        json.dumps(data, indent=2, ensure_ascii=False),
    )
