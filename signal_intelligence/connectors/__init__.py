"""OASIOS external weak-signal connectors."""

from signal_intelligence.connectors.arxiv import ArXivConnector
from signal_intelligence.connectors.base import BaseConnector, ConnectorError
from signal_intelligence.connectors.credibility import compute_story_fingerprint, tag_signal_credibility
from signal_intelligence.connectors.epoch_ai import EpochAIConnector
from signal_intelligence.connectors.federal_register import FederalRegisterConnector
from signal_intelligence.connectors.feeds import FeedConnector
from signal_intelligence.connectors.forecasting import ForecastingConnector
from signal_intelligence.connectors.github import GitHubConnector
from signal_intelligence.connectors.huggingface import HuggingFaceConnector
from signal_intelligence.connectors.openalex import OpenAlexConnector
from signal_intelligence.connectors.sec_edgar import SECEdgarConnector
from signal_intelligence.connectors.wikipedia_pageviews import WikipediaPageviewsConnector

__all__ = [
    "ArXivConnector",
    "BaseConnector",
    "ConnectorError",
    "EpochAIConnector",
    "FederalRegisterConnector",
    "FeedConnector",
    "ForecastingConnector",
    "GitHubConnector",
    "HuggingFaceConnector",
    "OpenAlexConnector",
    "SECEdgarConnector",
    "WikipediaPageviewsConnector",
    "compute_story_fingerprint",
    "tag_signal_credibility",
]
