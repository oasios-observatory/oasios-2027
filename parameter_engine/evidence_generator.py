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
        "distribution_model": (
            "multilateral_partial" if False else "public_compute_dividends"
        ),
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
        "integration_mode": (
            "collaborative_augmentation" if False else "cognitive_augmentation"
        ),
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

_ALIGNMENT_DELTAS: dict[tuple[str, str], float] = {
    ("alignment_and_control", "alignment_maturity"): 0.14,
    ("alignment_and_control", "deception_risk"): -0.08,
    ("ai_architecture", "interpretability_level"): 0.10,
}
_COMPUTE_DELTAS: dict[tuple[str, str], float] = {
    ("ai_capability_progression", "recursive_self_improvement_rate"): 0.10,
    ("economic_transformation", "automation_displacement"): 0.08,
    ("technological_concentration", "open_source_viability"): -0.06,
}
_GOVERNANCE_DELTAS: dict[tuple[str, str], float] = {
    ("governance_regime", "enforcement_capacity"): 0.14,
    ("human_ai_relationship", "human_agency_preservation"): 0.08,
}
_GEOPOLITICS_DELTAS: dict[tuple[str, str], float] = {
    ("geopolitical_competition", "race_intensity"): 0.14,
    ("technological_concentration", "open_source_viability"): -0.08,
}
_ECONOMIC_DELTAS: dict[tuple[str, str], float] = {
    ("economic_transformation", "automation_displacement"): 0.14,
    ("human_ai_relationship", "societal_trust"): -0.05,
}
_CAPABILITY_DELTAS: dict[tuple[str, str], float] = {
    ("ai_capability_progression", "recursive_self_improvement_rate"): 0.14,
    ("technological_development", "algorithmic_efficiency_gain"): 0.10,
    ("ai_architecture", "agentic_autonomy"): 0.08,
}

_CLASSIFICATION_DELTAS: dict[str, dict[tuple[str, str], float]] = {
    "alignment_safety": _ALIGNMENT_DELTAS,
    "alignment_and_safety": _ALIGNMENT_DELTAS,
    "compute_hardware": _COMPUTE_DELTAS,
    "compute_and_hardware": _COMPUTE_DELTAS,
    "governance_policy": _GOVERNANCE_DELTAS,
    "governance_and_policy": _GOVERNANCE_DELTAS,
    "geopolitics_security": _GEOPOLITICS_DELTAS,
    "geopolitics_and_security": _GEOPOLITICS_DELTAS,
    "economic_labor": _ECONOMIC_DELTAS,
    "economic_and_labor": _ECONOMIC_DELTAS,
    "ai_capability": _CAPABILITY_DELTAS,
    "capability_scaling": _CAPABILITY_DELTAS,
}

