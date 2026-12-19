"""WeasyPrint A2 stress test: synthetic 30-40 page report with SVG/PNG figures,
120-row multi-page table, target-counter TOC, @page running headers/footers,
conditional breaks, 2-col KPI & card grids, A4 + Letter, and PDF/UA test.
"""

from __future__ import annotations

import html
import json
import logging
import resource
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from pypdf import PdfReader  # noqa: E402
from weasyprint import HTML  # noqa: E402

SPIKE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = SPIKE_DIR / "templates" / "report_stress.html"
ASSETS_GEN_DIR = SPIKE_DIR / "output" / "stress_assets"
OUT_DIR = SPIKE_DIR / "output"


def _generate_charts() -> tuple[list[Path], list[Path]]:
    """Generate 8 SVG charts (svg.fonttype='path') and 4 PNG charts via matplotlib."""
    ASSETS_GEN_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams["svg.fonttype"] = "path"
    svg_paths: list[Path] = []
    png_paths: list[Path] = []

    for i in range(1, 9):
        p = ASSETS_GEN_DIR / f"chart_svg_{i}.svg"
        fig, ax = plt.subplots(figsize=(6.2, 2.3))
        xs = list(range(1, 13))
        ys = [0.25 + 0.05 * ((x + i) % 7) for x in xs]
        ax.plot(xs, ys, marker="o", linewidth=2, color="#0f172a")
        ax.set_title(f"Synthetic SVG Trajectory #{i} (n={20 + i})")
        ax.set_xlabel("Generation / Period")
        ax.set_ylabel("Score")
        ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(p, format="svg")
        plt.close(fig)
        svg_paths.append(p)

    for i in range(1, 5):
        p = ASSETS_GEN_DIR / f"chart_png_{i}.png"
        fig, ax = plt.subplots(figsize=(6.2, 2.3), dpi=150)
        cats = ["Speculative", "Evidence", "Genetic", "Composed"]
        vals = [10 + i * 2, 14 + i, 8 + i * 3, 4 + i]
        ax.bar(cats, vals, color=["#1e293b", "#0369a1", "#0f766e", "#b45309"])
        ax.set_title(f"Synthetic PNG Breakdown #{i} (n={sum(vals)})")
        ax.set_ylabel("Count")
        fig.tight_layout()
        fig.savefig(p, format="png", dpi=150)
        plt.close(fig)
        png_paths.append(p)

    return svg_paths, png_paths


