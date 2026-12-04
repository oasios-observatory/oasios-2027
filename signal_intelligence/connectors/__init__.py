"""OASIOS external weak-signal connectors."""

from signal_intelligence.connectors.arxiv import ArXivConnector
from signal_intelligence.connectors.base import BaseConnector, ConnectorError
from signal_intelligence.connectors.feeds import FeedConnector
from signal_intelligence.connectors.github import GitHubConnector
from signal_intelligence.connectors.huggingface import HuggingFaceConnector

__all__ = [
    "ArXivConnector",
    "BaseConnector",
    "ConnectorError",
    "FeedConnector",
    "GitHubConnector",
    "HuggingFaceConnector",
]
