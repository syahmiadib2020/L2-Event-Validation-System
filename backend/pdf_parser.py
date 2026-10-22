"""
Dashboard PDF Parser
Extracts metadata and graph section images from K2 Dashboard PDF exports.
EDAG Holding Sdn Bhd - FYP Adib Syahmi 2023114045
"""

import re
import io
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

try:
    import fitz  # PyMuPDF
    FITZ_AVAILABLE = True
except ImportError:
    FITZ_AVAILABLE = False


@dataclass
class DashboardData:
    """All data extracted from a K2 Dashboard PDF export."""
    # Metadata
    session_id:           str   = ""
    van_id:               str   = ""
    date_range:           str   = ""
    time_window:          str   = ""
    session_duration_min: Optional[float] = None
    first_timestamp:      Optional[int]   = None
    last_timestamp:       Optional[int]   = None
    tor_count:            Optional[int]   = None
    trelms_min:           Optional[int]   = None
    trelms_max:           Optional[int]   = None

    # Graph section images (PNG bytes, keyed by section name)
    # These are embedded into the PDF report
    images: dict = field(default_factory=dict)

    errors: list = field(default_factory=list)


# Section title → Y-crop boundaries (relative search, not hardcoded)
# Format: (title_keyword, next_section_keyword)
SECTION_SEQUENCE = [
    ("any_signal",       "Any Signal",                           "Hoo active based on"),
    ("hoo_active",       "Hoo active based on",                  "Active Control Nominal State, Warning"),
    ("acns_warning_hoo", "Active Control Nominal State, Warning", "NHA"),
    ("hoo_lane_change",  "Hoo Lane Change based on",             "SWA Initiated"),
    ("swa_initiated",    "SWA Initiated",                        "SWA & Indicator Direction"),
    ("swa_indicator",    "SWA & Indicator Direction",            "Extended ECE"),
    ("airbag",           "Airbag Deploy Status",                 "Is Crash"),
    ("is_crash",         "Is Crash",                             None),
]

# All section title keywords used ONLY as y1 boundaries (not rendered as images)
BOUNDARY_TITLES = [
    "NHA",
    "Extended ECE",
    "Is Hands On",
    "Is Attentive",
    "Error Bits Status Signal",
    "Error Bits Status Part 1",
    "Error Bits Status Part 2",
    "Error Bits Status Part 3",
]


def _find_y(blocks: list, keyword: str) -> Optional[float]:
    """Find Y top position of the first block containing keyword."""
    for block in blocks:
        x0, y0, x1, y1, text, *_ = block
        if keyword.lower() in text.lower():
            return y0
    return None


def parse_dashboard_pdf(pdf_bytes: bytes) -> DashboardData:
    """
    Parse a K2 Dashboard PDF export.
    Returns DashboardData with metadata and graph section PNG images.
    """
    data = DashboardData()

    if not FITZ_AVAILABLE:
        data.errors.append("PyMuPDF not installed. Run: pip install pymupdf")
        return data

    try:
        doc  = fitz.open(stream=pdf_bytes, filetype="pdf")
        page = doc[0]
        text = page.get_text()
        W, H = page.rect.width, page.rect.height

        # Metadata extraction
        m = re.search(r'"([a-f0-9\-]+)"_0', text)
        data.session_id = f'"{m.group(1)}"_0' if m else ""

        m = re.search(r'VAN Id\n(.+)', text)
        data.van_id = m.group(1).strip() if m else ""

        m = re.search(r'Date\n(.+)', text)
        data.date_range = m.group(1).strip() if m else ""

        m = re.search(r'T ime Shif t Window f rom Beginning \[min\]\n([\d\.]+ – [\d\.]+)', text)
        data.time_window = m.group(1) if m else ""

        # Table row: HOR, ATR All, ATR HOO, TOR, First TS, Last TS, Duration
        table = re.search(
            r'_0\s*\n\s*(\d+)\s*\n\s*(\d+)\s*\n\s*(\d+)\s*\n\s*(\d+)\s*\n\s*([\d,]+)\s*\n\s*([\d,]+)\s*\n\s*([\d\.]+)',
            text
        )
        if table:
            g = table.groups()
            data.session_duration_min = float(g[6])
            data.first_timestamp      = int(g[4].replace(',', ''))
            data.last_timestamp       = int(g[5].replace(',', ''))
            data.tor_count            = int(g[3])

        # Trelms range from x-axis labels
        trelms = sorted(set(
            int(t.replace(',', ''))
            for t in re.findall(r'\d,\d{3},\d{3}', text)
        ))
        if trelms:
            data.trelms_min = trelms[0]
            data.trelms_max = trelms[-1]

        # Section image rendering
        blocks = page.get_text('blocks')
        zoom   = 1.5
        mat    = fitz.Matrix(zoom, zoom)

        # Build Y map for rendered sections AND boundary-only titles
        all_titles = [(key, title) for key, title, _ in SECTION_SEQUENCE]
        all_titles += [("_boundary_" + t.replace(" ","_"), t) for t in BOUNDARY_TITLES]

        y_map = {}
        for key, title in all_titles:
            y = _find_y(blocks, title)
            if y is not None:
                y_map[key] = y - 30  # small padding above title

        # Build sorted list of ALL y positions (rendered + boundary)
        all_y_sorted = sorted(y_map.items(), key=lambda x: x[1])

        # Render each section — y1 = start of the very next section (any kind)
        for key, title, _ in SECTION_SEQUENCE:
            if key not in y_map:
                continue
            y0 = y_map[key]

            # Find y1 = y position of the next section after this one
            y1 = H
            for k, y in all_y_sorted:
                if y > y0 + 10:   # +10 to avoid matching itself
                    y1 = y
                    break

            clip = fitz.Rect(0, y0, W, y1)
            pix  = page.get_pixmap(matrix=mat, clip=clip)

            buf = io.BytesIO()
            buf.write(pix.tobytes("png"))
            buf.seek(0)
            data.images[key] = buf.read()

        doc.close()

    except Exception as e:
        data.errors.append(f"PDF parse error: {e}")

    return data
