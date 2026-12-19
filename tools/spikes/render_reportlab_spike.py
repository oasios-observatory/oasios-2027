"""ReportLab Platypus spike renderer (tools/spikes only, bundled fonts)."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PAGE_SIZES = {"letter": letter, "a4": A4}
SPIKE_DIR = Path(__file__).resolve().parent
FONTS_DIR = SPIKE_DIR / "assets" / "fonts"

CONTEXT_LABELS: dict[str, str] = {
    "full_corpus_fixture": "Full corpus (fixture DB)",
    "well_formed_pass": "Well-formed stage (100% pass)",
    "unique_effective_n": "Effective n=3 (0 replicates)",
    "signals_unreviewed_mix": "0 reviewed, 4 unreviewed",
    "missing_terms_url_26": "26 missing terms_url",
    "indicators_insufficient_12": "12 insufficient (n≥5 required)",
}


def _clean_does_not_show(text: str) -> str:
    return re.sub(
        r"^does not show:\s*", "", str(text or "").strip(), flags=re.IGNORECASE
    )


def _register_bundled_fonts() -> tuple[str, str, str]:
    reg_path = FONTS_DIR / "DejaVuSans.ttf"
    bold_path = FONTS_DIR / "DejaVuSans-Bold.ttf"
    oblique_path = FONTS_DIR / "DejaVuSans-Oblique.ttf"
    if not (reg_path.is_file() and bold_path.is_file()):
        raise FileNotFoundError(f"Bundled fonts missing under {FONTS_DIR}")
    if "OASIOS-Sans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("OASIOS-Sans", str(reg_path)))
        pdfmetrics.registerFont(TTFont("OASIOS-Sans-Bold", str(bold_path)))
        if oblique_path.is_file():
            pdfmetrics.registerFont(TTFont("OASIOS-Sans-Italic", str(oblique_path)))
    return "OASIOS-Sans", "OASIOS-Sans-Bold", f"Bundled TTFont({FONTS_DIR})"


def render_reportlab_page1(
    model: dict[str, Any], out_path: Path, page_size_name: str = "letter"
) -> dict[str, Any]:
    t0 = time.perf_counter()
    pagesize = PAGE_SIZES[page_size_name.lower()]
    font_reg, font_bold, font_source = _register_bundled_fonts()

    meta = model["meta"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=pagesize,
        title=meta["title"],
        author=meta.get("author", "OASIOS Observatory"),
        subject=meta.get("subject", "OASIOS Report"),
        leftMargin=0.55 * inch,
        rightMargin=0.55 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
    )
    usable_w = pagesize[0] - 1.1 * inch
    styles = getSampleStyleSheet()
    s_hdr = ParagraphStyle(
        "Hdr",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=12.5,
        textColor=colors.white,
        leading=15.5,
    )
    s_sub = ParagraphStyle(
        "Sub",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=8,
        textColor=colors.HexColor("#cbd5e1"),
        leading=11,
    )
    s_chip = ParagraphStyle(
        "Chip",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=7.5,
        textColor=colors.HexColor("#78350f"),
        alignment=1,
    )
    s_kpi_lbl = ParagraphStyle(
        "KL",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=7.5,
        textColor=colors.HexColor("#475569"),
        leading=9.5,
    )
    s_kpi_val = ParagraphStyle(
        "KV",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=13,
        textColor=colors.HexColor("#0f172a"),
        leading=16,
    )
    s_kpi_ctx = ParagraphStyle(
        "KC",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=7,
        textColor=colors.HexColor("#64748b"),
        leading=9,
    )
    s_sec = ParagraphStyle(
        "Sec",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=10,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=8,
        spaceAfter=4,
    )
    s_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=8,
        textColor=colors.HexColor("#1e293b"),
        leading=10.5,
    )
    s_dns = ParagraphStyle(
        "DNS",
        parent=styles["Normal"],
        fontName=font_reg,
        fontSize=7.5,
        textColor=colors.HexColor("#475569"),
        leading=10,
    )
    s_tbl_h = ParagraphStyle(
        "TH",
        parent=styles["Normal"],
        fontName=font_bold,
        fontSize=8,
        textColor=colors.white,
    )

    contributors_str = ", ".join(meta["contributors"])
    scope_lbl = CONTEXT_LABELS.get(meta["scope_key"], meta["scope_key"])
    hdr_left = [
        Paragraph(meta["title"], s_hdr),
        Paragraph(
            f"v{meta['version']} | git:{meta['git_commit']} | snap:{meta['snapshot_hash']} | {scope_lbl}<br/>Contributors: {contributors_str}",
            s_sub,
        ),
    ]
    chip_tbl = Table([[Paragraph(meta["status"], s_chip)]], colWidths=[1.1 * inch])
    chip_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef3c7")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#d97706")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    band = Table([[hdr_left, chip_tbl]], colWidths=[usable_w - 1.2 * inch, 1.2 * inch])
    band.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0f172a")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    kpi_w = usable_w / 5.0
    lbl_row = [Paragraph(k["label"], s_kpi_lbl) for k in model["kpis"]]
    val_row = [Paragraph(k["value"], s_kpi_val) for k in model["kpis"]]
    ctx_row = [
        Paragraph(
            f"n={k['n']} — {CONTEXT_LABELS.get(k['context_key'], k['context_key'])}",
            s_kpi_ctx,
        )
        for k in model["kpis"]
    ]
    kpi_tbl = Table([lbl_row, val_row, ctx_row], colWidths=[kpi_w] * 5)
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("LINEBEFORE", (1, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
                ("TOPPADDING", (0, 1), (-1, 1), 2),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 2),
                ("TOPPADDING", (0, 2), (-1, 2), 2),
                ("BOTTOMPADDING", (0, 2), (-1, 2), 6),
            ]
        )
    )

    sev_colors = {
        "WARNING": ("#fee2e2", "#991b1b"),
        "CAUTION": ("#fef3c7", "#92400e"),
        "INFO": ("#e0f2fe", "#075985"),
    }
    finding_rows = []
    for f in model["findings"]:
        bg, fg = sev_colors.get(f["severity"], ("#f1f5f9", "#334155"))
        sev_style = ParagraphStyle("Sev", parent=s_chip, textColor=colors.HexColor(fg))
        sev_box = Table(
            [[Paragraph(f["severity"], sev_style)]], colWidths=[0.85 * inch]
        )
        sev_box.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        dns_text = _clean_does_not_show(f["does_not_show"])
        body_col = [
            Paragraph(f"{f['title']} — {f['detail']}", s_body),
            Paragraph(f"Does not show: {dns_text}", s_dns),
        ]
        finding_rows.append([sev_box, body_col])
    findings_tbl = Table(finding_rows, colWidths=[0.95 * inch, usable_w - 0.95 * inch])
    findings_tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e2e8f0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )

    tbl_data = [[Paragraph(c, s_tbl_h) for c in model["table"]["columns"]]]
    for row in model["table"]["rows"]:
        tbl_data.append([Paragraph(str(c), s_body) for c in row])
    data_tbl = Table(
        tbl_data,
        colWidths=[usable_w * 0.22, usable_w * 0.12, usable_w * 0.12, usable_w * 0.54],
    )
    data_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#f8fafc")],
                ),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )

    story = [
        band,
        Spacer(1, 0.12 * inch),
        Paragraph("Key Metrics", s_sec),
        kpi_tbl,
        Spacer(1, 0.1 * inch),
        Paragraph("Findings & Limitations", s_sec),
        findings_tbl,
        Spacer(1, 0.1 * inch),
        Paragraph(model["table"]["title"], s_sec),
        data_tbl,
    ]
    doc.build(story)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "reportlab",
        "page_size": page_size_name,
        "output_path": str(out_path),
        "font": font_source,
        "elapsed_ms": round(elapsed_ms, 2),
    }
