"""Read-only comparative, provenance, evolutionary, diversity, and novelty analysis package."""

from analysis.analysis_manager import AnalysisManager
from analysis.comparative_analysis import compare_cohorts
from analysis.diversity_analysis import (
    compute_numeric_spread,
    compute_regime_diversity,
    shannon_entropy,
)
from analysis.evidence_analysis import (
    analyze_seed200_cold_ablations,
    compute_parameter_delta,
    load_evidence_records,
    summarize_provenance,
)
from analysis.evolutionary_analysis import (
    analyze_evolutionary_runs,
    extract_fitness_curve,
    extract_lineage_records,
    summarize_candidate_scores,
)
from analysis.novelty_analysis import score_parameter_novelty
from analysis.parameter_analysis import (
    compare_parameter_regimes,
    extract_numeric_and_categorical,
    flatten_parameters,
    load_parameter_records,
    summarize_categorical,
    summarize_numeric,
)

__all__ = [
    # analysis_manager
    "AnalysisManager",
    # comparative_analysis
    "compare_cohorts",
    # diversity_analysis
    "compute_numeric_spread",
    "compute_regime_diversity",
    "shannon_entropy",
    # evidence_analysis
    "analyze_seed200_cold_ablations",
    "compute_parameter_delta",
    "load_evidence_records",
    "summarize_provenance",
    # evolutionary_analysis
    "analyze_evolutionary_runs",
    "extract_fitness_curve",
    "extract_lineage_records",
    "summarize_candidate_scores",
    # novelty_analysis
    "score_parameter_novelty",
    # parameter_analysis
    "compare_parameter_regimes",
    "extract_numeric_and_categorical",
    "flatten_parameters",
    "load_parameter_records",
    "summarize_categorical",
    "summarize_numeric",
]