def _build_synthetic_body(
    svg_paths: list[Path], png_paths: list[Path]
) -> tuple[str, list[tuple[str, str]]]:
    """Build synthetic multi-section HTML body (~30-40 pages) and expected TOC anchors."""
    toc_entries: list[tuple[str, str]] = [
        ("sec-exec", "1. Executive KPIs & Scenario Cards"),
        ("sec-table", "2. 120-Row Multi-Page Scenario Register"),
        ("sec-tiny-1", "3. Tiny Section A (Conditional Break)"),
        ("sec-tiny-2", "4. Tiny Section B (Conditional Break)"),
        ("sec-tiny-3", "5. Tiny Section C (Conditional Break)"),
    ]
    for idx in range(1, 13):
        toc_entries.append(
            (f"sec-fig-{idx}", f"{5 + idx}. Synthetic Figure Section {idx}")
        )

    parts: list[str] = []
    parts.append(
        '<div class="header-band">'
        '<div><div class="header-title">OASIOS Observatory — Synthetic 30–40p Stress Report</div>'
        '<div class="header-meta">v0.3.0 | Bundled DejaVuSans | Zürich → Mačvanska Mitrovica | Kraków Node</div></div>'
        '<span class="status-chip">STRESS TEST</span></div>'
    )

    # TOC page using CSS target-counter()
    toc_lis = "\n".join(
        f'<li class="toc-item"><a class="toc-link" href="#{aid}">{html.escape(label)}</a></li>'
        for aid, label in toc_entries
    )
    parts.append(
        f'<div class="toc-page"><h1>Table of Contents</h1><ul class="toc-list">{toc_lis}</ul></div>'
    )

    # Section 1: 2-col KPI grid + CSS Grid card grid
    kpis_html = "\n".join(
        f'<div class="kpi-card"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-val">{val}</div><div class="kpi-ctx">n={n} — {ctx}</div></div>'
        for label, val, n, ctx in [
            ("Total Scenarios", "120", 120, "All persisted scenarios"),
            ("Well-Formed Scenarios", "114 / 120", 120, "95.0% validation pass"),
            ("Unique Parameter Sets", "98", 98, "Effective n after dedup"),
            ("Corpus Signals (Reviewed)", "64", 64, "15-category taxonomy"),
        ]
    )
    cards_html = "\n".join(
        f'<div class="scenario-card"><div class="card-head"><span class="card-title">Scenario Card #{i}</span>'
        f'<span class="badge">well_formed</span></div>'
        f"<div>Horizon: {2028 + i} | Model: Gemma3:4b | Seed: {100 + i} | Kraków / Zürich node</div></div>"
        for i in range(1, 13)
    )
    parts.append(
        '<div class="section-block" id="sec-exec">'
        '<div class="section-lead"><h2>1. Executive KPIs &amp; Scenario Cards</h2>'
        "<p>Exercises a 2-column KPI grid and a 2-column CSS Grid card layout with <code>break-inside: avoid</code>.</p>"
        f'<div class="kpi-grid-2col">{kpis_html}</div></div>'
        f'<div class="card-grid">{cards_html}</div></div>'
    )

    # Section 2: 120-row multi-page table
    rows_html = "\n".join(
        f"<tr><td>SCN-{i:03d}</td><td>{'evidence_based' if i % 2 == 0 else 'speculative'}</td>"
        f"<td>well_formed</td><td>{2028 + (i % 15)}</td><td>{round(0.35 + (i % 9) * 0.06, 2)}</td>"
        f"<td>Synthetic trajectory row #{i} verifying repeated thead and no split rows (n=120).</td></tr>"
        for i in range(1, 121)
    )
    parts.append(
        '<div class="section-block" id="sec-table">'
        '<div class="section-lead"><h2>2. 120-Row Multi-Page Scenario Register</h2>'
        "<p>Spans multiple pages with repeated <code>&lt;thead&gt;</code> and <code>tr { break-inside: avoid; }</code>.</p></div>"
        '<table class="data-table"><thead><tr><th>ID</th><th>Method</th><th>Status</th><th>Horizon</th><th>Score</th><th>Notes</th></tr></thead>'
        f"<tbody>{rows_html}</tbody></table></div>"
    )

    # 3 deliberately tiny sections
    for idx, (aid, title) in enumerate(toc_entries[2:5], 1):
        parts.append(
            f'<div class="tiny-section" id="{aid}"><h3>{html.escape(title)}</h3>'
            f"<p>Deliberately tiny section #{idx} (n={idx * 3}). Kept together via <code>break-inside: avoid</code>.</p></div>"
        )

    # 12 figure sections (8 SVG + 4 PNG), padded with narrative/tables to reach ~30-40 pages
    all_figs: list[tuple[str, Path]] = [
        ("SVG (fonttype=path)", p) for p in svg_paths
    ] + [("PNG (150 dpi)", p) for p in png_paths]
    for idx, (fmt, fpath) in enumerate(all_figs, 1):
        aid = f"sec-fig-{idx}"
        rel_src = fpath.relative_to(SPIKE_DIR).as_posix()
        mini_rows = "\n".join(
            f"<tr><td>Metric-{idx}.{r}</td><td>{10 * idx + r}</td><td>n={20 + idx}</td><td>Synthetic detail row for page density.</td></tr>"
            for r in range(1, 45)
        )
        parts.append(
            f'<div class="section-block" id="{aid}">'
            f'<div class="section-lead"><h2>{5 + idx}. Synthetic Figure Section {idx}</h2>'
            f"<p>Section {idx} exercises {fmt} embedding, figure keep-together, and multi-page flow.</p>"
            f'<div class="figure-block">'
            f'<div class="fig-title">Figure {idx}: Synthetic {fmt} Chart #{idx} (n={20 + idx})</div>'
            f'<div class="fig-scope">Scope: synthetic_stress_model | Format: {fmt}</div>'
            f'<img class="fig-img" src="{rel_src}" alt="Figure {idx}">'
            f'<div class="fig-cap">Caption: Kept together with number, title, scope line, and image via break-inside: avoid.</div>'
            f"</div></div>"
            f'<table class="data-table"><thead><tr><th>Metric</th><th>Value</th><th>Sample</th><th>Context</th></tr></thead>'
            f"<tbody>{mini_rows}</tbody></table></div>"
        )

    return "\n".join(parts), toc_entries


