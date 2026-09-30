"""Backend tests for Ramp Assembler (STEP embedding & PDF parser)."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for ln in f:
            if ln.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = ln.split("=", 1)[1].strip().rstrip("/")

API = f"{BASE_URL}/api"
STEP_URL = "https://raw.githubusercontent.com/mikedh/trimesh/main/models/featuretype.STEP"


def _demo_pid():
    plans = requests.get(f"{API}/plans", timeout=30).json()
    return [p for p in plans if p["name"] == "Sample Ramp Plan (demo)"][0]["id"]


# ---------- Regression: seed + assembly math ----------
@pytest.fixture(scope="session", autouse=True)
def seeded():
    r = requests.post(f"{API}/seed", timeout=60)
    assert r.status_code == 200, r.text
    return r.json()["plan"]


def test_health():
    r = requests.get(f"{API}/", timeout=30)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_seed_creates_demo_and_mapping():
    pid = _demo_pid()
    plan = requests.get(f"{API}/plan/{pid}", timeout=30).json()
    assert len(plan["pieces"]) == 7
    mapping = requests.get(f"{API}/mapping", timeout=30).json()
    assert len(mapping["entries"]) >= 4


def test_assembly_math():
    pid = _demo_pid()
    data = requests.get(f"{API}/plan/{pid}/assembly", timeout=30).json()
    pieces, summary = data["pieces"], data["summary"]
    assert len(pieces) == 7
    assert summary["total_rise_in"] == 32.0
    assert abs(summary["max_elev_ft"] - 2.667) < 0.01

    prev_exit = 0.0
    for p in pieces:
        assert abs(p["base_elev_ft"] - prev_exit) < 1e-3
        if p["type"] == "ramp":
            assert abs(p["rise_in"] - p["length_ft"]) < 1e-3
        else:
            assert p["rise_in"] == 0
        prev_exit = p["exit_elev_ft"]

    assert [p["turn_deg"] for p in pieces] == [0, 0, 90, 0, -90, 0, 0]


# ---------- REAL STEP embedding: upload → glb+step → assembly resolves ----------
def test_step_upload_and_assembly_resolution_and_export_size():
    pid = _demo_pid()

    # Baseline placeholder export size (no matching library items)
    exp0 = requests.get(f"{API}/plan/{pid}/export", timeout=120)
    assert exp0.status_code == 200
    assert exp0.headers["content-type"].startswith("application/step")
    assert exp0.content[:15].startswith(b"ISO-10303-21;")
    fn0 = exp0.headers.get("content-disposition", "")
    assert ".step" in fn0
    placeholder_size = len(exp0.content)

    # Upload a real STEP for "12' RAMP"
    step_bytes = requests.get(STEP_URL, timeout=60).content
    assert len(step_bytes) > 500
    files = {"file": ("featuretype.STEP", step_bytes, "application/step")}
    form = {"description": "12' RAMP", "type": "ramp", "length_ft": "12", "width_ft": "4"}
    r = requests.post(f"{API}/library/upload", files=files, data=form, timeout=180)
    assert r.status_code == 200, r.text
    lib = r.json()
    assert "glb_filename" in lib and "step_filename" in lib
    lib_id = lib["id"]

    try:
        # GLB served ok
        g = requests.get(f"{API}/files/models/{lib['glb_filename']}", timeout=60)
        assert g.status_code == 200
        assert g.content[:4] == b"glTF"

        # Assembly resolution: two 12' RAMP pieces true, others false
        asm = requests.get(f"{API}/plan/{pid}/assembly", timeout=60).json()
        ramps_12 = [p for p in asm["pieces"] if p["label"].strip().upper() == "12' RAMP"]
        others = [p for p in asm["pieces"] if p["label"].strip().upper() != "12' RAMP"]
        assert len(ramps_12) == 2
        for p in ramps_12:
            assert p["resolved"] is True
        for p in others:
            assert p["resolved"] is False

        # Export STEP now with embedded real solid → substantially larger
        exp1 = requests.get(f"{API}/plan/{pid}/export", timeout=180)
        assert exp1.status_code == 200
        assert exp1.headers["content-type"].startswith("application/step")
        assert exp1.content[:15].startswith(b"ISO-10303-21;")
        real_size = len(exp1.content)
        print(f"placeholder_size={placeholder_size} real_size={real_size}")
        assert real_size > 1_000_000, f"expected >1MB, got {real_size} (placeholder was {placeholder_size})"
        assert real_size > placeholder_size * 2
    finally:
        # Cleanup: remove uploaded library item and reseed so env is clean
        requests.delete(f"{API}/library/{lib_id}", timeout=30)
        requests.post(f"{API}/seed", timeout=60)


# ---------- PDF parser robustness ----------
def test_pdf_sample_parses_to_seven_pieces():
    r = requests.get(f"{API}/samples/pdf", timeout=60)
    assert r.status_code == 200
    pdf_bytes = r.content
    assert pdf_bytes[:4] == b"%PDF"

    files = {"file": ("sample_plan.pdf", pdf_bytes, "application/pdf")}
    r2 = requests.post(f"{API}/plan/upload", files=files, timeout=120)
    assert r2.status_code == 200, r2.text
    plan = r2.json()
    pieces = plan["pieces"]
    assert len(pieces) == 7, f"expected 7 pieces, got {len(pieces)}"

    types = [p["type"] for p in pieces]
    assert types.count("ramp") >= 1 and types.count("platform") >= 1

    for p in pieces:
        if p["type"] == "ramp":
            assert abs(p["width_ft"] - 4) < 0.5, p
        elif p["type"] == "platform":
            dims = sorted([p["length_ft"], p["width_ft"]])
            assert dims in ([4, 4], [5, 5]) or (
                abs(dims[0] - 4) < 0.5 and abs(dims[1] - 4) < 0.5
            ) or (
                abs(dims[0] - 5) < 0.5 and abs(dims[1] - 5) < 0.5
            ), p

    # cleanup uploaded plan
    requests.delete(f"{API}/plan/{plan['id']}", timeout=30)


# ---------- STEP export validity on clean env ----------
def test_export_step_is_valid_iso10303():
    pid = _demo_pid()
    r = requests.get(f"{API}/plan/{pid}/export", timeout=120)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/step")
    head = r.content[:60]
    assert head.startswith(b"ISO-10303-21;"), head
    # Should also contain END-ISO-10303-21 marker at the end
    assert b"END-ISO-10303-21;" in r.content[-200:]
