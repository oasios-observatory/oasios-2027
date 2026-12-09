"""Signal exploration, scraping, and trend visualization view."""

from __future__ import annotations

import json
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Optional, Sequence

from interface import ServiceContext
from interface.banners import render_active_banners
from interface.ui_guides import render_page_guide
from signal_intelligence.connectors import (
    ArXivConnector,
    CAISIConnector,
    CongressGovConnector,
    CrossrefConnector,
    EIAConnector,
    EpochAIConnector,
    EurLexConnector,
    FederalRegisterConnector,
    FeedConnector,
    ForecastingConnector,
    GDELTConnector,
    GitHubConnector,
    HuggingFaceConnector,
    IEAConnector,
    METRConnector,
    NISTConnector,
    OECDAIConnector,
    OpenAlexConnector,
    OpenReviewConnector,
    PatentsViewConnector,
    SECEdgarConnector,
    SemanticScholarConnector,
    StanfordAIIndexConnector,
    UKAISIConnector,
    USGSConnector,
    USPTOConnector,
    WikipediaPageviewsConnector,
    coverage_report_by_source,
)
from signal_intelligence.connectors.source_registry import SourceRegistry
from signal_intelligence.scraper import SignalScraper
from signal_intelligence.signal_analyzer import SignalAnalyzer
from signal_intelligence.signal_manager import SignalIntelligenceManager
from signal_intelligence.trend_detector import TrendDetector
from signal_intelligence.weak_signal_analytics import analyze_weak_signals

_DEFAULT_FEEDS_PATH = Path(__file__).resolve().parent.parent / "config" / "feeds.json"


