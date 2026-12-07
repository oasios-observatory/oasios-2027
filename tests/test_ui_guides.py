"""Verify every dashboard page includes instructions, element explanations, and guidelines."""

from __future__ import annotations

from pathlib import Path
from unittest import TestCase

from interface.ui_guides import PAGE_GUIDES


class TestUiGuides(TestCase):
    def test_all_19_pages_have_complete_guides_and_hooks(self) -> None:
        expected_files = [
            ("interface/dashboard.py", "overview"),
            ("interface/experiment_view.py", "experiments"),
            ("interface/scenario_view.py", "scenarios"),
            ("interface/signal_view.py", "signals"),
            ("interface/evolution_view.py", "evolution"),
            ("interface/analysis_view.py", "analysis"),
            ("interface/governance_view.py", "governance"),
            ("interface/consistency_view.py", "consistency"),
            ("interface/indicators_view.py", "indicators"),
            ("interface/hypotheses_view.py", "hypotheses"),
            ("interface/trends_view.py", "trends"),
            ("interface/signposts_view.py", "signposts"),
            ("interface/triggers_view.py", "triggers"),
            ("interface/wildcards_view.py", "wildcards"),
            ("interface/knowledge_graph_view.py", "knowledge_graph"),
            ("interface/backtesting_view.py", "backtesting"),
            ("interface/claims_view.py", "claims"),
            ("interface/elicitation_view.py", "elicitation"),
            ("interface/simulation_view.py", "simulation"),
        ]
        for rel, key in expected_files:
            self.assertIn(key, PAGE_GUIDES)
            g = PAGE_GUIDES[key]
            self.assertTrue(g.get("purpose"))
            self.assertTrue(g.get("elements"))
            self.assertTrue(g.get("filters"))
            self.assertTrue(g.get("active_guidelines"))
            txt = Path(rel).read_text(encoding="utf-8")
            self.assertIn(f'render_page_guide("{key}")', txt, f"Missing hook in {rel}")
