"""
OASIOS — Evidence-Based Parameter Generator
============================================================
Generates validated ASI scenario parameter sets informed by
persisted weak signals from SignalRepository and records
signal-to-parameter provenance in ParameterRepository.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Optional, Sequence

from core.config_manager import ConfigManager
from core.logging_manager import LoggingManager
from database.repositories.parameter_repository import ParameterRepository
from database.repositories.signal_repository import SignalRepository
from parameter_engine.parameter_generator import (
    BaseParameterGenerator,
    ParameterGenerationError,
)
from parameter_engine.parameter_validator import ParameterValidator


_BASE_PARAMETERS: dict[str, dict[str, Any]] = {
    "ai_capability_progression": {
        "pace": "steady",
        "recursive_self_improvement_rate": 0.45,
        "horizon_years": 12,
    },
    "technological_development": {
        "compute_scaling": "linear",
        "algorithmic_efficiency_gain": 0.45,
        "hardware_bottleneck": "none",
    },
    "ai_architecture": {
        "paradigm": "hybrid_collective",
        "agentic_autonomy": 0.45,
        "interpretability_level": 0.50,
    },
    "economic_transformation": {
        "automation_displacement": 0.45,
        "productivity_multiplier": 3.5,
        "distribution_model": "multilateral_partial"
        if False
        else "public_compute_dividends",
    },
    "governance_regime": {
        "regulatory_model": "national_licensing",
        "enforcement_capacity": 0.50,
        "international_coordination": "multilateral_partial",
    },
    "alignment_and_control": {
        "alignment_maturity": 0.50,
        "corrigibility": "conditionally_stable",
        "deception_risk": 0.35,
    },
    "geopolitical_competition": {
        "race_intensity": 0.55,
        "polarity": "multipolar",
        "espionage_and_proliferation": "moderate_leakage",
    },
    "human_ai_relationship": {
        "integration_mode": "collaborative_augmentation"
        if False
        else "cognitive_augmentation",
        "human_agency_preservation": 0.55,
        "societal_trust": 0.50,
    },
    "technological_concentration": {
        "market_structure": "oligopoly",
        "open_source_viability": 0.45,
        "frontier_actor_count": 4,
    },
    "asi_emergence": {
        "emergence_mode": "distributed_collective_intelligence",
        "takeoff_speed": "moderate_years",
        "strategic_decisiveness": 0.50,
    },
}

_UNIT_FLOAT_PATHS: tuple[tuple[str, str], ...] = (
    ("ai_capability_progression", "recursive_self_improvement_rate"),
    ("technological_development", "algorithmic_efficiency_gain"),
    ("ai_architecture", "agentic_autonomy"),
    ("ai_architecture", "interpretability_level"),
    ("economic_transformation", "automation_displacement"),
    ("governance_regime", "enforcement_capacity"),
    ("alignment_and_control", "alignment_maturity"),
    ("alignment_and_control", "deception_risk"),
    ("geopolitical_competition", "race_intensity"),
    ("human_ai_relationship", "human_agency_preservation"),
    ("human_ai_relationship", "societal_trust"),
    ("technological_concentration", "open_source_viability"),
    ("asi_emergence", "strategic_decisiveness"),
)

_CLASSIFICATION_DELTAS: dict[str, dict[tuple[str, str], float]] = {
    "alignment_safety": {
        ("alignment_and_control", "alignment_maturity"): 0.14,
        ("alignment_and_control", "deception_risk"): -0.08,
        ("ai_architecture", "interpretability_level"): 0.10,
    },
    "compute_hardware": {
        ("ai_capability_progression", "recursive_self_improvement_rate"): 0.10,
        ("economic_transformation", "automation_displacement"): 0.08,
        ("technological_concentration", "open_source_viability"): -0.06,
    },
    "governance_policy": {
        ("governance_regime", "enforcement_capacity"): 0.14,
        ("human_ai_relationship", "human_agency_preservation"): 0.08,
    },
    "geopolitics_security": {
        ("geopolitical_competition", "race_intensity"): 0.14,
        ("technological_concentration", "open_source_viability"): -0.08,
    },
    "economic_labor": {
        ("economic_transformation", "automation_displacement"): 0.14,
        ("human_ai_relationship", "societal_trust"): -0.05,
    },
}


class EvidenceParameterGenerator(BaseParameterGenerator):
    """Generates validated ASI parameter sets shaped by persisted weak signals."""

    GENERATION_METHOD: str = "evidence_based"
    GENERATOR_VERSION: str = "0.1.0"

    def __init__(
        self,
        signal_repository: Optional[SignalRepository] = None,
        parameter_repository: Optional[ParameterRepository] = None,
        validator: Optional[ParameterValidator] = None,
        config: Optional[ConfigManager] = None,
        logger_manager: Optional[LoggingManager] = None,
    ) -> None:
        super().__init__(
            config=config,
            logger_manager=logger_manager,
            validator=validator,
            parameter_repository=parameter_repository,
        )
        if signal_repository is not None and not isinstance(
            signal_repository, SignalRepository
        ):
            raise TypeError(
                "signal_repository must be an instance of SignalRepository or None."
            )
        self.signal_repository = signal_repository
        self._last_selected_signals: list[dict[str, Any]] = []

    @staticmethod
    def _clamp_unit(value: float) -> float:
        return round(max(0.0, min(1.0, float(value))), 4)

    def _load_candidate_signals(
        self,
        signals: Optional[Sequence[dict[str, Any]]] = None,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        if signals is not None:
            return [dict(item) for item in signals if isinstance(item, dict)]

        if self.signal_repository is None:
            return []

        if classification:
            items = self.signal_repository.get_by_classification(classification)
        elif source_name:
            items = self.signal_repository.get_by_source(source_name)
        else:
            items = self.signal_repository.get_all(limit=max(1, limit))

        if source_name and classification:
            items = [item for item in items if item.get("source_name") == source_name]

        return [dict(item) for item in items if isinstance(item, dict)]

    def select_signals(
        self,
        signals: Optional[Sequence[dict[str, Any]]] = None,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        min_relevance: Optional[float] = None,
        max_signals: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        """Filter and rank candidate signals by relevance and confidence."""
        floor = float(
            min_relevance
            if min_relevance is not None
            else self.config.get("experiments.evidence_based.min_relevance", 0.0)
        )
        cap = int(
            max_signals
            if max_signals is not None
            else self.config.get("experiments.evidence_based.max_signals", 20)
        )
        if cap <= 0:
            return []

        candidates = self._load_candidate_signals(
            signals=signals,
            classification=classification,
            source_name=source_name,
            limit=max(cap * 2, 25),
        )

        filtered: list[dict[str, Any]] = []
        for sig in candidates:
            rel_raw = sig.get("relevance_score")
            rel = 0.5 if rel_raw is None else float(rel_raw)
            if rel >= floor:
                filtered.append(sig)

        filtered.sort(
            key=lambda s: (
                0.5 if s.get("relevance_score") is None else float(s["relevance_score"]),
                0.5 if s.get("confidence_score") is None else float(s["confidence_score"]),
            ),
            reverse=True,
        )
        return filtered[:cap]

    def _enforce_consistency_invariants(self, params: dict[str, Any]) -> None:
        """Keep derived fields consistent with ParameterValidator rules."""
        cap = params["ai_capability_progression"]
        tech = params["technological_development"]
        align = params["alignment_and_control"]
        conc = params["technological_concentration"]
        emergence = params["asi_emergence"]

        if cap["recursive_self_improvement_rate"] >= 0.75:
            cap["pace"] = "rapid"
            emergence["takeoff_speed"] = "moderate_years"
        elif cap["recursive_self_improvement_rate"] <= 0.25:
            cap["pace"] = "gradual"
            emergence["takeoff_speed"] = "soft_multi_decade"
            if cap["horizon_years"] < 10:
                cap["horizon_years"] = 10

        if tech["algorithmic_efficiency_gain"] >= 0.72:
            tech["compute_scaling"] = "exponential"
        elif tech["algorithmic_efficiency_gain"] <= 0.30:
            tech["compute_scaling"] = "linear"

        if (
            conc["market_structure"] == "monopoly"
            and conc["frontier_actor_count"] > 2
        ):
            conc["frontier_actor_count"] = 2
        elif (
            conc["market_structure"] == "decentralized_mesh"
            and conc["frontier_actor_count"] < 3
        ):
            conc["frontier_actor_count"] = 3

        if (
            align["corrigibility"] == "verified_corrigible"
            and align["deception_risk"] > 0.5
        ):
            align["deception_risk"] = 0.45

        if (
            emergence["takeoff_speed"] == "soft_multi_decade"
            and cap["horizon_years"] < 10
        ):
            cap["horizon_years"] = 10

    def generate_parameters(
        self,
        random_seed: Optional[int] = None,
        signals: Optional[Sequence[dict[str, Any]]] = None,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        min_relevance: Optional[float] = None,
        max_signals: Optional[int] = None,
        evidence_weight: Optional[float] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Generate a parameter configuration shaped by relevant signals."""
        rng = self._create_rng(random_seed)

        weight_factor = float(
            evidence_weight
            if evidence_weight is not None
            else self.config.get("experiments.evidence_based.evidence_weight", 0.65)
        )
        weight_factor = max(0.0, min(1.0, weight_factor))

        selected = self.select_signals(
            signals=signals,
            classification=classification,
            source_name=source_name,
            min_relevance=min_relevance,
            max_signals=max_signals,
        )
        self._last_selected_signals = selected

        params = deepcopy(_BASE_PARAMETERS)

        for section, field_name in _UNIT_FLOAT_PATHS:
            base_val = float(params[section][field_name])
            jitter = rng.uniform(-0.06, 0.06)
            params[section][field_name] = self._clamp_unit(base_val + jitter)

        params["economic_transformation"]["productivity_multiplier"] = round(
            max(1.0, min(20.0, 3.5 + rng.uniform(-1.0, 1.5))),
            2,
        )
        params["ai_capability_progression"]["horizon_years"] = int(
            max(1, min(50, 12 + rng.randint(-3, 5)))
        )

        if selected:
            deltas: dict[tuple[str, str], float] = {
                path: 0.0 for path in _UNIT_FLOAT_PATHS
            }
            total_weight = 0.0

            for sig in selected:
                rel_raw = sig.get("relevance_score")
                conf_raw = sig.get("confidence_score")
                rel = 0.5 if rel_raw is None else float(rel_raw)
                conf = 0.7 if conf_raw is None else float(conf_raw)
                sig_weight = max(0.05, rel * max(0.1, conf))
                total_weight += sig_weight

                label = str(sig.get("classification") or "").lower()
                for domain_key, domain_deltas in _CLASSIFICATION_DELTAS.items():
                    if domain_key in label:
                        for path, delta in domain_deltas.items():
                            deltas[path] += delta * sig_weight

            if total_weight > 0.0:
                for path, weighted_delta in deltas.items():
                    section, field_name = path
                    adjusted = float(params[section][field_name]) + (
                        (weighted_delta / total_weight) * weight_factor
                    )
                    params[section][field_name] = self._clamp_unit(adjusted)

        self._enforce_consistency_invariants(params)
        self.validator.validate_or_raise(params)
        return params

    def generate_and_persist(
        self,
        experiment_id: str,
        random_seed: Optional[int] = None,
        metadata: Optional[dict[str, Any]] = None,
        signals: Optional[Sequence[dict[str, Any]]] = None,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        min_relevance: Optional[float] = None,
        max_signals: Optional[int] = None,
        evidence_weight: Optional[float] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Generate, validate, persist parameters, and link influencing signals."""
        if self.parameter_repository is None:
            raise ParameterGenerationError(
                "ParameterRepository is required to persist parameter sets."
            )

        selected = self.select_signals(
            signals=signals,
            classification=classification,
            source_name=source_name,
            min_relevance=min_relevance,
            max_signals=max_signals,
        )
        signal_ids = [str(s["id"]) for s in selected if s.get("id")]

        extra_meta = dict(metadata) if metadata else {}
        extra_meta["influencing_signal_ids"] = signal_ids
        extra_meta["signal_count"] = len(signal_ids)

        record = super().generate_and_persist(
            experiment_id=experiment_id,
            random_seed=random_seed,
            metadata=extra_meta,
            signals=selected,
            classification=classification,
            source_name=source_name,
            min_relevance=min_relevance,
            max_signals=max_signals,
            evidence_weight=evidence_weight,
            **kwargs,
        )

        for sig in selected:
            sig_id = sig.get("id")
            if not sig_id:
                continue
            rel_raw = sig.get("relevance_score")
            conf_raw = sig.get("confidence_score")
            rel = 0.5 if rel_raw is None else float(rel_raw)
            conf = 0.7 if conf_raw is None else float(conf_raw)
            weight = round(max(0.05, min(1.0, rel * max(0.1, conf))), 4)
            self.parameter_repository.add_signal(
                parameter_set_id=record["id"],
                signal_id=str(sig_id),
                influence_description=(
                    f"Evidence signal ({sig.get('classification') or 'general'}) "
                    f"applied by {self.__class__.__name__}"
                ),
                influence_weight=weight,
            )

        return record