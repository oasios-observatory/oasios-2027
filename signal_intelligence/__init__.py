"""OASIOS Signal Intelligence Package."""

from signal_intelligence.duplicate_detector import DuplicateMatch, NearDuplicateDetector
from signal_intelligence.relevance_scorer import RelevanceAssessment, RelevanceScorer
from signal_intelligence.scraper import RawCollectedItem, ScraperError, SignalScraper
from signal_intelligence.signal_analyzer import SignalAnalysisSummary, SignalAnalyzer
from signal_intelligence.signal_classifier import (
    ClassificationResult,
    SignalClassifier,
)
from signal_intelligence.signal_extractor import SignalExtractionError, SignalExtractor
from signal_intelligence.signal_manager import SignalIntelligenceManager
from signal_intelligence.signal_normalizer import (
    SignalNormalizationError,
    SignalNormalizer,
)
from signal_intelligence.trend_detector import DetectedTrend, TrendDetector

__all__ = [
    "ClassificationResult",
    "DetectedTrend",
    "DuplicateMatch",
    "NearDuplicateDetector",
    "RawCollectedItem",
    "RelevanceAssessment",
    "RelevanceScorer",
    "ScraperError",
    "SignalAnalysisSummary",
    "SignalAnalyzer",
    "SignalClassifier",
    "SignalExtractionError",
    "SignalExtractor",
    "SignalIntelligenceManager",
    "SignalNormalizationError",
    "SignalNormalizer",
    "SignalScraper",
    "TrendDetector",
]
