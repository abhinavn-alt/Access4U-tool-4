"""Assemble a downloadable STEP (AP203) file from the computed ramp assembly.

Uses the OpenCASCADE kernel (OCP) to build dimensionally-accurate B-rep solids
for each piece (feet units, matching the plan + 1in/1ft pitch), transform them
into place, and write a single combined STEP compound.

Local frame per piece (same as the GLB viewer):
  +X = length/flow, +Y = up (elevation), +Z = width; entry at origin, deck top y=0.
"""
from __future__ import annotations

import io
import os
import tempfile

from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_Transform, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace,
)
from OCP.gp import gp_Trsf, gp_Vec, gp_Ax1, gp_Pnt, gp_Dir
from OCP.TopoDS import TopoDS_Compound, TopoDS_Builder
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone

DECK_THICKNESS = 0.5


def _platform(L, W, t=DECK_THICKNESS):
    return BRepPrimAPI_MakeBox(gp_Pnt(0, -t, -W / 2), gp_Pnt(L, 0, W / 2)).Shape()


def _leg(x, W, height, size=0.18):
    """A support post at footprint corner columns, from ground up to deck underside."""
    if height <= 0.05:
        return None
    return BRepPrimAPI_MakeBox(
        gp_Pnt(x - size / 2, -height, -size / 2), gp_Pnt(x + size / 2, 0.0, size / 2)
    ).Shape()


def _ramp(L, W, t=DECK_THICKNESS):
    rise = L / 12.0
    poly = BRepBuilderAPI_MakePolygon(
        gp_Pnt(0, 0, 0), gp_Pnt(L, rise, 0), gp_Pnt(L, rise - t, 0), gp_Pnt(0, -t, 0), True
    )
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    prism = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, W)).Shape()
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(0, 0, -W / 2))
    return BRepBuilderAPI_Transform(prism, tr, True).Shape()


def _place(shape, x, y, z, heading):
    r = gp_Trsf()
    r.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), -heading)
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, z))
    return BRepBuilderAPI_Transform(shape, t.Multiplied(r), True).Shape()


def build_step(placed: list[dict]) -> bytes:
    comp = TopoDS_Compound()
    builder = TopoDS_Builder()
    builder.MakeCompound(comp)

    for p in placed:
        L = float(p["length_ft"])
        W = float(p["width_ft"])
        base = float(p["base_elev_ft"])
        heading = float(p["heading_rad"])
        rise = float(p["rise_ft"])
        deck = _ramp(L, W) if p["type"] == "ramp" else _platform(L, W)
        builder.Add(comp, _place(deck, p["entry_x"], base, p["entry_z"], heading))

        # support legs down to the ground (y=0 world) at the four footprint corners
        if base > 0.05:
            for (x, deck_y) in ((0.0, 0.0), (L, rise if p["type"] == "ramp" else 0.0)):
                leg = _leg(x, W, base + deck_y)
                if leg is None:
                    continue
                for zc in (-W / 2 + 0.12, W / 2 - 0.12):
                    lt = gp_Trsf()
                    lt.SetTranslation(gp_Vec(0, deck_y, zc))
                    shifted = BRepBuilderAPI_Transform(leg, lt, True).Shape()
                    builder.Add(comp, _place(shifted, p["entry_x"], base, p["entry_z"], heading))

    fd, path = tempfile.mkstemp(suffix=".step")
    os.close(fd)
    try:
        writer = STEPControl_Writer()
        writer.Transfer(comp, STEPControl_AsIs)
        status = writer.Write(path)
        if status != IFSelect_RetDone:
            raise RuntimeError("STEP write failed")
        with open(path, "rb") as f:
            return f.read()
    finally:
        os.unlink(path)
