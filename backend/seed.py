"""Generate a sample top-view ramp plan DXF (with turns) + mapping CSV for demos."""
from __future__ import annotations

import io
import math
import os
import tempfile

import ezdxf

# (type, length_ft, width_ft, turn_after_deg, label)
SAMPLE_SEQUENCE = [
    ("platform", 4, 4, 0, "4' x 4' PLATFORM"),
    ("ramp", 12, 4, 0, "12' RAMP"),
    ("platform", 5, 5, 90, "5' x 5' PLATFORM"),
    ("ramp", 12, 4, 0, "12' RAMP"),
    ("platform", 5, 5, -90, "5' x 5' PLATFORM"),
    ("ramp", 8, 4, 0, "8' RAMP"),
    ("platform", 4, 4, 0, "4' x 4' PLATFORM"),
]


def _rect_corners(cx, cy, ex, ey, w, heading):
    perp = heading + math.pi / 2
    dx = math.cos(perp) * w / 2
    dy = math.sin(perp) * w / 2
    return [(cx + dx, cy + dy), (ex + dx, ey + dy), (ex - dx, ey - dy), (cx - dx, cy - dy)]


def sample_dxf_bytes() -> bytes:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    x, y, heading = 0.0, 0.0, 0.0
    for ptype, length, width, turn, label in SAMPLE_SEQUENCE:
        ex = x + length * math.cos(heading)
        ey = y + length * math.sin(heading)
        corners = _rect_corners(x, y, ex, ey, width, heading)
        msp.add_lwpolyline(corners, close=True)
        mx = sum(c[0] for c in corners) / 4
        my = sum(c[1] for c in corners) / 4
        msp.add_text(label, height=0.6).set_placement((mx, my))
        x, y = ex, ey
        heading += math.radians(turn)

    fd, path = tempfile.mkstemp(suffix=".dxf")
    os.close(fd)
    try:
        doc.saveas(path)
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.unlink(path)


def sample_pdf_bytes() -> bytes:
    """Render the sample plan as a vector PDF (rectangles + labels)."""
    import pymupdf

    scale = 18.0  # points per foot
    margin = 40.0
    # first pass: collect all corners to size the page
    x, y, heading = 0.0, 0.0, 0.0
    all_rects = []
    for ptype, length, width, turn, label in SAMPLE_SEQUENCE:
        ex = x + length * math.cos(heading)
        ey = y + length * math.sin(heading)
        corners = _rect_corners(x, y, ex, ey, width, heading)
        all_rects.append((corners, label))
        x, y = ex, ey
        heading += math.radians(turn)

    xs = [c[0] for cs, _ in all_rects for c in cs]
    ys = [c[1] for cs, _ in all_rects for c in cs]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    W = (maxx - minx) * scale + 2 * margin
    Hpt = (maxy - miny) * scale + 2 * margin

    def to_pdf(px, py):
        sx = (px - minx) * scale + margin
        sy = Hpt - ((py - miny) * scale + margin)  # flip to top-down
        return sx, sy

    doc = pymupdf.open()
    page = doc.new_page(width=W, height=Hpt)
    for corners, label in all_rects:
        p = [to_pdf(*c) for c in corners]
        x0 = min(q[0] for q in p); x1 = max(q[0] for q in p)
        y0 = min(q[1] for q in p); y1 = max(q[1] for q in p)
        page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), color=(0, 0, 0), width=1.2)
        cx = (x0 + x1) / 2; cy = (y0 + y1) / 2
        page.insert_text(pymupdf.Point(cx - len(label) * 2.2, cy + 3), label, fontsize=7)
    return doc.tobytes()


def sample_mapping_csv() -> str:
    return "\n".join([
        "Plan Description,3D File,Type,Length,Width",
        "4' x 4' PLATFORM,platform_4x4.step,platform,4,4",
        "5' x 5' PLATFORM,platform_5x5.step,platform,5,5",
        "12' RAMP,ramp_12.step,ramp,12,4",
        "8' RAMP,ramp_8.step,ramp,8,4",
    ])