# Categories without an approved existing delta are explicitly mapped to `none` (no-delta) in one place.
_EXPLICIT_NO_DELTA_CATEGORIES: frozenset[str] = frozenset(
    {
        "algorithmic_efficiency",
        "ai_autonomy_and_agency",
        "interpretability_and_control",
        "deception_and_oversight",
        "open_source_and_proliferation",
        "energy_and_infrastructure",
        "bio_and_cyber_risk",
        "public_attention_and_trust",
        "forecasting_and_timelines",
        "unclassified",
    }
)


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
    def _is_against_signal(sig: dict[str, Any]) -> bool:
        meta = sig.get("metadata") if isinstance(sig.get("metadata"), dict) else {}
        direction = (
            str(sig.get("evidence_direction") or meta.get("evidence_direction") or "")
            .strip()
            .lower()
        )
        if direction == "against":
            return True
        return "counter_evidence" in str(sig.get("classification") or "").lower()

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
                (
                    0.5
                    if s.get("relevance_score") is None
                    else float(s["relevance_score"])
                ),
                (
                    0.5
                    if s.get("confidence_score") is None
                    else float(s["confidence_score"])
                ),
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

        if conc["market_structure"] == "monopoly" and conc["frontier_actor_count"] > 2:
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

    def _resolve_influence_settings(
        self,
        *,
        influence_enabled: Optional[bool] = None,
        influence_strength: Optional[float] = None,
        categorical_overrides: Optional[bool] = None,
        influence_model_version: Optional[str] = None,
    ) -> dict[str, Any]:
        enabled = (
            bool(influence_enabled)
            if influence_enabled is not None
            else bool(self.config.get("evidence_influence.enabled", True))
        )
        strength = float(
            influence_strength
            if influence_strength is not None
            else self.config.get("evidence_influence.strength", 1.0)
        )
        strength = max(0.0, min(2.0, strength))
        cat_overrides = (
            bool(categorical_overrides)
            if categorical_overrides is not None
            else bool(self.config.get("evidence_influence.categorical_overrides", True))
        )
        version = str(
            influence_model_version
            or self.config.get("evidence_influence.model_version", "influence-v1.0")
        )
        return {
            "model_version": version,
            "enabled": enabled,
            "strength": strength,
            "categorical_overrides": cat_overrides,
        }

    def generate_parameters(
        self,
        random_seed: Optional[int] = None,
        signals: Optional[Sequence[dict[str, Any]]] = None,
        classification: Optional[str] = None,
        source_name: Optional[str] = None,
        min_relevance: Optional[float] = None,
        max_signals: Optional[int] = None,
        evidence_weight: Optional[float] = None,
        influence_enabled: Optional[bool] = None,
        influence_strength: Optional[float] = None,
        categorical_overrides: Optional[bool] = None,
        influence_model_version: Optional[str] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Generate a parameter configuration shaped by relevant signals."""
        rng = self._create_rng(random_seed)
        influence_settings = self._resolve_influence_settings(
            influence_enabled=influence_enabled,
            influence_strength=influence_strength,
            categorical_overrides=categorical_overrides,
            influence_model_version=influence_model_version,
        )
        self._last_influence_settings = dict(influence_settings)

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

        if selected and influence_settings["enabled"]:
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
                if self._is_against_signal(sig):
                    continue
                for domain_key, domain_deltas in _CLASSIFICATION_DELTAS.items():
                    if domain_key in label:
                        for path, delta in domain_deltas.items():
                            deltas[path] += delta * sig_weight

            domain_scores: dict[str, float] = {
                "alignment": 0.0,
                "compute": 0.0,
                "governance": 0.0,
                "geopolitics": 0.0,
                "economic": 0.0,
                "capability": 0.0,
            }
            for sig in selected:
                if self._is_against_signal(sig):
                    continue
                rel_raw = sig.get("relevance_score")
                conf_raw = sig.get("confidence_score")
                rel = 0.5 if rel_raw is None else float(rel_raw)
                conf = 0.7 if conf_raw is None else float(conf_raw)
                sig_w = max(0.05, rel * max(0.1, conf))
                lbl = str(sig.get("classification") or "").lower()
                if "alignment" in lbl:
                    domain_scores["alignment"] += sig_w
                if "compute" in lbl or "hardware" in lbl:
                    domain_scores["compute"] += sig_w
                if "governance" in lbl or "policy" in lbl:
                    domain_scores["governance"] += sig_w
                if "geopolitic" in lbl or "security" in lbl:
                    domain_scores["geopolitics"] += sig_w
                if "economic" in lbl or "labor" in lbl:
                    domain_scores["economic"] += sig_w
                if "capability" in lbl:
                    domain_scores["capability"] += sig_w

            counter_weight = sum(
                max(
                    0.05,
                    (
                        0.5
                        if s.get("relevance_score") is None
                        else float(s["relevance_score"])
                    )
                    * max(
                        0.1,
                        (
                            0.7
                            if s.get("confidence_score") is None
                            else float(s["confidence_score"])
                        ),
                    ),
                )
                for s in selected
                if self._is_against_signal(s)
            )
            # counter_evidence attenuates (reduces, never increases) shifts from other categories
            attenuation = (
                max(0.0, 1.0 - (counter_weight / max(1e-9, total_weight)))
                if total_weight > 0.0
                else 1.0
            )
            eff_strength = (
                weight_factor * float(influence_settings["strength"]) * attenuation
            )
            if total_weight > 0.0 and eff_strength > 0.0:
                for path, weighted_delta in deltas.items():
                    section, field_name = path
                    adjusted = float(params[section][field_name]) + (
                        (weighted_delta / total_weight) * eff_strength
                    )
                    params[section][field_name] = self._clamp_unit(adjusted)

                # Signal-driven horizon_years shift
                accel_share = (
                    domain_scores["capability"]
                    + domain_scores["compute"]
                    + domain_scores["geopolitics"]
                ) / total_weight
                safety_share = (
                    domain_scores["alignment"] + domain_scores["governance"]
                ) / total_weight
                horizon_shift = round((safety_share - accel_share) * 4.0 * eff_strength)
                base_h = int(params["ai_capability_progression"]["horizon_years"])
                params["ai_capability_progression"]["horizon_years"] = max(
                    1, min(50, base_h + horizon_shift)
                )

                # Categorical regime priors driven by dominant signal domain
                if influence_settings["categorical_overrides"] and eff_strength >= 0.35:
                    dominant = max(domain_scores, key=lambda k: domain_scores[k])
                    if domain_scores[dominant] > 0.0:
                        if dominant in ("capability", "compute"):
                            params["ai_capability_progression"]["pace"] = "rapid"
                            params["technological_development"][
                                "compute_scaling"
                            ] = "exponential"
                        elif dominant == "governance":
                            params["governance_regime"][
                                "regulatory_model"
                            ] = "international_treaty"
                            params["governance_regime"][
                                "international_coordination"
                            ] = "global_consensus"
                        elif dominant == "alignment":
                            params["alignment_and_control"][
                                "corrigibility"
                            ] = "verified_corrigible"
                        elif dominant == "geopolitics":
                            params["geopolitical_competition"]["polarity"] = "bipolar"
                        elif dominant == "economic":
                            params["technological_concentration"][
                                "market_structure"
                            ] = "competitive_ecosystem"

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

        influence_settings = self._resolve_influence_settings(
            influence_enabled=kwargs.get("influence_enabled"),
            influence_strength=kwargs.get("influence_strength"),
            categorical_overrides=kwargs.get("categorical_overrides"),
            influence_model_version=kwargs.get("influence_model_version"),
        )
        extra_meta = dict(metadata) if metadata else {}
        extra_meta["influencing_signal_ids"] = signal_ids
        extra_meta["signal_count"] = len(signal_ids)
        extra_meta["influence_model"] = influence_settings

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
