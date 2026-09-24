"""Procedural 3D model generation + ramp assembly math.

Models are authored in a GLTF Y-up frame:
  * local +X -> flow / length direction
  * local +Y -> up (elevation / rise)
  * local +Z -> width
Piece "entry" sits at local origin; deck top surface at y = 0.
"""
from __future__ import annotations

import io
import math
import re

import numpy as np
import trimesh

DECK_THICKNESS = 0.5  # feet
RISE_PER_FOOT = 1.0 / 12.0  # 1 inch per foot


def rise_for(piece_type: str, length_ft: float) -> float:
    return length_ft * RISE_PER_FOOT if piece_type == "ramp" else 0.0


def placeholder_name(piece_type: str, length_ft: float, width_ft: float) -> str:
    return f"placeholder_{piece_type}_{length_ft:g}x{width_ft:g}.glb"


_PH_RE = re.compile(r"placeholder_(ramp|platform)_([\d.]+)x([\d.]+)\.glb$")


def parse_placeholder_name(name: str):
    m = _PH_RE.match(name)
    if not m:
        return None
    return m.group(1), float(m.group(2)), float(m.group(3))


def build_piece_glb(piece_type: str, length_ft: float, width_ft: float) -> bytes:
    L = float(length_ft)
    W = float(width_ft)
    t = DECK_THICKNESS

    if piece_type == "ramp":
        rise = rise_for("ramp", L)
        v = np.array([
            [0.0, 0.0, -W / 2], [L, rise, -W / 2], [L, rise, W / 2], [0.0, 0.0, W / 2],
            [0.0, -t, -W / 2], [L, rise - t, -W / 2], [L, rise - t, W / 2], [0.0, -t, W / 2],
        ])
        color = [34, 211, 238, 255]
    else:
        v = np.array([
            [0.0, 0.0, -W / 2], [L, 0.0, -W / 2], [L, 0.0, W / 2], [0.0, 0.0, W / 2],
            [0.0, -t, -W / 2], [L, -t, -W / 2], [L, -t, W / 2], [0.0, -t, W / 2],
        ])
        color = [161, 161, 170, 255]

    faces = np.array([
        [0, 1, 2], [0, 2, 3],
        [4, 6, 5], [4, 7, 6],
        [1, 5, 6], [1, 6, 2],
        [0, 3, 7], [0, 7, 4],
        [0, 4, 5], [0, 5, 1],
        [3, 2, 6], [3, 6, 7],
    ])
    mesh = trimesh.Trimesh(vertices=v, faces=faces, process=False)
    mesh.visual.face_colors = color
    buf = io.BytesIO()
    trimesh.Scene(mesh).export(buf, file_type="glb")
    return buf.getvalue()


def build_placeholder_glb(name: str) -> bytes | None:
    parsed = parse_placeholder_name(name)
    if not parsed:
        return None
    ptype, L, W = parsed
    return build_piece_glb(ptype, L, W)


def compute_assembly(pieces: list[dict], model_resolver) -> list[dict]:
    x = z = elev = heading = 0.0
    placed = []
    for idx, p in enumerate(pieces):
        L = float(p["length_ft"])
        W = float(p["width_ft"])
        ptype = p["type"]
        rise = rise_for(ptype, L)

        p["_resolved"] = False
        model_url = model_resolver(p)
        if not model_url:
            model_url = f"/api/files/models/{placeholder_name(ptype, L, W)}"

        entry_x, entry_z, base_elev, h = x, z, elev, heading
        x += L * math.cos(heading)
        z += L * math.sin(heading)
        elev += rise
        heading += math.radians(float(p.get("turn_deg", 0.0)))

        placed.append({
            "id": p.get("id", str(idx)),
            "index": idx,
            "label": p.get("label", ""),
            "type": ptype,
            "length_ft": round(L, 3),
            "width_ft": round(W, 3),
            "heading_rad": round(h, 6),
            "heading_deg": round(math.degrees(h), 2),
            "turn_deg": round(float(p.get("turn_deg", 0.0)), 2),
            "entry_x": round(entry_x, 4),
            "entry_z": round(entry_z, 4),
            "base_elev_ft": round(base_elev, 4),
            "rise_ft": round(rise, 4),
            "rise_in": round(rise * 12.0, 2),
            "exit_elev_ft": round(base_elev + rise, 4),
            "model_url": model_url,
            "resolved": bool(p.get("_resolved", False)),
        })
    return placed


def assembly_summary(placed: list[dict]) -> dict:
    if not placed:
        return {"total_length_ft": 0, "total_rise_ft": 0, "total_rise_in": 0,
                "max_elev_ft": 0, "piece_count": 0, "ramp_count": 0, "platform_count": 0}
    total_len = sum(p["length_ft"] for p in placed)
    total_rise = sum(p["rise_ft"] for p in placed)
    max_elev = max(p["exit_elev_ft"] for p in placed)
    return {
        "total_length_ft": round(total_len, 2),
        "total_rise_ft": round(total_rise, 3),
        "total_rise_in": round(total_rise * 12.0, 1),
        "max_elev_ft": round(max_elev, 3),
        "piece_count": len(placed),
        "ramp_count": sum(1 for p in placed if p["type"] == "ramp"),
        "platform_count": sum(1 for p in placed if p["type"] == "platform"),
    }
