"""Procedural 3D model generation + ramp assembly math.

Models are authored in a GLTF Y-up frame:
  * local +X -> flow / length direction
  * local +Y -> up (elevation / rise)
  * local +Z -> width
Piece "entry" sits at local origin; deck top surface at y = 0.

Ramps are pitched 1 inch rise per 1 foot (tan = 1/12 -> 4.76 deg). The ramp's
nominal length is the sloped panel length, so its horizontal run is
length*cos(angle) and its rise is length*sin(angle). Platforms are flat; their
footprint is 3 inches larger in both directions than the nominal size.
"""
from __future__ import annotations

import io
import math
import re

import numpy as np
import trimesh

DECK_THICKNESS = 0.5  # feet
RAMP_ANGLE = math.atan2(1.0, 12.0)        # 1 in rise per 12 in run -> 4.76 deg
COS_A = math.cos(RAMP_ANGLE)
SIN_A = math.sin(RAMP_ANGLE)
PLATFORM_OVERSIZE = 0.25                   # 3 inches, both directions
PLATFORM_DROP_FT = 34.0 / 12.0             # platform deck sits 34" below the ramp exit
RAMP_PLAT_GAP_FT = 0.5 / 12.0              # 0.5" gap between a ramp end and the platform
SLOPED = ("ramp", "starter")               # starter chains like a ramp (0.25ft already removed)


def run_for(piece_type: str, length_ft: float) -> float:
    """Horizontal run a piece contributes to the layout."""
    return float(length_ft) * COS_A if piece_type in SLOPED else float(length_ft)


def rise_for(piece_type: str, length_ft: float) -> float:
    return float(length_ft) * SIN_A if piece_type in SLOPED else 0.0


def placeholder_name(piece_type: str, length_ft: float, width_ft: float) -> str:
    return f"placeholder2_{piece_type}_{length_ft:g}x{width_ft:g}.glb"


_PH_RE = re.compile(r"placeholder2_(ramp|platform|starter)_([\d.]+)x([\d.]+)\.glb$")


def parse_placeholder_name(name: str):
    m = _PH_RE.match(name)
    if not m:
        return None
    return m.group(1), float(m.group(2)), float(m.group(3))


