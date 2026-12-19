"""WeasyPrint HTML+CSS spike renderer (tools/spikes only, bundled @font-face)."""

from __future__ import annotations

import html
import re
import time
from pathlib import Path
from typing import Any

from weasyprint import HTML

SPIKE_DIR = Path(__file__).resolve().parent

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


_CSS_TEMPLATE = """
@font-face {{
  font-family: "OASIOSSans";
  src: url("assets/fonts/DejaVuSans.ttf") format("truetype");
  font-weight: 400;
  font-style: normal;
}}
@font-face {{
  font-family: "OASIOSSans";
  src: url("assets/fonts/DejaVuSans-Bold.ttf") format("truetype");
  font-weight: 700;
  font-style: normal;
}}
@font-face {{
  font-family: "OASIOSSans";
  src: url("assets/fonts/DejaVuSans-Oblique.ttf") format("truetype");
  font-weight: 400;
  font-style: italic;
}}
@page {{
  size: {page_size};
  margin: 0.5in 0.55in;
}}
* {{ box-sizing: border-box; }}
body {{
  font-family: "OASIOSSans";
  color: #1e293b;
  font-size: 9pt;
  line-height: 1.35;
  margin: 0;
  orphans: 3;
  widows: 3;
}}
.header-band {{
  background: #0f172a;
  color: #ffffff;
  padding: 12px 14px;
  border-radius: 6px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}}
.header-title {{ font-size: 12.5pt; font-weight: 700; margin: 0 0 4px 0; line-height: 1.25; }}
.header-meta {{ font-size: 7.8pt; color: #cbd5e1; margin: 0; }}
.status-chip {{
  background: #fef3c7;
  color: #78350f;
  border: 1px solid #d97706;
  border-radius: 999px;
  padding: 4px 10px;
  font-size: 7.5pt;
  font-weight: 700;
  white-space: nowrap;
}}
h2 {{ font-size: 10pt; color: #0f172a; margin: 12px 0 6px 0; break-after: avoid; }}
.kpi-grid {{
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 8px;
}}
.kpi-card {{
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  padding: 8px;
  display: flex;
  flex-direction: column;
}}
.kpi-label {{
  font-size: 7.3pt;
  font-weight: 700;
  color: #475569;
  line-height: 1.3;
  min-height: 2.6em;
}}
.kpi-val {{ font-size: 13pt; font-weight: 700; color: #0f172a; margin: 3px 0; }}
.kpi-ctx {{ font-size: 7pt; color: #64748b; margin-top: auto; }}
.finding-list {{ display: flex; flex-direction: column; gap: 6px; }}
.finding-card {{
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  padding: 8px 10px;
  display: flex;
  gap: 10px;
  align-items: center;
  break-inside: avoid;
}}
.sev-chip {{
  border-radius: 999px;
  padding: 3px 8px;
  font-size: 7pt;
  font-weight: 700;
  min-width: 72px;
  text-align: center;
  flex-shrink: 0;
}}
.sev-WARNING {{ background: #fee2e2; color: #991b1b; }}
.sev-CAUTION {{ background: #fef3c7; color: #92400e; }}
.sev-INFO {{ background: #e0f2fe; color: #075985; }}
.finding-title {{ font-weight: 700; font-size: 8.3pt; }}
.finding-dns {{ font-size: 7.5pt; color: #475569; margin-top: 2px; }}
table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 8pt;
}}
th {{
  background: #1e293b;
  color: #ffffff;
  text-align: left;
  padding: 5px 7px;
}}
td {{
  border: 1px solid #cbd5e1;
  padding: 4px 7px;
}}
tr:nth-child(even) td {{ background: #f8fafc; }}
"""


def _build_html(model: dict[str, Any], page_size_name: str) -> str:
    css = _CSS_TEMPLATE.format(
        page_size="A4" if page_size_name.lower() == "a4" else "letter"
    )
    meta = model["meta"]
    contributors = html.escape(", ".join(meta["contributors"]))
    scope_lbl = html.escape(CONTEXT_LABELS.get(meta["scope_key"], meta["scope_key"]))
    kpis_html = "\n".join(
        f'<div class="kpi-card"><div class="kpi-label">{html.escape(k["label"])}</div>'
        f'<div class="kpi-val">{html.escape(k["value"])}</div>'
        f'<div class="kpi-ctx">n={k["n"]} — {html.escape(CONTEXT_LABELS.get(k["context_key"], k["context_key"]))}</div></div>'
        for k in model["kpis"]
    )
    findings_html = "\n".join(
        f'<div class="finding-card"><span class="sev-chip sev-{html.escape(f["severity"])}">{html.escape(f["severity"])}</span>'
        f'<div><div class="finding-title">{html.escape(f["title"])}</div>'
        f'<div>{html.escape(f["detail"])}</div>'
        f'<div class="finding-dns"><em>Does not show:</em> {html.escape(_clean_does_not_show(f["does_not_show"]))}</div></div></div>'
        for f in model["findings"]
    )
    ths = "".join(f"<th>{html.escape(c)}</th>" for c in model["table"]["columns"])
    trs = "\n".join(
        "<tr>" + "".join(f"<td>{html.escape(str(cell))}</td>" for cell in row) + "</tr>"
        for row in model["table"]["rows"]
    )
    lang = html.escape(meta.get("language", "en"))
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <title>{html.escape(meta["title"])}</title>
  <meta name="author" content="{html.escape(meta.get("author", "OASIOS Observatory"))}">
  <meta name="description" content="{html.escape(meta.get("subject", "OASIOS Report"))}">
  <style>{css}</style>
</head>
<body>
  <div class="header-band">
    <div>
      <div class="header-title">{html.escape(meta["title"])}</div>
      <div class="header-meta">v{html.escape(meta["version"])} | git:{html.escape(meta["git_commit"])} | snap:{html.escape(meta["snapshot_hash"])} | {scope_lbl}<br>Contributors: {contributors}</div>
    </div>
    <span class="status-chip">{html.escape(meta["status"])}</span>
  </div>
  <h2>Key Metrics</h2>
  <div class="kpi-grid">{kpis_html}</div>
  <h2>Findings &amp; Limitations</h2>
  <div class="finding-list">{findings_html}</div>
  <h2>{html.escape(model["table"]["title"])}</h2>
  <table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>
</body>
</html>"""


def render_weasyprint_page1(
    model: dict[str, Any], out_path: Path, page_size_name: str = "letter"
) -> dict[str, Any]:
    t0 = time.perf_counter()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_str = _build_html(model, page_size_name)
    HTML(string=html_str, base_url=str(SPIKE_DIR)).write_pdf(str(out_path))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "engine": "weasyprint",
        "page_size": page_size_name,
        "output_path": str(out_path),
        "font": "@font-face OASIOSSans -> assets/fonts/DejaVuSans*.ttf",
        "elapsed_ms": round(elapsed_ms, 2),
    }
