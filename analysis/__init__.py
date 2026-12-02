"""Read-only comparative, provenance, and evolutionary analysis package for OASIOS."""

from analysis.parameter_analysis import (
    compare_parameter_regimes,
    extract_numeric_and_categorical,
    flatten_parameters,
    load_parameter_records,
    summarize_categorical,
    summarize_numeric,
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

__all__ = [
    # parameter_analysis
    "compare_parameter_regimes",
    "extract_numeric_and_categorical",
    "flatten_parameters",
    "load_parameter_records",
    "summarize_categorical",
    "summarize_numeric",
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
]