def build_piece_glb(piece_type: str, length_ft: float, width_ft: float) -> bytes:
    L = float(length_ft)
    W = float(width_ft)
    t = DECK_THICKNESS

    if piece_type in SLOPED:
        run = L * COS_A
        rise = L * SIN_A
        v = np.array([
            [0.0, 0.0, -W / 2], [run, rise, -W / 2], [run, rise, W / 2], [0.0, 0.0, W / 2],
            [0.0, -t, -W / 2], [run, rise - t, -W / 2], [run, rise - t, W / 2], [0.0, -t, W / 2],
        ])
        color = [34, 211, 238, 255]
    else:
        ox = PLATFORM_OVERSIZE / 2.0
        x0, x1 = -ox, L + ox
        hw = (W + PLATFORM_OVERSIZE) / 2.0
        v = np.array([
            [x0, 0.0, -hw], [x1, 0.0, -hw], [x1, 0.0, hw], [x0, 0.0, hw],
            [x0, -t, -hw], [x1, -t, -hw], [x1, -t, hw], [x0, -t, hw],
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
    """Chain pieces along a moving connection point.

    * ramp / starter: entry sits at the connection point; advances the connection by
      its horizontal run and raises the continuous deck elevation by its rise.
    * platform: deck is dropped PLATFORM_DROP_FT below the current deck elevation and
      its near edge sits RAMP_PLAT_GAP_FT from the previous ramp end; it does NOT change
      the continuous deck elevation, so the ramp after it resumes at the same height. The
      connection advances past the platform's far edge (+ one more gap).
    * lateral_in: per-piece sideways shift (inches) along the piece width; starts centered.
    """
    cx = cz = c_elev = heading = 0.0  # connection point (world) + continuous deck elevation
    ox = PLATFORM_OVERSIZE / 2.0
    prev_type = None
    prev_heading = 0.0
    placed = []
    for idx, p in enumerate(pieces):
        L = float(p["length_ft"])
        W = float(p["width_ft"])
        ptype = p["type"]
        lateral_ft = float(p.get("lateral_in", 0.0)) / 12.0
        forward_ft = float(p.get("forward_in", 0.0)) / 12.0

        p["_resolved"] = False
        model_url = model_resolver(p)
        if not model_url:
            model_url = f"/api/files/models/{placeholder_name(ptype, L, W)}"

        ch, sh = math.cos(heading), math.sin(heading)
        # lateral = piece local +Z (perpendicular); forward = piece local +X (flow) after -heading rot
        lat_dx = -sh * lateral_ft
        lat_dz = ch * lateral_ft
        fwd_dx = ch * forward_ft
        fwd_dz = sh * forward_ft
        off_dx = lat_dx + fwd_dx
        off_dz = lat_dz + fwd_dz
        clear = 0.0

        if ptype == "platform":
            run = 0.0
            rise = 0.0
            off = RAMP_PLAT_GAP_FT + ox           # entry origin past the ramp end
            entry_x = cx + off * ch + off_dx
            entry_z = cz + off * sh + off_dz
            base_elev = c_elev - PLATFORM_DROP_FT
            exit_elev = base_elev
            vis_len = L
            adv = L + 2.0 * ox + 2.0 * RAMP_PLAT_GAP_FT  # past far edge + one more gap
            new_cx = cx + adv * ch
            new_cz = cz + adv * sh
            new_elev = c_elev                      # continuous ramp line unchanged
        else:  # ramp or starter (sloped)
            run = run_for(ptype, L)
            rise = rise_for(ptype, L)
            # auto-clearance: a ramp coming off a platform is pushed along the platform's
            # forward direction so its rotated footprint never intersects the platform and
            # the nearest corner keeps the 0.5" gap from the platform edge (pivot = centerline entry).
            base_ex, base_ez = cx, cz
            if prev_type == "platform":
                phi = heading - prev_heading
                clear = (W / 2.0) * abs(math.sin(phi))
                base_ex += clear * math.cos(prev_heading)
                base_ez += clear * math.sin(prev_heading)
            entry_x = base_ex + off_dx
            entry_z = base_ez + off_dz
            base_elev = c_elev
            exit_elev = base_elev + rise
            vis_len = run
            new_cx = base_ex + run * ch
            new_cz = base_ez + run * sh
            new_elev = c_elev + rise

        h = heading
        placed.append({
            "id": p.get("id", str(idx)),
            "index": idx,
            "label": p.get("label", ""),
            "type": ptype,
            "length_ft": round(L, 3),
            "width_ft": round(W, 3),
            "run_ft": round(run, 4),
            "vis_len_ft": round(vis_len, 4),
            "lateral_in": round(float(p.get("lateral_in", 0.0)), 2),
            "forward_in": round(float(p.get("forward_in", 0.0)), 2),
            "auto_clear_in": round(clear * 12.0, 2),
            "heading_rad": round(h, 6),
            "heading_deg": round(math.degrees(h), 2),
            "turn_deg": round(float(p.get("turn_deg", 0.0)), 2),
            "entry_x": round(entry_x, 4),
            "entry_z": round(entry_z, 4),
            "base_elev_ft": round(base_elev, 4),
            "rise_ft": round(rise, 4),
            "rise_in": round(rise * 12.0, 2),
            "exit_elev_ft": round(exit_elev, 4),
            "model_url": model_url,
            "resolved": bool(p.get("_resolved", False)),
        })

        cx, cz, c_elev = new_cx, new_cz, new_elev
        prev_type = ptype
        prev_heading = h
        heading += math.radians(float(p.get("turn_deg", 0.0)))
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
        "ramp_count": sum(1 for p in placed if p["type"] in SLOPED),
        "platform_count": sum(1 for p in placed if p["type"] == "platform"),
    }
