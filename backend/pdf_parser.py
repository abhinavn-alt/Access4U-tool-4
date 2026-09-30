"""Parse a top-view ramp plan PDF (vector) into ordered pieces.

Extracts rectangle vector paths (piece footprints) + text (size/type labels) with
PyMuPDF, then reuses the shared assembly logic from dxf_parser. PDF y-axis is
top-down, so we flip y to a y-up frame for consistent heading/turn derivation.
"""
from __future__ import annotations

import pymupdf

from dxf_parser import assemble_pieces, _centroid, _bbox, _point_in_bbox


def _rect_pts(x0, y0, x1, y1, H):
    # convert PDF (top-down) rect corners to a y-up frame
    yy0, yy1 = H - y0, H - y1
    return [(x0, yy0), (x1, yy0), (x1, yy1), (x0, yy1)]


def _is_rectish(w, h):
    return w > 2 and h > 2


def parse_pdf(path: str) -> list[dict]:
    doc = pymupdf.open(path)
    page = doc[0]
    H = page.rect.height

    rects = []
    for d in page.get_drawings():
        for it in d.get("items", []):
            if it[0] == "re":
                r = it[1]
                if _is_rectish(r.width, r.height):
                    pts = _rect_pts(r.x0, r.y0, r.x1, r.y1, H)
                    rects.append({"pts": pts, "centroid": _centroid(pts), "bbox": _bbox(pts)})

    # fallback: rectangles drawn as 4 line segments -> use each path's bounding rect
    if not rects:
        for d in page.get_drawings():
            r = d.get("rect")
            if r is not None and _is_rectish(r.width, r.height):
                pts = _rect_pts(r.x0, r.y0, r.x1, r.y1, H)
                rects.append({"pts": pts, "centroid": _centroid(pts), "bbox": _bbox(pts)})

    # group individual words into a single label per rectangle (avoids PDF block merging)
    words = []
    for w in page.get_text("words"):
        x0, y0, x1, y1, txt = w[0], w[1], w[2], w[3], w[4]
        if not txt.strip():
            continue
        pos = ((x0 + x1) / 2.0, H - (y0 + y1) / 2.0)
        words.append((pos, txt.strip()))

    labels = []
    for r in rects:
        inside = [(pos, txt) for pos, txt in words if _point_in_bbox(pos, r["bbox"])]
        if not inside:
            continue
        inside.sort(key=lambda t: (-t[0][1], t[0][0]))  # top->bottom, left->right
        labels.append({"text": " ".join(t[1] for t in inside), "pos": r["centroid"]})

    return assemble_pieces(rects, labels)
