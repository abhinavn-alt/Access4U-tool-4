"""Parse a mapping sheet (CSV or XLSX): plan description -> 3D file (+ optional attrs)."""
from __future__ import annotations

import csv
import io

from openpyxl import load_workbook

# accepted header aliases (lowercased)
DESC_KEYS = {"description", "plan description", "plan_description", "label", "name", "plan"}
FILE_KEYS = {"file", "3d file", "3d_file", "step", "step file", "step_file", "filename", "model"}
TYPE_KEYS = {"type", "kind"}
LEN_KEYS = {"length", "length_ft", "length (ft)", "len"}
WID_KEYS = {"width", "width_ft", "width (ft)", "wid"}


def _match(header, keys):
    h = (header or "").strip().lower()
    return h in keys


def _rows_from_csv(content: bytes):
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text))
    return [row for row in reader if any(c.strip() for c in row)]


def _rows_from_xlsx(content: bytes):
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    rows = []
    for r in ws.iter_rows(values_only=True):
        if r is None:
            continue
        cells = ["" if c is None else str(c) for c in r]
        if any(c.strip() for c in cells):
            rows.append(cells)
    return rows


def parse_mapping(filename: str, content: bytes) -> list[dict]:
    rows = _rows_from_xlsx(content) if filename.lower().endswith((".xlsx", ".xlsm")) else _rows_from_csv(content)
    if not rows:
        return []

    header = rows[0]
    idx = {"desc": None, "file": None, "type": None, "len": None, "wid": None}
    for i, h in enumerate(header):
        if _match(h, DESC_KEYS):
            idx["desc"] = i
        elif _match(h, FILE_KEYS):
            idx["file"] = i
        elif _match(h, TYPE_KEYS):
            idx["type"] = i
        elif _match(h, LEN_KEYS):
            idx["len"] = i
        elif _match(h, WID_KEYS):
            idx["wid"] = i

    # fallback: assume first col = desc, second = file
    if idx["desc"] is None:
        idx["desc"] = 0
    if idx["file"] is None:
        idx["file"] = 1 if len(header) > 1 else 0

    entries = []

    def cell(row, key):
        i = idx[key]
        if i is None or i >= len(row):
            return None
        v = row[i].strip()
        return v or None

    for row in rows[1:]:
        desc = cell(row, "desc")
        fname = cell(row, "file")
        if not desc:
            continue
        e = {"description": desc, "file": fname}
        t = cell(row, "type")
        if t:
            e["type"] = t.lower()
        for k, dst in (("len", "length_ft"), ("wid", "width_ft")):
            v = cell(row, k)
            if v:
                try:
                    e[dst] = float("".join(ch for ch in v if (ch.isdigit() or ch == ".")))
                except ValueError:
                    pass
        entries.append(e)
    return entries
