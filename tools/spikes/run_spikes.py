"""Run both Stage A page-1 renderer spikes (ReportLab & WeasyPrint) in A4 and Letter."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pypdf import PdfReader

SPIKE_DIR = Path(__file__).resolve().parent
if str(SPIKE_DIR) not in sys.path:
    sys.path.insert(0, str(SPIKE_DIR))

from render_reportlab_spike import render_reportlab_page1  # noqa: E402
from render_weasyprint_spike import render_weasyprint_page1  # noqa: E402

UNICODE_TOKENS = [
    "—",
    "→",
    "≥",
    "≤",
    "×",
    "±",
    "α",
    "β",
    "Kraków",
    "Mačvanska",
    "Zürich",
    "naïve",
    "résumé",
]


def _inspect_fonts(reader: PdfReader) -> list[str]:
    fonts: set[str] = set()
    for page in reader.pages:
        res = page.get("/Resources") or {}
        font_dict = res.get("/Font") or {}
        for fobj in font_dict.values():
            f = fobj.get_object()
            base = str(f.get("/BaseFont") or "")
            if base:
                fonts.add(base)
    return sorted(fonts)


def _check_pdf(path: Path) -> dict[str, object]:
    reader = PdfReader(str(path))
    page = reader.pages[0]
    box = page.mediabox
    text = page.extract_text() or ""
    missing = [tok for tok in UNICODE_TOKENS if tok not in text]
    fonts = _inspect_fonts(reader)
    has_helvetica = any("helvetica" in f.lower() for f in fonts)
    dup_dns = "does not show: does not show" in text.lower()
    meta = dict(reader.metadata or {})
    return {
        "pages": len(reader.pages),
        "mediabox_pt": (round(float(box.width), 1), round(float(box.height), 1)),
        "unicode_missing": missing,
        "fonts": fonts,
        "helvetica_fallback": has_helvetica,
        "duplicated_does_not_show": dup_dns,
        "metadata_title": meta.get("/Title"),
        "metadata_author": meta.get("/Author"),
    }


def main() -> int:
    model = json.loads((SPIKE_DIR / "page1_model.json").read_text(encoding="utf-8"))
    out_dir = SPIKE_DIR / "output"
    results = []
    for size in ("letter", "a4"):
        rl_res = render_reportlab_page1(
            model, out_dir / f"spike_reportlab_{size}.pdf", size
        )
        rl_res.update(_check_pdf(Path(rl_res["output_path"])))
        results.append(rl_res)

        wp_res = render_weasyprint_page1(
            model, out_dir / f"spike_weasyprint_{size}.pdf", size
        )
        wp_res.update(_check_pdf(Path(wp_res["output_path"])))
        results.append(wp_res)

    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
