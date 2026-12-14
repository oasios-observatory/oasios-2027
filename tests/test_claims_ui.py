"""Unit tests for UI-layer threshold normalisation and Claims page helpers."""

from __future__ import annotations

import math
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from interface import open_services
from interface.claims_view import (
    _compute_magnitude_ratio,
    parse_numeric_input,
    register_claim_from_view,
    suggest_claim_title,
)


class TestClaimsUiHelpers(unittest.TestCase):
    def test_parse_numeric_input_valid_formats(self) -> None:
        self.assertEqual(parse_numeric_input("1e26"), 1e26)
        self.assertEqual(parse_numeric_input("1E26"), 1e26)
        self.assertEqual(parse_numeric_input("1x10^26"), 1e26)
        self.assertEqual(parse_numeric_input("1×10^26"), 1e26)
        self.assertEqual(parse_numeric_input("100,000"), 100000.0)
        self.assertEqual(parse_numeric_input(" 5 "), 5.0)
        sixty_seven = "1" + "0" * 66
        self.assertEqual(len(sixty_seven), 67)
        parsed = parse_numeric_input(sixty_seven)
        self.assertIsInstance(parsed, float)
        self.assertTrue(math.isfinite(parsed))
        self.assertAlmostEqual(parsed, 1e66, delta=1e52)

    def test_parse_numeric_input_errors(self) -> None:
        for bad in ("abc", "", "   ", None, True, "nan", "inf"):
            with self.assertRaises(ValueError):
                parse_numeric_input(bad)  # type: ignore[arg-type]

    def test_suggest_claim_title(self) -> None:
        self.assertEqual(suggest_claim_title("", "", "", "", ""), "")
        self.assertEqual(
            suggest_claim_title(
                "Training compute", ">=", "1e26", "FLOPs", "2027-06-01"
            ),
            "Training compute >= 1e26 FLOPs by 2027-06-01",
        )

    def test_magnitude_ratio(self) -> None:
        self.assertIsNone(_compute_magnitude_ratio(100.0, 50.0))
        ratio = _compute_magnitude_ratio(1e6, 10.0)
        self.assertIsNotNone(ratio)
        assert ratio is not None
        self.assertGreater(ratio, 1000.0)

    def test_register_claim_from_view_accepts_67_digit_and_sci_inputs(self) -> None:
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test_claims_ui.db"
            ctx = open_services(db_path=str(db_path), with_ollama=False)
            try:
                future = (date.today() + timedelta(days=30)).isoformat()
                sixty_seven_commas = "1," + ",".join(["000"] * 22)
                created = register_claim_from_view(
                    ctx,
                    title="Frontier training compute exceeds 1e66 FLOPs",
                    indicator="Epoch AI Notable Models compute",
                    threshold_value=sixty_seven_commas,
                    threshold_unit="FLOPs",
                    threshold_direction=">=",
                    resolution_date=future,
                    resolution_source="https://epoch.ai/data/notable-ai-models",
                    predicted_outcome="occurred",
                    predicted_probability="0.5",
                    baseline_method="last_value",
                    baseline_value="1x10^26",
                    assessed_by="human_expert",
                    acting_person="tester",
                    confirmed=True,
                )
                self.assertAlmostEqual(
                    float(created["threshold_value"]), 1e66, delta=1e52
                )
                self.assertEqual(float(created["baseline_value"]), 1e26)
            finally:
                ctx.close()
