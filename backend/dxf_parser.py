"""Parse a top-view ramp plan DXF into an ordered sequence of pieces.

Strategy (robust & geometry-driven):
  * Each piece footprint is a closed rectangle (LWPOLYLINE / POLYLINE with 4 pts).
  * TEXT / MTEXT entities carry the human label (size in feet + ramp/platform).
  * Associate each rectangle with the label whose insertion point lies inside it
    (fallback: nearest label).
  * Order rectangles by nearest-neighbour chaining starting from an end piece.
  * Heading of each piece is derived from the centroid chain; the per-piece
    `turn_deg` is the heading change into the next piece.
"""
from __future__ import annotations

import math
import re
import uuid

import ezdxf


def _parse_label(text: str):
    """Extract (type, length_ft, width_ft) from a plan label string."""
    t = (text or "").lower()
    ptype = "ramp" if "ramp" in t else ("platform" if ("platform" in t or "plat" in t or "landing" in t) else None)
    # grab numbers (supports 4', 4 ft, 4x4, 4 x 4, decimals)
    nums = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)", t)]
    length = nums[0] if nums else None
    width = nums[1] if len(nums) > 1 else None
    return ptype, length, width


def _poly_points(e):
    try:
        if e.dxftype() == "LWPOLYLINE":
            return [(p[0], p[1]) for p in e.get_points()]
        if e.dxftype() == "POLYLINE":
            return [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    except Exception:
        return []
    return []


def _centroid(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _point_in_bbox(pt, bb, pad=0.0):
    return (bb[0] - pad) <= pt[0] <= (bb[2] + pad) and (bb[1] - pad) <= pt[1] <= (bb[3] + pad)


def parse_dxf(path: str) -> list[dict]:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()

    rects = []
    for e in msp:
        if e.dxftype() in ("LWPOLYLINE", "POLYLINE"):
            pts = _poly_points(e)
            if len(pts) >= 4:
                # dedupe closing point
                if len(pts) > 4 and pts[0] == pts[-1]:
                    pts = pts[:-1]
                if len(pts) == 4:
                    rects.append({"pts": pts, "centroid": _centroid(pts), "bbox": _bbox(pts)})

    labels = []
    for e in msp:
        if e.dxftype() == "TEXT":
            labels.append({"text": e.dxf.text, "pos": (e.dxf.insert.x, e.dxf.insert.y)})
        elif e.dxftype() == "MTEXT":
            labels.append({"text": e.text, "pos": (e.dxf.insert.x, e.dxf.insert.y)})

    return assemble_pieces(rects, labels)


def _label_is_piece(lbl):
    if not lbl:
        return False
    t = lbl.lower()
    if any(k in t for k in ("ramp", "platform", "plat", "landing")):
        return True
    return bool(re.search(r"\d", t))


def _keeps_piece(r, med):
    t = (r.get("label") or "").lower()
    if any(k in t for k in ("ramp", "platform", "plat", "landing")):
        return True
    return bool(re.search(r"\d", t)) and r["_area"] >= 0.25 * med


def _clean_rects(rects):
    """Dedupe repeated vector rectangles, drop sheet borders, keep labeled pieces."""
    for r in rects:
        bb = r["bbox"]
        r["_w"] = bb[2] - bb[0]
        r["_h"] = bb[3] - bb[1]
        r["_area"] = max(r["_w"] * r["_h"], 1e-9)

    kept = []
    for r in sorted(rects, key=lambda x: -x["_area"]):
        cx, cy = r["centroid"]
        msize = max(min(r["_w"], r["_h"]), 1e-6)
        dup = False
        for k in kept:
            kx, ky = k["centroid"]
            dist = ((cx - kx) ** 2 + (cy - ky) ** 2) ** 0.5
            ar = r["_area"] / k["_area"]
            if dist < 0.35 * msize and 0.5 < ar <= 1.0:
                dup = True
                break
        if not dup:
            kept.append(r)

    areas = sorted(k["_area"] for k in kept)
    med = areas[len(areas) // 2] if areas else 0.0
    filtered = []
    for r in kept:
        contained = sum(1 for o in kept if o is not r and _point_in_bbox(o["centroid"], r["bbox"]))
        if r["_area"] > 2.5 * med and contained >= 3:
            continue  # enclosing sheet frame / border
        filtered.append(r)
    kept = filtered or kept

    piece_like = [r for r in kept if _keeps_piece(r, med)]
    if len(piece_like) >= max(1, len(kept) // 3):
        kept = piece_like
    return kept


def assemble_pieces(rects, labels):
    """Shared: associate labels, order pieces, derive headings/turns. Used by DXF + PDF."""
    if not rects:
        return []
    for r in rects:
        r["label"] = None
        for lb in labels:
            if _point_in_bbox(lb["pos"], r["bbox"], pad=0.0):
                r["label"] = lb["text"]
                break
        if r["label"] is None and labels:
            cx, cy = r["centroid"]
            nearest = min(labels, key=lambda lb: (lb["pos"][0] - cx) ** 2 + (lb["pos"][1] - cy) ** 2)
            r["label"] = nearest["text"]

    rects = _clean_rects(rects)
    if not rects:
        return []

    ordered = _order_by_chain(rects)
    centroids = [r["centroid"] for r in ordered]
    headings = []
    n = len(ordered)
    for i in range(n):
        if n == 1:
            ref = (1.0, 0.0)
        elif i > 0:
            ref = (centroids[i][0] - centroids[i - 1][0], centroids[i][1] - centroids[i - 1][1])
        else:
            ref = (centroids[i + 1][0] - centroids[i][0], centroids[i + 1][1] - centroids[i][1])
        headings.append(_piece_heading(ordered[i]["pts"], ref))

    # auto-detect drawing-units-per-foot from pieces whose label gives a length
    # (DXF -> ~1, PDF points -> ~scale). Used only for geometry dimension fallback.
    ratios = []
    for r in ordered:
        _, lab_len, _ = _parse_label(r["label"] or "")
        if lab_len and lab_len > 0:
            bx = r["bbox"][2] - r["bbox"][0]
            by = r["bbox"][3] - r["bbox"][1]
            ratios.append(max(bx, by) / lab_len)
    ratios.sort()
    scale = ratios[len(ratios) // 2] if ratios else 1.0
    if scale <= 0:
        scale = 1.0

    pieces = []
    for i, r in enumerate(ordered):
        ptype, length, width = _parse_label(r["label"] or "")
        bx = (r["bbox"][2] - r["bbox"][0]) / scale
        by = (r["bbox"][3] - r["bbox"][1]) / scale
        geo_len = max(bx, by)
        geo_wid = min(bx, by)
        if ptype is None:
            ptype = "platform" if abs(bx - by) < 0.15 * max(bx, by, 1e-6) else "ramp"
        if length is None:
            length = round(geo_len, 2)
        if width is None:
            width = round(geo_wid, 2) if geo_wid > 0.1 else 4.0
        if i < n - 1:
            turn = math.degrees(_norm_angle(headings[i + 1] - headings[i]))
        else:
            turn = 0.0
        pieces.append({
            "id": str(uuid.uuid4()),
            "label": (r["label"] or f"Piece {i+1}").strip(),
            "type": ptype,
            "length_ft": float(length),
            "width_ft": float(width),
            "turn_deg": round(turn, 2),
        })
    return pieces


def _piece_heading(pts, ref):
    """Heading (rad) of the rectangle edge axis best aligned with `ref`,
    signed to point in the same direction as `ref`."""
    import math as _m
    # two edge directions of the rectangle
    e0 = (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    e1 = (pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
    rlen = _m.hypot(ref[0], ref[1]) or 1.0
    rx, ry = ref[0] / rlen, ref[1] / rlen
    best_dot, best_ang = -2.0, 0.0
    for ex, ey in (e0, e1):
        elen = _m.hypot(ex, ey)
        if elen < 1e-9:
            continue
        ux, uy = ex / elen, ey / elen
        for sx, sy in ((ux, uy), (-ux, -uy)):
            dot = sx * rx + sy * ry
            if dot > best_dot:
                best_dot, best_ang = dot, _m.atan2(sy, sx)
    return best_ang


def _norm_angle(a):
    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return a


def _order_by_chain(rects):
    n = len(rects)
    if n <= 2:
        return rects
    cents = [r["centroid"] for r in rects]

    def d(i, j):
        return (cents[i][0] - cents[j][0]) ** 2 + (cents[i][1] - cents[j][1]) ** 2

    # start from the rect that is the extreme (min x then min y) -> a natural endpoint
    start = min(range(n), key=lambda i: (cents[i][0], cents[i][1]))
    visited = {start}
    order = [start]
    cur = start
    while len(order) < n:
        nxt = min((i for i in range(n) if i not in visited), key=lambda i: d(cur, i))
        order.append(nxt)
        visited.add(nxt)
        cur = nxt
    return [rects[i] for i in order]
