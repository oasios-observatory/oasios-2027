"""Unit tests for the digest-pinned Step 19 runner (tools/run_pinned_step19.py)."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest

from tools.run_pinned_step19 import (
    STEP19_CONDITIONS,
    STEP19_SEEDS,
    fetch_ollama_model_digest,
    run_step19_condition,
    validate_pinned_digest,
)


def test_validate_pinned_digest_rejects_missing_or_latest():
    for bad in (None, "", "   ", "latest", "LATEST", "abc"):
        with pytest.raises(ValueError):
            validate_pinned_digest(bad)

    valid = validate_pinned_digest(
        "sha256:68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7"
    )
    assert valid.startswith("sha256:")


def test_fetch_ollama_model_digest_from_tags_api():
    fake_payload = {
        "models": [
            {
                "name": "Gemma3:4b",
                "digest": "68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7",
            }
        ]
    }
    fake_resp = io.BytesIO(json.dumps(fake_payload).encode("utf-8"))
    fake_resp.__enter__ = lambda s: s  # type: ignore[attr-defined]
    fake_resp.__exit__ = lambda s, *a: False  # type: ignore[attr-defined]

    with patch("tools.run_pinned_step19.urlopen", return_value=fake_resp):
        digest = fetch_ollama_model_digest(
            "Gemma3:4b", base_url="http://localhost:11434"
        )
    assert (
        digest
        == "sha256:68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7"
    )


def test_step19_dry_run_all_conditions_have_30_fixed_seeds_and_cold():
    assert len(STEP19_SEEDS) == 30
    assert STEP19_SEEDS[0] == 1000
    assert STEP19_SEEDS[-1] == 1029

    for cond in STEP19_CONDITIONS:
        res = run_step19_condition(
            cond,
            model_digest="sha256:68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7",
            dry_run=True,
        )
        assert res["dry_run"] is True
        assert res["cold"] is True
        assert res["target_scenarios"] == 30
        assert res["seeds"] == list(STEP19_SEEDS)