def _inspect_pdf(pdf_path: Path, toc_entries: list[tuple[str, str]]) -> dict[str, Any]:
    reader = PdfReader(str(pdf_path))
    fonts: set[str] = set()
    page_texts: list[str] = []
    for p in reader.pages:
        res = p.get("/Resources") or {}
        fdict = res.get("/Font") or {}
        for fobj in fdict.values():
            base = str(fobj.get_object().get("/BaseFont") or "")
            if base:
                fonts.add(base)
        page_texts.append(p.extract_text() or "")

    box = reader.pages[0].mediabox
    toc_text = page_texts[0] if page_texts else ""
    toc_verified = 0
    toc_mismatches: list[dict[str, Any]] = []
    for _, label in toc_entries:
        actual_page = next(
            (i + 1 for i, txt in enumerate(page_texts[1:], 1) if label in txt),
            None,
        )
        if actual_page is not None and f"{label} {actual_page}" in toc_text:
            toc_verified += 1
        else:
            toc_mismatches.append({"label": label, "actual_page": actual_page})

    root_obj = reader.trailer["/Root"].get_object()
    has_struct_tree = "/StructTreeRoot" in root_obj
    has_lang = "/Lang" in root_obj
    return {
        "pages": len(reader.pages),
        "mediabox_pt": [round(float(box.width), 1), round(float(box.height), 1)],
        "fonts": sorted(fonts),
        "helvetica_fallback": any("helvetica" in f.lower() for f in fonts),
        "toc_verified_count": toc_verified,
        "toc_total": len(toc_entries),
        "toc_mismatches": toc_mismatches[:5],
        "page_1_footer_present": f"Page 1 of {len(reader.pages)}" in page_texts[0],
        "page_2_header_present": len(page_texts) > 1
        and "Synthetic Stress Test" in page_texts[1],
        "pdf_ua_struct_tree": has_struct_tree,
        "pdf_lang": str(root_obj.get("/Lang") or "") if has_lang else None,
        "metadata": {k: str(v) for k, v in (reader.metadata or {}).items()},
    }


def run_variant(
    template_html: str,
    body_html: str,
    toc_entries: list[tuple[str, str]],
    *,
    page_size: str,
    pdf_variant: str | None = None,
) -> dict[str, Any]:
    suffix = f"_{pdf_variant.replace('/', '_')}" if pdf_variant else ""
    out_pdf = OUT_DIR / f"stress_weasyprint_{page_size.lower()}{suffix}.pdf"

    # Capture WeasyPrint warnings
    wp_logger = logging.getLogger("weasyprint")
    warnings_list: list[str] = []

    class _ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            warnings_list.append(f"{record.levelname}: {record.getMessage()}")

    handler = _ListHandler(level=logging.WARNING)
    wp_logger.addHandler(handler)

    html_doc = (
        template_html.replace("{{LANG}}", "en")
        .replace("{{TITLE}}", f"OASIOS Stress Test ({page_size})")
        .replace("{{PAGE_SIZE}}", page_size)
        .replace("{{SCOPE_SHORT}}", f"size={page_size}")
        .replace("{{BODY}}", body_html)
    )

    tracemalloc.start()
    t0 = time.perf_counter()
    error: str | None = None
    try:
        kwargs: dict[str, Any] = {}
        if pdf_variant:
            kwargs["pdf_variant"] = pdf_variant
        HTML(string=html_doc, base_url=str(SPIKE_DIR)).write_pdf(str(out_pdf), **kwargs)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    elapsed_s = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    wp_logger.removeHandler(handler)
    ru_max_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    res: dict[str, Any] = {
        "page_size": page_size,
        "pdf_variant": pdf_variant or "default",
        "output_path": str(out_pdf),
        "elapsed_s": round(elapsed_s, 3),
        "tracemalloc_peak_mb": round(peak_bytes / (1024 * 1024), 2),
        "process_ru_maxrss_mb": round(ru_max_mb, 2),
        "weasyprint_warnings_count": len(warnings_list),
        "weasyprint_warnings_sample": warnings_list[:5],
        "error": error,
    }
    if error is None and out_pdf.is_file():
        res.update(_inspect_pdf(out_pdf, toc_entries))
    return res


def main() -> int:
    svg_paths, png_paths = _generate_charts()
    body_html, toc_entries = _build_synthetic_body(svg_paths, png_paths)
    template_html = TEMPLATE_PATH.read_text(encoding="utf-8")

    results = [
        run_variant(template_html, body_html, toc_entries, page_size="letter"),
        run_variant(template_html, body_html, toc_entries, page_size="A4"),
        run_variant(
            template_html,
            body_html,
            toc_entries,
            page_size="letter",
            pdf_variant="pdf/ua-1",
        ),
    ]
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