def load_feed_catalog(feeds_path: Optional[Path] = None) -> dict[str, Any]:
    """Load categorized RSS/web feed presets and sources from config/feeds.json."""
    path = Path(feeds_path) if feeds_path is not None else _DEFAULT_FEEDS_PATH
    if not path.exists():
        return {
            "category": "AI_AGI_ASI",
            "description": "",
            "presets": {"Custom URLs Only": []},
            "sources": [],
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {
            "category": "AI_AGI_ASI",
            "description": "",
            "presets": {"Custom URLs Only": []},
            "sources": [],
        }
    return data


def save_custom_feed(
    name: str,
    url: str,
    focus: Sequence[str] = (),
    preset: str = "Custom Feeds",
    feeds_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Add or update a custom feed in config/feeds.json so it persists in the menu."""
    clean_name = str(name or "").strip()
    clean_url = str(url or "").strip()
    if not clean_name or not clean_url:
        raise ValueError("Both feed name and URL are required.")

    path = Path(feeds_path) if feeds_path is not None else _DEFAULT_FEEDS_PATH
    catalog = load_feed_catalog(path)
    sources = list(catalog.get("sources") or [])
    focus_list = [str(f).strip() for f in focus if str(f).strip()]

    existing = next(
        (
            s
            for s in sources
            if s.get("name") == clean_name or s.get("url") == clean_url
        ),
        None,
    )
    entry = {"name": clean_name, "url": clean_url, "focus": focus_list}
    if existing is not None:
        existing.update(entry)
    else:
        sources.append(entry)
    catalog["sources"] = sources

    presets = dict(catalog.get("presets") or {})
    for target_preset in ("All AI_AGI_ASI Sources", preset):
        if target_preset:
            plist = list(presets.get(target_preset) or [])
            if clean_name not in plist:
                plist.append(clean_name)
            presets[target_preset] = plist
    catalog["presets"] = presets

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
    return entry


def resolve_preset_feed_urls(
    preset_name: str,
    *,
    selected_sources: Optional[Sequence[str]] = None,
    custom_urls: Optional[Sequence[str]] = None,
    catalog: Optional[dict[str, Any]] = None,
) -> list[str]:
    """Resolve deduplicated feed URLs from a preset, selected source names, and custom URLs."""
    cat = catalog if catalog is not None else load_feed_catalog()
    by_name = {
        str(s["name"]): str(s["url"])
        for s in (cat.get("sources") or [])
        if isinstance(s, dict) and s.get("name") and s.get("url")
    }
    if selected_sources is not None:
        names = list(selected_sources)
    else:
        names = list((cat.get("presets") or {}).get(preset_name) or [])

    urls: list[str] = []
    seen: set[str] = set()
    for name in names:
        u = by_name.get(str(name))
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
    for raw_u in custom_urls or ():
        u = str(raw_u).strip()
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def load_signals_overview(
    ctx: ServiceContext,
    *,
    classification_filter: Optional[str] = None,
    source_filter: Optional[str] = None,
    min_relevance: float = 0.0,
    reviewed_only: bool = False,
    include_excluded: bool = False,
) -> dict[str, Any]:
    """Load filtered signals and summary distributions."""
    all_signals = ctx.signals.get_all(
        include_excluded=include_excluded,
        reviewed_only=reviewed_only,
    )

    classifications = sorted(
        {str(s.get("classification")) for s in all_signals if s.get("classification")}
    )
    sources = sorted(
        {str(s.get("source_name")) for s in all_signals if s.get("source_name")}
    )

    filtered: list[dict[str, Any]] = []
    filtered_raw: list[dict[str, Any]] = []
    class_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()

    for sig in all_signals:
        rel = float(sig.get("relevance_score") or 0.0)
        if rel < min_relevance:
            continue
        if (
            classification_filter
            and classification_filter != "all"
            and sig.get("classification") != classification_filter
        ):
            continue
        if (
            source_filter
            and source_filter != "all"
            and sig.get("source_name") != source_filter
        ):
            continue

        from analysis.canonical_counts import resolve_taxonomy_category

        cls_name = resolve_taxonomy_category(sig.get("classification"))
        src_name = str(sig.get("source_name") or "unknown")
        class_counts[cls_name] += 1
        source_counts[src_name] += 1

        sig_dict = dict(sig)
        if "source" not in sig_dict:
            sig_dict["source"] = src_name
        filtered_raw.append(sig_dict)
        filtered.append(
            {
                "id": str(sig["id"]),
                "title": sig.get("title"),
                "classification": cls_name,
                "source_name": src_name,
                "signal_type": sig.get("signal_type"),
                "relevance_score": rel,
                "classification_confidence": float(
                    sig.get("classification_confidence")
                    if sig.get("classification_confidence") is not None
                    else (sig.get("confidence_score") or 0.0)
                ),
                "review_status_at_collection": sig.get("review_status_at_collection")
                or "unreviewed",
                "source_url": sig.get("source_url"),
                "collected_at": sig.get("collected_at"),
            }
        )

    analyzer = SignalAnalyzer(config=ctx.config)
    trend_detector = TrendDetector(config=ctx.config)
    analysis_summary = analyzer.analyze(filtered_raw).to_dict()
    trends = [
        t.to_dict() for t in trend_detector.detect_trends(filtered_raw, max_trends=10)
    ]

    weak_analytics = analyze_weak_signals(filtered_raw)

    from analysis.canonical_counts import get_canonical_signal_counts

    canon_sig = get_canonical_signal_counts(ctx, reviewed_only=reviewed_only)
    return {
        "total_count": canon_sig["total"],
        "corroborated_groups": canon_sig["corroborated_groups"],
        "filtered_count": len(filtered),
        "available_classifications": classifications,
        "available_sources": sources,
        "classification_counts": dict(class_counts),
        "source_counts": dict(source_counts),
        "analysis_summary": analysis_summary,
        "trends": trends,
        "weak_signal_analytics": weak_analytics,
        "source_coverage": coverage_report_by_source(filtered_raw),
        "tool_health": {
            "weekly_coverage": (
                ctx.collection.get_weekly_coverage(weeks=8)
                if hasattr(ctx, "collection") and ctx.collection is not None
                else []
            ),
            "open_alerts": (
                ctx.collection.get_alerts(status="open")
                if hasattr(ctx, "collection") and ctx.collection is not None
                else []
            ),
        },
        "signals": filtered,
    }


def run_signal_scrape(
    ctx: ServiceContext,
    *,
    source: str = "github",
    query: str = "AI alignment safety evaluation",
    feed_urls: Optional[list[str]] = None,
    max_items: int = 10,
    allow_unreviewed: bool = False,
) -> dict[str, Any]:
    """Collect and persist signals from a connector or seed records."""
    registry = SourceRegistry()
    source_key = source.strip().lower()
    if source_key != "seed_records":
        reg_key = "tech_feed" if source_key == "feeds" else source_key
        registry.assert_allowed(reg_key, allow_unreviewed=allow_unreviewed)

    scraper = SignalScraper(config=ctx.config, logger_manager=ctx.logger_manager)
    sig_mgr = SignalIntelligenceManager(
        database=ctx.database,
        signal_repository=ctx.signals,
        parameter_repository=ctx.parameters,
        scenario_repository=ctx.scenarios,
        config=ctx.config,
        logger_manager=ctx.logger_manager,
        scraper=scraper,
    )

    if source_key == "seed_records":
        records_to_process = [
            {
                "title": "Frontier AI Oversight Benchmark",
                "summary": "Evaluation of alignment, safety evals, and capability scaling regimes.",
                "source": "arxiv",
                "signal_type": "research",
            },
            {
                "title": "Open Weights Compute Governance Update",
                "summary": "Policy and compute-threshold tracking across frontier training runs.",
                "source": "policy_feed",
                "signal_type": "governance",
            },
        ]
    else:
        if source_key == "github":
            connector: Any = GitHubConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "arxiv":
            connector = ArXivConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "huggingface":
            connector = HuggingFaceConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "feeds":
            connector = FeedConnector(
                feed_urls=feed_urls or [],
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "openalex":
            connector = OpenAlexConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "epoch_ai":
            connector = EpochAIConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "federal_register":
            connector = FederalRegisterConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "sec_edgar":
            connector = SECEdgarConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key in ("metaculus", "manifold"):
            connector = ForecastingConnector(
                platform=source_key,
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "wikipedia_pageviews":
            connector = WikipediaPageviewsConnector(
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "metr":
            connector = METRConnector(
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "nist":
            connector = NISTConnector(
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "uk_aisi":
            connector = UKAISIConnector(
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "caisi":
            connector = CAISIConnector(
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "eia":
            connector = EIAConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "eur_lex":
            connector = EurLexConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "oecd_ai":
            connector = OECDAIConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "patentsview":
            connector = PatentsViewConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "uspto":
            connector = USPTOConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "congress_gov":
            connector = CongressGovConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "gdelt":
            connector = GDELTConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "openreview":
            connector = OpenReviewConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "crossref":
            connector = CrossrefConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "stanford_ai_index":
            connector = StanfordAIIndexConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "usgs":
            connector = USGSConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "iea":
            connector = IEAConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        elif source_key == "semantic_scholar":
            connector = SemanticScholarConnector(
                default_query=query,
                config=ctx.config,
                logger_manager=ctx.logger_manager,
                max_items=max_items,
            )
        else:
            raise ValueError(f"Unsupported signal source: {source!r}")

        raw_items = scraper.collect_from_connectors(
            [connector],
            query=query,
            max_items_per_connector=max_items,
        )
        records_to_process = [item.to_dict() for item in raw_items]

    result = sig_mgr.process_records(records_to_process, persist=True)
    run_id = str(uuid.uuid4())
    try:
        with ctx.database.transaction():
            registry.sync_to_database(ctx.database)
            ctx.database.execute(
                """
                INSERT INTO scrape_runs (
                    run_id, sources_json, allow_unreviewed, collected_count, persisted_count
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    json.dumps([source_key]),
                    1 if allow_unreviewed else 0,
                    int(result.get("collected_count", 0)),
                    int(result.get("persisted_count", 0)),
                ),
            )
    except Exception:
        pass
    return {
        "run_id": run_id,
        "source": source_key,
        "allow_unreviewed": allow_unreviewed,
        "collected_count": result.get("collected_count", 0),
        "unique_count": result.get("unique_count", 0),
        "persisted_count": result.get("persisted_count", 0),
        "near_duplicate_count": result.get("near_duplicate_count", 0),
        "exact_duplicate_skipped": result.get("exact_duplicate_skipped", 0),
    }


def build_signal_visualizations(data: dict[str, Any]) -> dict[str, Any]:
    """Build datasets for the 3 signal visualizations."""
    signals = data.get("signals") or []
    class_rows = [
        {"classification": k, "count": v}
        for k, v in sorted((data.get("classification_counts") or {}).items())
    ]
    source_rows = [
        {"source_name": k, "count": v}
        for k, v in sorted((data.get("source_counts") or {}).items())
    ]
    scatter_rows = [
        {
            "title": s.get("title") or s.get("id"),
            "classification": s.get("classification") or "unclassified",
            "source_name": s.get("source_name") or "unknown",
            "relevance_score": float(s.get("relevance_score") or 0.0),
            "classification_confidence": float(
                s.get("classification_confidence")
                if s.get("classification_confidence") is not None
                else (s.get("confidence_score") or 0.0)
            ),
        }
        for s in signals
    ]
    return {
        "classification_distribution": class_rows,
        "source_breakdown": source_rows,
        "relevance_confidence_scatter": scatter_rows,
    }


def _render_signal_charts(st: Any, viz: dict[str, Any]) -> None:
    """Render 3 signal visualizations using Plotly (with Streamlit native fallback)."""
    try:
        import plotly.express as px
    except ImportError:
        px = None

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("1. Classification Distribution")
        st.caption(
            "Counts collected weak signals by domain classification to show which themes dominate the current corpus."
        )
        rows = viz["classification_distribution"]
        if rows:
            if px is not None:
                fig = px.bar(
                    rows, x="classification", y="count", color="classification"
                )
                fig.update_layout(showlegend=False, margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            else:
                st.bar_chart({r["classification"]: r["count"] for r in rows})
        else:
            st.info("No classification data.")

    with c2:
        st.subheader("2. Source Breakdown")
        st.caption(
            "Shows how many signals came from each connector or feed, helping spot single-source bias."
        )
        rows = viz["source_breakdown"]
        if rows:
            if px is not None:
                fig = px.bar(rows, x="source_name", y="count", color="source_name")
                fig.update_layout(showlegend=False, margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
            else:
                st.bar_chart({r["source_name"]: r["count"] for r in rows})
        else:
            st.info("No source data.")

    st.subheader("3. Relevance vs. Classification Confidence")
    st.caption(
        "Plots signal relevance against rule-based classification confidence by category (not evidence confidence)."
    )
    scatter_rows = viz["relevance_confidence_scatter"]
    if scatter_rows:
        if px is not None:
            fig = px.scatter(
                scatter_rows,
                x="relevance_score",
                y="classification_confidence",
                color="classification",
                hover_data=["title", "source_name"],
            )
            fig.update_layout(margin=dict(t=10, b=10))
            st.plotly_chart(fig, width="stretch")
        else:
            st.scatter_chart(
                scatter_rows,
                x="relevance_score",
                y="classification_confidence",
                color="classification",
            )
    else:
        st.info("No signals to plot.")


def render(ctx: ServiceContext) -> None:
    """Render the Streamlit Signal Intelligence page."""
    import streamlit as st

    st.header("Signal Intelligence")
    render_page_guide("signals")
    render_active_banners(unreviewed_signals=ctx.signals.get_all())

    with st.expander("Run Signal Scraper", expanded=False):
        st.caption(
            "Guideline: Only reviewed OPEN sources are scraped. Respect rate limits and verify new feed presets on the Governance page."
        )
        s1, s2, s3 = st.columns(3)
        with s1:
            scrape_source = st.selectbox(
                "Source connector",
                [
                    "github",
                    "arxiv",
                    "huggingface",
                    "feeds",
                    "openalex",
                    "epoch_ai",
                    "federal_register",
                    "sec_edgar",
                    "wikipedia_pageviews",
                    "metr",
                    "nist",
                    "uk_aisi",
                    "caisi",
                    "eia",
                    "eur_lex",
                    "oecd_ai",
                    "patentsview",
                    "uspto",
                    "congress_gov",
                    "gdelt",
                    "openreview",
                    "crossref",
                    "stanford_ai_index",
                    "usgs",
                    "iea",
                    "semantic_scholar",
                    "seed_records",
                ],
                key="scrape_source",
            )
        with s2:
            scrape_query = st.text_input(
                "Search query",
                value="AI alignment safety evaluation",
                key="scrape_query",
            )
        with s3:
            max_items = int(
                st.number_input(
                    "Max items", min_value=1, max_value=50, value=10, key="scrape_max"
                )
            )

        resolved_feed_urls: list[str] = []
        if scrape_source == "feeds":
            catalog = load_feed_catalog()
            if catalog.get("description"):
                st.caption(
                    f"**{catalog.get('category', 'AI_AGI_ASI')}**: {catalog['description']}"
                )
            presets = catalog.get("presets") or {"Custom URLs Only": []}
            preset_names = list(presets.keys())
            default_preset_idx = (
                preset_names.index("Frontier Labs")
                if "Frontier Labs" in preset_names
                else 0
            )
            selected_preset = st.selectbox(
                "Topic / Source Preset",
                preset_names,
                index=default_preset_idx,
                key="scrape_feed_preset",
            )
            all_sources = catalog.get("sources") or []
            source_labels = {
                str(s["name"]): f"{s['name']} ({', '.join(s.get('focus') or [])})"
                for s in all_sources
                if isinstance(s, dict) and s.get("name")
            }
            all_names = list(source_labels.keys())
            preset_defaults = [
                n for n in (presets.get(selected_preset) or []) if n in source_labels
            ]
            selected_names = st.multiselect(
                "Sources to scrape",
                options=all_names,
                default=preset_defaults,
                format_func=lambda n: source_labels.get(n, n),
                key="scrape_feed_sources",
            )
            feed_urls_raw = st.text_area(
                "Additional / Custom Feed URLs (comma or newline separated)",
                value="",
                height=68,
                key="scrape_feed_urls",
            )
            custom_list = [
                u.strip()
                for part in feed_urls_raw.splitlines()
                for u in part.split(",")
                if u.strip()
            ]
            resolved_feed_urls = resolve_preset_feed_urls(
                selected_preset,
                selected_sources=selected_names,
                custom_urls=custom_list,
                catalog=catalog,
            )

            with st.container():
                st.caption(
                    "Add a new RSS/Atom/web feed to save it into the preset menu:"
                )
                af1, af2, af3 = st.columns([2, 3, 2])
                with af1:
                    new_feed_name = st.text_input("New feed name", key="new_feed_name")
                with af2:
                    new_feed_url = st.text_input("New feed URL", key="new_feed_url")
                with af3:
                    new_feed_focus = st.text_input(
                        "Focus tags (comma-separated)", key="new_feed_focus"
                    )
                from interface.safeguards import (
                    assert_writable_db,
                    is_demo_db,
                    require_acting_person,
                    require_confirmation,
                )

                feed_actor = st.text_input(
                    "Acting person's name (required)", value="", key="add_feed_actor"
                )
                feed_confirm = st.checkbox(
                    "Confirm: add feed to config/feeds.json", key="add_feed_confirm"
                )
                if st.button(
                    "Add Feed to Presets",
                    key="add_feed_btn",
                    disabled=is_demo_db(ctx.db_path),
                ):
                    try:
                        assert_writable_db(ctx.db_path)
                        require_acting_person(feed_actor, "adding a feed preset")
                        require_confirmation(feed_confirm, "adding a feed preset")
                    except Exception as exc:
                        st.error(str(exc))
                        return
                    try:
                        added = save_custom_feed(
                            new_feed_name,
                            new_feed_url,
                            focus=[
                                t.strip()
                                for t in new_feed_focus.split(",")
                                if t.strip()
                            ],
                        )
                        st.success(
                            f"Added feed '{added['name']}' ({added['url']}) to config/feeds.json."
                        )
                    except Exception as exc:
                        st.error(f"Could not add feed: {exc}")

        allow_unreviewed_scrape = st.checkbox(
            "Allow unreviewed / conditional sources (exploratory only)",
            value=False,
            key="scrape_allow_unreviewed",
        )
        from interface.safeguards import (
            assert_writable_db,
            is_demo_db,
            require_acting_person,
            require_confirmation,
        )

        scrape_actor = st.text_input(
            "Acting person's name (required)", value="", key="scrape_actor"
        )
        scrape_confirm = st.checkbox(
            "Confirm: scrape and ingest signals", key="scrape_confirm"
        )
        if st.button("Scrape & Ingest Signals", disabled=is_demo_db(ctx.db_path)):
            try:
                assert_writable_db(ctx.db_path)
                require_acting_person(scrape_actor, "scraping and ingesting signals")
                require_confirmation(scrape_confirm, "scraping and ingesting signals")
            except Exception as exc:
                st.error(str(exc))
                return
            with st.spinner(f"Scraping signals from {scrape_source}..."):
                try:
                    feed_urls = resolved_feed_urls
                    scrape_res = run_signal_scrape(
                        ctx,
                        source=scrape_source,
                        query=scrape_query.strip(),
                        feed_urls=feed_urls or None,
                        max_items=max_items,
                        allow_unreviewed=allow_unreviewed_scrape,
                    )
                    st.success(
                        f"Scraped {scrape_res['collected_count']} items from {scrape_res['source']}: "
                        f"persisted={scrape_res['persisted_count']}, "
                        f"near_dups={scrape_res['near_duplicate_count']}, "
                        f"exact_dups={scrape_res['exact_duplicate_skipped']}"
                    )
                except Exception as exc:
                    st.error(f"Signal scraping failed: {exc}")

    baseline = load_signals_overview(ctx)

    c1, c2, c3 = st.columns(3)
    with c1:
        cls_filter = st.selectbox(
            "Classification",
            ["all"] + baseline["available_classifications"],
            key="sig_cls_filter",
        )
    with c2:
        src_filter = st.selectbox(
            "Source",
            ["all"] + baseline["available_sources"],
            key="sig_src_filter",
        )
    with c3:
        min_rel = float(
            st.slider("Minimum relevance", 0.0, 1.0, 0.0, 0.05, key="sig_min_rel")
        )

    data = load_signals_overview(
        ctx,
        classification_filter=cls_filter,
        source_filter=src_filter,
        min_relevance=min_rel,
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Total Signals", data["total_count"])
    m2.metric("Filtered Signals", data["filtered_count"])
    m3.metric("Distinct Sources", len(data["source_counts"]))

    viz = build_signal_visualizations(data)
    _render_signal_charts(st, viz)

    st.subheader("Emerging Signal Trends")
    st.caption(
        "Highlights recurring terms and mean relevance across the filtered signal corpus "
        "to surface dominant themes before evidence-based parameter generation."
    )
    trends = data.get("trends") or []
    if trends:
        st.dataframe(trends, width="stretch")
    else:
        st.info(
            "No recurring trends meet the minimum occurrence threshold for the current filter."
        )

    wsa = data.get("weak_signal_analytics") or {}
    st.subheader("Weak-Signal Analytics & Topic Rankings")
    scurve = wsa.get("scurve") or {}
    distinct_dates = len(wsa.get("timeline_counts") or {})
    if distinct_dates < 5:
        st.caption(
            f"Ranks emerging topics by novelty, growth, source diversity, and credibility. "
            f"Signal Collection Curve (ingestion timing): insufficient distinct collection dates "
            f"(n={distinct_dates} < 5 minimum); curve fit and R² omitted."
        )
    else:
        st.caption(
            f"Ranks emerging topics by novelty, growth, source diversity, and credibility. "
            f"Signal Collection Curve (collection-date ingestion-timing proxy across n={distinct_dates} dates, "
            f"not a real-world publication S-curve): stage=`{scurve.get('stage', 'embryonic')}`, "
            f"R²={scurve.get('r2', 0.0)} (high uncertainty)."
        )
    if wsa.get("ranked_topics"):
        st.dataframe(wsa["ranked_topics"], width="stretch")

    st.subheader("Auditable Signal Strength Scores")
    st.caption(
        "Weighted breakdown of each signal's relevance, source credibility, recency, and corroboration score."
    )
    if wsa.get("audited_signals"):
        st.dataframe(wsa["audited_signals"], width="stretch")

    if data.get("source_coverage"):
        st.subheader("Source Coverage & Corroboration Report")
        st.caption(
            "Counts signals per reviewed source and flags multi-source corroboration vs. single-source concentration."
        )
        st.dataframe(data["source_coverage"], width="stretch")

    st.subheader("Signals Table")
    st.caption(
        "Individual collected signals matching the active filters above (title, source, classification, relevance, and confidence)."
    )
    st.dataframe(data["signals"], width="stretch")

    st.subheader("Tool Health: Collection Coverage & Open Alerts")
    st.caption(
        "Operational scraper telemetry (kept separate from world signal indicators): "
        "weekly items per source, anomaly flags, recorded source events, and open alerts."
    )
    tool_health = data.get("tool_health") or {}
    weekly_cov = tool_health.get("weekly_coverage") or []
    if weekly_cov:
        st.dataframe(weekly_cov, width="stretch")
    else:
        st.info("No scheduled collection runs recorded yet.")
    open_alerts = tool_health.get("open_alerts") or []
    if open_alerts:
        st.warning(f"{len(open_alerts)} open collection alert(s)")
        st.dataframe(open_alerts, width="stretch")
    else:
        st.success("No open collection alerts.")
