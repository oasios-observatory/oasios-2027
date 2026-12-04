"""Tests for ethical controls, external connectors, and scraper connector collection."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from signal_intelligence.connectors import (
    ArXivConnector,
    ConnectorError,
    FeedConnector,
    GitHubConnector,
    HuggingFaceConnector,
)
from signal_intelligence.scraper import SignalScraper


ATOM_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2611.00001v1</id>
    <updated>2026-11-26T00:00:00Z</updated>
    <published>2026-11-26T00:00:00Z</published>
    <title>Scalable Oversight for Frontier Reasoning Systems</title>
    <summary>We study oversight bottlenecks and alignment guarantees.</summary>
    <author><name>A. Researcher</name></author>
    <category term="cs.AI"/>
  </entry>
</feed>
"""

RSS_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>AI Lab Notes</title>
    <item>
      <title>Compute Scaling and Governance</title>
      <link>https://example.org/posts/compute-scaling</link>
      <description><![CDATA[<p>Analysis of <b>compute clusters</b> and oversight.</p>]]></description>
      <pubDate>Thu, 26 Nov 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


def test_arxiv_atom_parsing_and_records():
    conn = ArXivConnector(min_request_interval=0.0, respect_robots=False)
    items = conn.parse_atom_xml(ATOM_SAMPLE, max_items=5)
    assert len(items) == 1
    assert items[0].source == "arxiv"
    assert items[0].title == "Scalable Oversight for Frontier Reasoning Systems"
    assert items[0].metadata["categories"] == ["cs.AI"]


def test_github_and_huggingface_from_records():
    gh = GitHubConnector(min_request_interval=0.0, respect_robots=False)
    gh_items = gh.from_records(
        [
            {
                "id": 42,
                "full_name": "oasios-observatory/oasios-observatory",
                "html_url": "https://github.com/oasios-observatory/oasios-observatory",
                "description": "ASI scenario research platform",
                "topics": ["asi", "scenarios"],
                "stargazers_count": 12,
                "updated_at": "2026-11-26T12:00:00Z",
            }
        ]
    )
    assert len(gh_items) == 1
    assert gh_items[0].source == "github"
    assert gh_items[0].metadata["stars"] == 12

    hf = HuggingFaceConnector(min_request_interval=0.0, respect_robots=False)
    hf_items = hf.from_records(
        [
            {
                "id": "org/reasoning-model-7b",
                "pipeline_tag": "text-generation",
                "tags": ["reasoning", "safetensors"],
                "likes": 88,
                "lastModified": "2026-11-26T12:00:00Z",
            }
        ]
    )
    assert len(hf_items) == 1
    assert hf_items[0].source == "huggingface"
    assert "reasoning" in hf_items[0].content


def test_feed_rss_and_html_fallback():
    feed = FeedConnector(min_request_interval=0.0, respect_robots=False)
    rss_items = feed.parse_feed_xml(RSS_SAMPLE, feed_url="https://example.org/rss.xml")
    assert len(rss_items) == 1
    assert rss_items[0].content == "Analysis of compute clusters and oversight."

    html_items = feed.parse_html_page(
        "<html><head><title>Lab Dispatch</title></head><body><p>Longer paragraph with enough words for signal extraction.</p></body></html>",
        page_url="https://example.org/dispatch",
    )
    assert len(html_items) == 1
    assert html_items[0].title == "Lab Dispatch"


def test_robots_blocks_disallowed_url():
    conn = FeedConnector(
        feed_urls=["https://example.org/private/secret.xml"],
        min_request_interval=0.0,
        respect_robots=True,
    )
    robots_txt = "User-agent: *\nDisallow: /private/\n"
    with patch.object(conn, "_get_robots_parser") as mock_robots:
        from urllib.robotparser import RobotFileParser

        rp = RobotFileParser()
        rp.set_url("https://example.org/robots.txt")
        rp.parse(robots_txt.splitlines())
        mock_robots.return_value = rp

        with pytest.raises(ConnectorError, match="Disallowed by robots.txt"):
            conn.fetch_text("https://example.org/private/secret.xml")


def test_scraper_collect_from_connectors_handles_failure_gracefully():
    scraper = SignalScraper()
    ok_conn = ArXivConnector(min_request_interval=0.0, respect_robots=False)
    expected_items = ok_conn.parse_atom_xml(ATOM_SAMPLE)

    class FailingConnector:
        source_name = "broken_source"

        def fetch_items(self, query=None, max_items=None):
            raise ConnectorError("simulated upstream failure")

    with patch.object(ok_conn, "fetch_items", return_value=expected_items):
        collected = scraper.collect_from_connectors(
            [FailingConnector(), ok_conn],
            query="alignment",
            max_items_per_connector=3,
            continue_on_error=True,
        )

    assert len(collected) == 1
    assert collected[0].source == "arxiv"


@pytest.mark.skipif(
    os.environ.get("RUN_LIVE_CONNECTOR_TESTS") != "1",
    reason="Set RUN_LIVE_CONNECTOR_TESTS=1 to run live network smoke checks.",
)
def test_live_arxiv_smoke():
    conn = ArXivConnector(min_request_interval=3.0)
    items = conn.fetch_items(query="cat:cs.AI", max_items=2)
    assert len(items) >= 1
    assert items[0].title
