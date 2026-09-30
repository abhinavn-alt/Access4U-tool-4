"""OpenCASCADE (OCP) utilities: read/normalize uploaded STEP parts, tessellate to
GLB for the viewer, and stitch the real STEP solids into a combined assembly STEP.

Canonical local frame for every piece (shared with the procedural placeholders):
  +X = length/flow, +Y = up, +Z = width; entry at origin, entry-end deck top at y=0.
"""
from __future__ import annotations

import io
import os
import tempfile

import numpy as np
import trimesh

from OCP.STEPControl import STEPControl_Reader, STEPControl_Writer, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.gp import gp_Trsf, gp_Vec, gp_Pnt, gp_Ax1, gp_Dir
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_Transform, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace,
)
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE
from OCP.TopoDS import TopoDS, TopoDS_Compound, TopoDS_Builder
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.Interface import Interface_Static

DECK_THICKNESS = 0.5
RAMP_COLOR = [34, 211, 238, 255]
PLATFORM_COLOR = [161, 161, 170, 255]


# --------------------------------------------------------------------- io
def read_step_from_bytes(data: bytes):
    fd, path = tempfile.mkstemp(suffix=".step")
    os.close(fd)
    try:
        with open(path, "wb") as f:
            f.write(data)
        r = STEPControl_Reader()
        if r.ReadFile(path) != IFSelect_RetDone:
            raise RuntimeError("Unreadable STEP file")
        r.TransferRoots()
        shape = r.OneShape()
        if shape.IsNull():
            raise RuntimeError("Empty STEP file")
        return shape
    finally:
        os.unlink(path)


def shape_to_step_bytes(shape, unit: str = "FT") -> bytes:
    Interface_Static.SetCVal_s("write.step.unit", unit)
    fd, path = tempfile.mkstemp(suffix=".step")
    os.close(fd)
    try:
        w = STEPControl_Writer()
        w.Transfer(shape, STEPControl_AsIs)
        if w.Write(path) != IFSelect_RetDone:
            raise RuntimeError("STEP write failed")
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.unlink(path)


# --------------------------------------------------------------- geometry
def _bbox(shape):
    bb = Bnd_Box()
    BRepBndLib.Add_s(shape, bb)
    mn = bb.CornerMin()
    mx = bb.CornerMax()
    return (mn.X(), mn.Y(), mn.Z(), mx.X(), mx.Y(), mx.Z())


def _xform(shape, trsf):
    return BRepBuilderAPI_Transform(shape, trsf, True).Shape()


def _translate(shape, dx, dy, dz):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(dx, dy, dz))
    return _xform(shape, t)


def _canonicalize(shape, length_ft: float):
    """Auto-orient (length->X, up->Y, width->Z), scale to feet, rest at origin."""
    b = _bbox(shape)
    ext = [b[3] - b[0], b[4] - b[1], b[5] - b[2]]
    L = int(np.argmax(ext))
    others = [i for i in range(3) if i != L]
    up = others[0] if ext[others[0]] <= ext[others[1]] else others[1]
    W = [i for i in others if i != up][0]

    M = [[0.0] * 3 for _ in range(3)]
    M[0][L] = 1.0
    M[1][up] = 1.0
    M[2][W] = 1.0
    det = (M[0][0] * (M[1][1] * M[2][2] - M[1][2] * M[2][1])
           - M[0][1] * (M[1][0] * M[2][2] - M[1][2] * M[2][0])
           + M[0][2] * (M[1][0] * M[2][1] - M[1][1] * M[2][0]))
    if det < 0:
        M[2] = [-v for v in M[2]]
    rot = gp_Trsf()
    rot.SetValues(M[0][0], M[0][1], M[0][2], 0,
                  M[1][0], M[1][1], M[1][2], 0,
                  M[2][0], M[2][1], M[2][2], 0)
    shape = _xform(shape, rot)

    b = _bbox(shape)
    span = (b[3] - b[0]) or 1.0
    sc = float(length_ft) / span
    st = gp_Trsf()
    st.SetScale(gp_Pnt(0, 0, 0), sc)
    shape = _xform(shape, st)

    b = _bbox(shape)
    shape = _translate(shape, -b[0], -b[1], -(b[2] + b[5]) / 2.0)
    return shape


