"""OASIOS — Crossover Operators for Structured ASI Parameter Dictionaries."""

from __future__ import annotations

import copy
import random
from typing import Any, Optional


class CrossoverError(Exception):
    """Raised when parameter recombination fails."""


class ParameterCrossover:
    """Recombines two structured parameter configurations into child dicts."""

    def __init__(self, crossover_rate: float = 0.75) -> None:
        rate = float(crossover_rate)
        if not 0.0 <= rate <= 1.0:
            raise CrossoverError("crossover_rate must be between 0.0 and 1.0.")
        self.crossover_rate = rate

    def uniform_crossover(
        self,
        parent_a: dict[str, Any],
        parent_b: dict[str, Any],
        rng: Optional[random.Random] = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Perform field-wise recombination across matching sections."""
        if not isinstance(parent_a, dict) or not isinstance(parent_b, dict):
            raise CrossoverError("Parents must be dictionaries.")

        active_rng = rng if rng is not None else random.Random()
        child_a = copy.deepcopy(parent_a)
        child_b = copy.deepcopy(parent_b)

        if active_rng.random() > self.crossover_rate:
            return child_a, child_b

        for section, sec_a in child_a.items():
            sec_b = child_b.get(section)
            if not isinstance(sec_a, dict) or not isinstance(sec_b, dict):
                continue

            for key in sec_a:
                if key not in sec_b:
                    continue
                if active_rng.random() < 0.5:
                    sec_a[key], sec_b[key] = copy.deepcopy(sec_b[key]), copy.deepcopy(
                        sec_a[key]
                    )

        return child_a, child_b

    def arithmetic_blend(
        self,
        parent_a: dict[str, Any],
        parent_b: dict[str, Any],
        alpha: Optional[float] = None,
        rng: Optional[random.Random] = None,
    ) -> dict[str, Any]:
        """Blend numeric traits linearly while swapping non-numeric traits."""
        if not isinstance(parent_a, dict) or not isinstance(parent_b, dict):
            raise CrossoverError("Parents must be dictionaries.")

        active_rng = rng if rng is not None else random.Random()
        child = copy.deepcopy(parent_a)

        if active_rng.random() > self.crossover_rate:
            return child

        blend_weight = active_rng.random() if alpha is None else float(alpha)
        blend_weight = min(1.0, max(0.0, blend_weight))

        for section, sec_child in child.items():
            sec_b = parent_b.get(section)
            if not isinstance(sec_child, dict) or not isinstance(sec_b, dict):
                continue

            for key, val_a in sec_child.items():
                if key not in sec_b:
                    continue
                val_b = sec_b[key]
                if (
                    isinstance(val_a, (int, float))
                    and isinstance(val_b, (int, float))
                    and not isinstance(val_a, bool)
                    and not isinstance(val_b, bool)
                ):
                    blended = blend_weight * float(val_a) + (
                        1.0 - blend_weight
                    ) * float(val_b)
                    if isinstance(val_a, int) and isinstance(val_b, int):
                        sec_child[key] = int(round(blended))
                    else:
                        sec_child[key] = round(blended, 6)
                elif active_rng.random() < 0.5:
                    sec_child[key] = copy.deepcopy(val_b)

        return child
