"""OASIOS external weak-signal connectors."""

from signal_intelligence.connectors.arxiv import ArXivConnector
from signal_intelligence.connectors.base import BaseConnector, ConnectorError
from signal_intelligence.connectors.credibility import (
    ASI_TAXONOMY_CATEGORIES,
    classify_asi_taxonomy,
    compute_story_fingerprint,
    count_corroboration_by_group,
    coverage_report_by_source,
    tag_signal_credibility,
    to_raw_item,
)
from signal_intelligence.connectors.epoch_ai import EpochAIConnector
from signal_intelligence.connectors.extended_sources import (
    CongressGovConnector,
    CrossrefConnector,
    EIAConnector,
    EurLexConnector,
    GDELTConnector,
    IEAConnector,
    OECDAIConnector,
    OpenReviewConnector,
    PatentsViewConnector,
    SemanticScholarConnector,
    StanfordAIIndexConnector,
    USGSConnector,
    USPTOConnector,
)
from signal_intelligence.connectors.federal_register import FederalRegisterConnector
from signal_intelligence.connectors.feeds import FeedConnector
from signal_intelligence.connectors.forecasting import ForecastingConnector
from signal_intelligence.connectors.github import GitHubConnector
from signal_intelligence.connectors.huggingface import HuggingFaceConnector
from signal_intelligence.connectors.openalex import OpenAlexConnector
from signal_intelligence.connectors.public_reports import (
    CAISIConnector,
    METRConnector,
    NISTConnector,
    UKAISIConnector,
)
from signal_intelligence.connectors.safe_base import SafeRegistryConnector
from signal_intelligence.connectors.sec_edgar import SECEdgarConnector
from signal_intelligence.connectors.source_registry import (
    SourceAccessError,
    SourceRegistry,
    SourceRegistryEntry,
)
from signal_intelligence.connectors.wikipedia_pageviews import (
    WikipediaPageviewsConnector,
)

__all__ = [
    "ASI_TAXONOMY_CATEGORIES",
    "ArXivConnector",
    "BaseConnector",
    "CAISIConnector",
    "CongressGovConnector",
    "ConnectorError",
    "CrossrefConnector",
    "EIAConnector",
    "EpochAIConnector",
    "EurLexConnector",
    "FederalRegisterConnector",
    "FeedConnector",
    "ForecastingConnector",
    "GDELTConnector",
    "GitHubConnector",
    "HuggingFaceConnector",
    "IEAConnector",
    "METRConnector",
    "NISTConnector",
    "OECDAIConnector",
    "OpenAlexConnector",
    "OpenReviewConnector",
    "PatentsViewConnector",
    "SECEdgarConnector",
    "SafeRegistryConnector",
    "SemanticScholarConnector",
    "SourceAccessError",
    "SourceRegistry",
    "SourceRegistryEntry",
    "StanfordAIIndexConnector",
    "UKAISIConnector",
    "USGSConnector",
    "USPTOConnector",
    "WikipediaPageviewsConnector",
    "classify_asi_taxonomy",
    "compute_story_fingerprint",
    "count_corroboration_by_group",
    "coverage_report_by_source",
    "tag_signal_credibility",
    "to_raw_item",
]