def tessellate(shape, deflection: float = 0.2):
    BRepMesh_IncrementalMesh(shape, deflection, False, 0.5, True)
    verts = []
    faces = []
    off = 0
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = TopoDS.Face(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
            trsf = loc.Transformation()
            n = tri.NbNodes()
            for i in range(1, n + 1):
                p = tri.Node(i).Transformed(trsf)
                verts.append((p.X(), p.Y(), p.Z()))
            for i in range(1, tri.NbTriangles() + 1):
                a, b2, c = tri.Triangle(i).Get()
                faces.append((off + a - 1, off + b2 - 1, off + c - 1))
            off += n
        exp.Next()
    return np.array(verts, dtype=float), np.array(faces, dtype=int)


def process_uploaded_step(data: bytes, length_ft: float, piece_type: str):
    """Normalize an uploaded STEP part -> (glb_bytes, normalized_step_bytes).

    The normalized STEP is reusable directly in the assembly export; the GLB is the
    same geometry for the live viewer, both in the canonical feet/Y-up frame.
    """
    shape = read_step_from_bytes(data)
    shape = _canonicalize(shape, length_ft)

    verts, faces = tessellate(shape)
    # shift so the entry-end (X~0) deck top sits at y=0 (matches placeholder contract)
    length = max(verts[:, 0].max(), 1e-6) if len(verts) else 1.0
    entry_mask = verts[:, 0] <= 0.06 * length
    entry_top = float(verts[entry_mask, 1].max()) if entry_mask.any() else float(verts[:, 1].max())
    verts[:, 1] -= entry_top
    shape = _translate(shape, 0, -entry_top, 0)

    color = RAMP_COLOR if piece_type == "ramp" else PLATFORM_COLOR
    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    mesh.visual.face_colors = color
    buf = io.BytesIO()
    trimesh.Scene(mesh).export(buf, file_type="glb")

    step_bytes = shape_to_step_bytes(shape)
    return buf.getvalue(), step_bytes


# --------------------------------------------------------- primitives + assembly
def _platform(L, W, t=DECK_THICKNESS):
    return BRepPrimAPI_MakeBox(gp_Pnt(0, -t, -W / 2), gp_Pnt(L, 0, W / 2)).Shape()


def _ramp(L, W, t=DECK_THICKNESS):
    rise = L / 12.0
    poly = BRepBuilderAPI_MakePolygon(
        gp_Pnt(0, 0, 0), gp_Pnt(L, rise, 0), gp_Pnt(L, rise - t, 0), gp_Pnt(0, -t, 0), True
    )
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    prism = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, W)).Shape()
    return _translate(prism, 0, 0, -W / 2)


def _leg(x, height, size=0.18):
    if height <= 0.05:
        return None
    return BRepPrimAPI_MakeBox(gp_Pnt(x - size / 2, -height, -size / 2),
                               gp_Pnt(x + size / 2, 0.0, size / 2)).Shape()


def _place(shape, x, y, z, heading):
    r = gp_Trsf()
    r.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), -heading)
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, z))
    return _xform(shape, t.Multiplied(r))


def build_step(placed: list[dict], shape_resolver) -> bytes:
    """Assemble the real (or placeholder) solids into one combined STEP compound.

    `shape_resolver(piece)` returns a normalized TopoDS_Shape (canonical frame) for
    pieces backed by an uploaded STEP, or None to fall back to a procedural solid.
    """
    comp = TopoDS_Compound()
    builder = TopoDS_Builder()
    builder.MakeCompound(comp)

    for p in placed:
        L = float(p["length_ft"])
        W = float(p["width_ft"])
        base = float(p["base_elev_ft"])
        heading = float(p["heading_rad"])
        rise = float(p["rise_ft"])

        real = shape_resolver(p)
        if real is not None:
            builder.Add(comp, _place(real, p["entry_x"], base, p["entry_z"], heading))
            continue

        deck = _ramp(L, W) if p["type"] == "ramp" else _platform(L, W)
        builder.Add(comp, _place(deck, p["entry_x"], base, p["entry_z"], heading))
        if base > 0.05:
            for (x, deck_y) in ((0.0, 0.0), (L, rise if p["type"] == "ramp" else 0.0)):
                leg = _leg(x, base + deck_y)
                if leg is None:
                    continue
                for zc in (-W / 2 + 0.12, W / 2 - 0.12):
                    shifted = _translate(leg, 0, deck_y, zc)
                    builder.Add(comp, _place(shifted, p["entry_x"], base, p["entry_z"], heading))

    return shape_to_step_bytes(comp)
