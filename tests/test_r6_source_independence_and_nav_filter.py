"""Tests for R6: source independence mapping, nav-chrome filtering, backup guard, exclusion propagation, and provenance finding."""

from __future__ import annotations

import logging
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from ablation_suite import fetch_signal_pool
from analysis.canonical_counts import get_canonical_signal_counts
from analysis.evidence_sensitivity import run_evidence_sensitivity_study
from analysis.report_findings import evaluate_report_findings
from interface import open_services
from signal_intelligence.connectors.credibility import (
    classify_nav_chrome,
    count_corroboration_by_group,
    load_source_independence_config,
    resolve_independence_group,
    resolve_independence_source,
    tag_signal_credibility,
)
from signal_intelligence.connectors.public_reports import (
    CAISIConnector,
    METRConnector,
    NISTConnector,
    UKAISIConnector,
)
from tools.cleanup_nav_chrome import (
    _backup_and_verify_sqlite,
    audit_and_cleanup_nav_chrome,
)
from tools.extract_knowledge_graph import run_kg_extraction


def test_source_independence_config_mtime_cache_and_resolution(tmp_path: Path):
    cfg = load_source_independence_config()
    assert cfg["source_independence"] == {"caisi": "nist", "patentsview": "uspto"}
    assert resolve_independence_source("patentsview") == "uspto"
    assert resolve_independence_source("caisi") == "nist"
    assert resolve_independence_source("nist") == "nist"
    assert resolve_independence_source("arxiv") == "arxiv"
    assert resolve_independence_source("uk_aisi") == "uk_aisi"
    assert (
        resolve_independence_group("caisi:478611351c3d7e2f", source_name="caisi")
        == "nist:478611351c3d7e2f"
    )
    assert (
        resolve_independence_group("arxiv:1234567890abcdef", source_name="arxiv")
        == "arxiv:1234567890abcdef"
    )

    # mtime-based cache invalidation
    yml = tmp_path / "ind.yaml"
    yml.write_text(
        'version: "1.0"\nsource_independence:\n  caisi: nist\n', encoding="utf-8"
    )
    first = load_source_independence_config(config_path=yml)
    assert first["source_independence"] == {"caisi": "nist"}

    yml.write_text(
        'version: "1.0"\nsource_independence:\n  caisi: nist\n  foo: bar\n',
        encoding="utf-8",
    )
    # Bump mtime explicitly so fast filesystems still register a change
    st = yml.stat()
    os.utime(yml, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
    second = load_source_independence_config(config_path=yml)
    assert second["source_independence"] == {"caisi": "nist", "foo": "bar"}


def test_nist_and_caisi_share_independence_group_and_corroboration():
    title = "NIST AI RMF Generative AI Profile 2026"
    nist_tagged = tag_signal_credibility(
        {
            "title": title,
            "summary": "Official NIST AI RMF profile publication.",
            "url": "https://www.nist.gov/publications/ai-rmf-profile-2026",
            "source": "nist",
        },
        source_name="nist",
    )
    caisi_tagged = tag_signal_credibility(
        {
            "title": title,
            "summary": "Official CAISI AI RMF profile publication.",
            "url": "https://www.nist.gov/caissi/ai-rmf-profile-2026",
            "source": "caisi",
        },
        source_name="caisi",
    )
    assert nist_tagged["independence_group"] == caisi_tagged["independence_group"]
    assert nist_tagged["independence_group"].startswith("nist:")

    persisted_pair = [
        {
            "id": "sig_nist",
            "title": title,
            "source_name": "nist",
            "metadata": {
                "independence_group": "nist:abc123",
                "evidence_type": "official_evaluation",
            },
        },
        {
            "id": "sig_caisi",
            "title": title,
            "source_name": "caisi",
            "metadata": {
                "independence_group": "caisi:abc123",
                "evidence_type": "official_evaluation",
            },
        },
    ]
    corrob = count_corroboration_by_group(persisted_pair)
    assert len(corrob) == 1
    grp = next(iter(corrob.values()))
    assert grp["independent_source_count"] == 1
    assert grp["distinct_source_count"] == 1
    assert grp["corroborated"] is False
    assert grp["is_same_source_duplicate"] is True


def test_public_reports_new_caissi_urls_nreum_stripping_and_counters(caplog):
    nist_html = """
    <html>
      <head>
        <script type="text/javascript">(window.NREUM||(NREUM={})).init={"ajax":{"deny_list":["bam.nr-data.net"]}};</script>
        <style>.nav { display: none; }</style>
        <noscript>Enable JS</noscript>
        <!-- hidden HTML comment -->
      </head>
      <body>
        <a href="#main-content">Skip to main content</a>
        <a href="https://www.nist.gov/buildings-and-construction">Buildings and Construction</a>
        <a href="https://www.nist.gov/ctl">NIST CTL Research Division</a>
        <a href="https://www.nist.gov/super-intelligence">NIST Super Intelligence Standards Hub</a>
        <a href="https://www.nist.gov/ai">NIST Artificial Intelligence Portal</a>
        <a href="https://www.nist.gov/caissi/standards-roadmap-2026">CAISSI Standards and Evaluation Roadmap 2026</a>
        <a href="https://www.nist.gov/blogs/caissi-research-blog/red-teaming-benchmark">CAISSI Research Blog: Frontier Red Teaming Benchmark</a>
      </body>
    </html>
    """
    nist = NISTConnector(allow_unreviewed=True)
    nist.fetch_text = lambda url: nist_html
    items = nist.fetch_items(max_items=10)
    urls = [it.uri for it in items]
    assert "https://www.nist.gov/super-intelligence" in urls
    assert "https://www.nist.gov/ai" in urls
    assert "https://www.nist.gov/caissi/standards-roadmap-2026" in urls
    assert (
        "https://www.nist.gov/blogs/caissi-research-blog/red-teaming-benchmark" in urls
    )
    assert len(items) == 4
    assert nist.last_run_stats["links_seen"] == 7
    assert nist.last_run_stats["kept"] == 4
    assert nist.last_run_stats["rejected_by_reason"]["nav_denylist"] == 1
    assert nist.last_run_stats["rejected_by_reason"]["denied_url_path_segment"] == 1

    # NREUM script block must NEVER appear in fallback page content
    nreum_landing_html = """
    <html>
      <head>
        <title>Center for Advancing Innovation and Standards for Super Intelligence (CAISSI) | NIST</title>
        <script>(window.NREUM||(NREUM={})).init={"ajax":{"deny_list":["bam.nr-data.net"]}};</script>
        <style>body { color: #111; }</style>
        <noscript>JavaScript required</noscript>
        <!-- comment block -->
      </head>
      <body>
        <main>
          CAISSI conducts independent evaluations, measurement science, and standards development for frontier systems,
          published openly for researchers, policymakers, and international standards bodies across multiple domains.
        </main>
      </body>
    </html>
    """
    caisi = CAISIConnector(allow_unreviewed=True)
    caisi.fetch_text = lambda url: nreum_landing_html
    landing_items = caisi.fetch_items(max_items=5)
    assert len(landing_items) == 1
    assert "NREUM" not in landing_items[0].content
    assert "bam.nr-data.net" not in landing_items[0].content
    assert "JavaScript required" not in landing_items[0].content
    assert "CAISSI conducts independent evaluations" in landing_items[0].content

    # Thin landing page (only NREUM script, no substantive body) is rejected
    thin_nreum_html = """
    <html>
      <head>
        <title>Super intelligence | NIST</title>
        <script>(window.NREUM||(NREUM={})).init={"ajax":{"deny_list":["bam.nr-data.net"]}};</script>
      </head>
      <body><p>NIST</p></body>
    </html>
    """
    nist_thin = NISTConnector(allow_unreviewed=True)
    nist_thin.fetch_text = lambda url: thin_nreum_html
    assert nist_thin.fetch_items(max_items=5) == []

    # WARNING logged when every link on a page is rejected
    nav_only_html = '<html><a href="#main-content">Skip to main content</a><a href="https://www.nist.gov/ctl">Communications Technology Laboratory</a></html>'
    caisi_warn = CAISIConnector(allow_unreviewed=True)
    caisi_warn.fetch_text = lambda url: nav_only_html
    with caplog.at_level(logging.WARNING):
        assert caisi_warn.fetch_items(max_items=5) == []
    assert any("rejected all" in rec.getMessage() for rec in caplog.records)

    # Deprecated min_description_length alias still works in shared classify_nav_chrome
    is_nav, reason, field_used = classify_nav_chrome(
        title="Short",
        url="https://metr.org/research/short",
        source_name="metr",
        content="",
        filter_cfg={"min_description_length": 20, "min_content_length": 120},
    )
    assert is_nav is True
    assert reason == "short_title_and_content"
    assert field_used == "none"

    # METR & UK AISI valid reports pass
    metr = METRConnector(allow_unreviewed=True)
    metr.fetch_text = (
        lambda url: '<html><a href="https://metr.org/research/eval-2026">Autonomous Capability Evaluation Report 2026</a></html>'
    )
    assert len(metr.fetch_items(max_items=5)) == 1
    uk = UKAISIConnector(allow_unreviewed=True)
    uk.fetch_text = (
        lambda url: '<html><a href="https://www.aisi.gov.uk/work/inspect-2026">Frontier Safety Inspect Evaluation Report 2026</a></html>'
    )
    assert len(uk.fetch_items(max_items=5)) == 1


def test_cleanup_nav_chrome_backup_guard_exclusion_propagation_and_provenance(
    tmp_path: Path,
):
    fixture_src = Path(__file__).resolve().parents[1] / "data" / "fixture_oasios.db"
    test_db = tmp_path / "test_r6_prop.db"
    shutil.copy2(fixture_src, test_db)

    # Backup guard refuses overwrite
    existing_bak = tmp_path / "existing.db"
    existing_bak.write_bytes(b"placeholder")
    with pytest.raises(RuntimeError, match="overwrite"):
        _backup_and_verify_sqlite(test_db, existing_bak)

    # Backup succeeds and matches row counts
    clean_bak = tmp_path / "verified_backup.db"
    _backup_and_verify_sqlite(test_db, clean_bak)
    assert clean_bak.exists()

    con = sqlite3.connect(str(test_db))
    try:
        con.execute("""
            INSERT INTO signals (id, title, description, content, source_name, source_url, classification, relevance_score, review_status_at_collection, excluded)
            VALUES
              ('nav_caisi_1', 'Skip to main content', '', 'US CAISI public report: Skip to main content', 'caisi', 'https://www.nist.gov/aisi#main-content', 'governance_and_policy', 0.25, 'reviewed', 0),
              ('nav_nist_1', 'Communications Technology Laboratory', '', 'NIST AI Public Reports public report: Communications Technology Laboratory', 'nist', 'https://www.nist.gov/ctl', 'compute_and_hardware', 0.25, 'reviewed', 0)
            """)
        scen_row = con.execute(
            "SELECT id, parameter_set_id FROM scenarios LIMIT 1"
        ).fetchone()
        assert scen_row is not None
        scen_id, pset_id = str(scen_row[0]), str(scen_row[1])
        con.execute(
            "INSERT INTO scenario_signals (scenario_id, signal_id, relationship_description) VALUES (?, 'nav_caisi_1', 'test provenance')",
            (scen_id,),
        )
        con.execute(
            "INSERT INTO parameter_set_signals (parameter_set_id, signal_id, influence_description, influence_weight) VALUES (?, 'nav_caisi_1', 'test weight', 0.25)",
            (pset_id,),
        )
        con.commit()
    finally:
        con.close()

    # Dry-run audit uses content field
    dry = audit_and_cleanup_nav_chrome(db_path=test_db, apply=False)
    assert dry["content_field_used"].startswith("content")
    assert dry["total_nav_chrome"] >= 2

    ctx_before = open_services(db_path=str(test_db), with_ollama=False)
    try:
        counts_before = get_canonical_signal_counts(ctx_before, reviewed_only=False)
        trends_before = ctx_before.trends.get_reviewed_signal_week_rows()
        sens_before = run_evidence_sensitivity_study(ctx_before.signals.get_all())
        snap_before = ctx_before.snapshots.create_snapshot(
            label="before-excl", snapshots_dir=tmp_path / "snaps_before"
        )
        ablation_before = sum(r["signal_count"] for r in fetch_signal_pool(test_db))
        kg_before = run_kg_extraction(db_path=test_db, apply=False)
    finally:
        ctx_before.close()

    # Apply soft exclusion
    applied = audit_and_cleanup_nav_chrome(db_path=test_db, apply=True)
    assert applied["updated_count"] >= 2

    ctx_after = open_services(db_path=str(test_db), with_ollama=False)
    try:
        counts_after = get_canonical_signal_counts(ctx_after, reviewed_only=False)
        trends_after = ctx_after.trends.get_reviewed_signal_week_rows()
        sens_after = run_evidence_sensitivity_study(ctx_after.signals.get_all())
        snap_after = ctx_after.snapshots.create_snapshot(
            label="after-excl", snapshots_dir=tmp_path / "snaps_after"
        )
        ablation_after = sum(r["signal_count"] for r in fetch_signal_pool(test_db))
        kg_after = run_kg_extraction(db_path=test_db, apply=False)

        assert (
            counts_after["total"] == counts_before["total"] - applied["updated_count"]
        )
        assert len(trends_after) == len(trends_before) - applied["updated_count"]
        assert (
            sens_after["total_signals"]
            == sens_before["total_signals"] - applied["updated_count"]
        )
        assert (
            snap_after["signal_count"]
            == snap_before["signal_count"] - applied["updated_count"]
        )
        assert ablation_after == ablation_before - applied["updated_count"]
        assert (
            kg_after["signals_scanned"]
            == kg_before["signals_scanned"] - applied["updated_count"]
        )

        # Item 7: Provenance finding lists affected scenario and parameter set without modifying scenario
        f_res = evaluate_report_findings(ctx_after, reviewed_only=False)
        findings = f_res.get("findings") or []
        prov_findings = [
            f for f in findings if f["id"] == "nav_chrome_provenance_links"
        ]
        assert len(prov_findings) == 1
        assert prov_findings[0]["severity"] == "info"
        assert scen_id in prov_findings[0]["statement"]
        assert pset_id in prov_findings[0]["statement"]
    finally:
        ctx_after.close()

    # Live DB guard: refuses --apply on data/oasios.db without --backup-path
    live_db = Path(__file__).resolve().parents[1] / "data" / "oasios.db"
    if live_db.exists():
        with pytest.raises(RuntimeError, match="backup-path"):
            audit_and_cleanup_nav_chrome(db_path=live_db, apply=True)


def test_official_super_intelligence_terminology_policy():
    from signal_intelligence.relevance_scorer import RelevanceScorer
    from signal_intelligence.signal_classifier import SignalClassifier

    scorer = RelevanceScorer()
    clf = SignalClassifier()

    # Official NIST/CAISSI rebrand text gets moderate governance relevance (0.15), NOT ASI 0.35
    nist_sig = {
        "title": "Center for Advancing Innovation and Standards for Super Intelligence (CAISSI) | NIST",
        "content": "NIST standards and evaluation roadmap for super intelligence safety.",
        "source": "caisi",
        "classification": "governance_and_policy",
    }
    rel = scorer.assess_signal(nist_sig)
    cls_res = clf.classify_signal(nist_sig)
    assert 0.15 <= rel.keyword_score < 0.35
    assert "super intelligence" in rel.matched_keywords
    assert cls_res.classification == "governance_and_policy"

    # Bare "si" without AI/governance context does NOT trigger false positives
    si_unit_sig = {
        "title": "SI units in metrology calibration",
        "content": "International system of units measurement.",
        "source": "arxiv",
    }
    assert scorer.assess_signal(si_unit_sig).keyword_score == 0.0

    # Genuine one-word "superintelligence" keeps ASI-specific weight & capability_scaling
    asi_sig = {
        "title": "Frontier superintelligence capability scaling benchmark",
        "content": "Evaluating frontier reasoning and superintelligence scaling.",
        "source": "arxiv",
    }
    assert scorer.assess_signal(asi_sig).keyword_score >= 0.35
    assert clf.classify_signal(asi_sig).classification == "capability_scaling"


def test_analysis_population_stages(tmp_path: Path):
    from analysis.canonical_counts import get_analysis_population

    fixture_src = Path(__file__).resolve().parents[1] / "data" / "fixture_oasios.db"
    test_db = tmp_path / "pop.db"
    shutil.copy2(fixture_src, test_db)
    ctx = open_services(db_path=str(test_db), with_ollama=False)
    try:
        pop = get_analysis_population(ctx)
        assert (
            pop["total"]
            >= pop["well_formed"]
            >= pop["complete_parameters"]
            >= pop["unique_parameters"]
        )
        assert set(pop["stage_ids"].keys()) == {
            "total",
            "well_formed",
            "complete_parameters",
            "unique_parameters",
        }
    finally:
        ctx.close()
