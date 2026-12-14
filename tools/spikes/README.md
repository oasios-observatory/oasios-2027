# OASIOS ReportModel Stage A — Renderer Spike

Standalone spike scripts (not imported by production code) comparing **ReportLab Platypus** vs **WeasyPrint (HTML+CSS)** on the exact same static page-1 JSON model (`page1_model.json`) in both **Letter** and **A4**.

## Dependencies & System Requirements

- **ReportLab** (already in `pyproject.toml`):
  - `pip install reportlab`
  - Optional TTF fonts for full Unicode coverage: `fonts-dejavu-core` (`/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`). Built-in `Helvetica` uses WinAnsiEncoding and drops glyphs like `č`, `Ł`, `≥`, `→`, `α`, `β`.
- **WeasyPrint** (NOT added to `pyproject.toml` or `requirements.txt`):
  - `pip install weasyprint`
  - Linux system libraries (Debian/Ubuntu): `libpango-1.0-0`, `libharfbuzz0b`, `libpangoft2-1.0-0`, `libgdk-pixbuf-2.0-0` (or `libgdk-pixbuf2.0-0`), `libcairo2`, plus `fonts-dejavu-core` / `fonts-liberation`.

## Run Command

```bash
python tools/spikes/run_spikes.py
```

Outputs are written to `tools/spikes/output/`:
- `spike_reportlab_letter.pdf`
- `spike_reportlab_a4.pdf`
- `spike_weasyprint_letter.pdf`
- `spike_weasyprint_a4.pdf`
