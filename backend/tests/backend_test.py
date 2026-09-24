"""Backend tests for Ramp Assembler."""
import os
import io
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for ln in f:
            if ln.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = ln.split("=", 1)[1].strip().rstrip("/")

API = f"{BASE_URL}/api"


@pytest.fixture(scope="session")
def demo_plan():
    r = requests.post(f"{API}/seed")
    assert r.status_code == 200, r.text
    return r.json()["plan"]


def test_health():
    r = requests.get(f"{API}/")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_seed_dedupes(demo_plan):
    # Call seed again; ensure only one demo plan by name exists.
    r = requests.post(f"{API}/seed")
    assert r.status_code == 200
    plans = requests.get(f"{API}/plans").json()
    demos = [p for p in plans if p["name"] == "Sample Ramp Plan (demo)"]
    assert len(demos) == 1, f"expected 1 demo, got {len(demos)}"


def test_assembly_math(demo_plan):
    pid = demo_plan["id"]
    # re-fetch fresh plan id (seed re-created)
    plans = requests.get(f"{API}/plans").json()
    pid = [p for p in plans if p["name"] == "Sample Ramp Plan (demo)"][0]["id"]
    r = requests.get(f"{API}/plan/{pid}/assembly")
    assert r.status_code == 200
    data = r.json()
    pieces = data["pieces"]
    summary = data["summary"]
    assert len(pieces) == 7
    assert summary["piece_count"] == 7
    assert summary["total_rise_in"] == 32.0
    assert abs(summary["max_elev_ft"] - 2.667) < 0.01

    # Chaining + pitch
    prev_exit = 0.0
    for p in pieces:
        assert abs(p["base_elev_ft"] - prev_exit) < 1e-3
        if p["type"] == "ramp":
            assert abs(p["rise_in"] - p["length_ft"]) < 1e-3
        else:
            assert p["rise_in"] == 0
        prev_exit = p["exit_elev_ft"]

    # Turns
    turns = [p["turn_deg"] for p in pieces]
    assert turns == [0, 0, 90, 0, -90, 0, 0]
    # Headings must be 0 or 90
    for p in pieces:
        assert p["heading_deg"] in (0.0, 90.0), p["heading_deg"]


def test_placeholder_glb():
    for name in ("placeholder_ramp_12x4.glb", "placeholder_platform_5x5.glb"):
        r = requests.get(f"{API}/files/models/{name}")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("model/gltf-binary")
        assert r.content[:4] == b"glTF"


def test_plan_upload_from_sample():
    r = requests.get(f"{API}/samples/dxf")
    assert r.status_code == 200
    files = {"file": ("sample_plan.dxf", r.content, "application/dxf")}
    r2 = requests.post(f"{API}/plan/upload", files=files)
    assert r2.status_code == 200, r2.text
    p = r2.json()
    assert len(p["pieces"]) == 7
    # cleanup
    requests.delete(f"{API}/plan/{p['id']}")


def test_mapping_upload_from_sample():
    r = requests.get(f"{API}/samples/mapping")
    assert r.status_code == 200
    files = {"file": ("sample_mapping.csv", r.content, "text/csv")}
    r2 = requests.post(f"{API}/mapping/upload", files=files)
    assert r2.status_code == 200, r2.text
    entries = r2.json()["entries"]
    assert len(entries) >= 1
    r3 = requests.get(f"{API}/mapping")
    assert r3.status_code == 200
    assert len(r3.json()["entries"]) == len(entries)


def test_library_upload_step_and_resolves(demo_plan):
    # Get demo plan id
    plans = requests.get(f"{API}/plans").json()
    pid = [p for p in plans if p["name"] == "Sample Ramp Plan (demo)"][0]["id"]

    step_url = "https://raw.githubusercontent.com/mikedh/trimesh/main/models/featuretype.STEP"
    step_bytes = requests.get(step_url, timeout=30).content
    assert len(step_bytes) > 100

    files = {"file": ("featuretype.STEP", step_bytes, "application/step")}
    form = {"description": "12' RAMP", "type": "ramp", "length_ft": "12", "width_ft": "4"}
    r = requests.post(f"{API}/library/upload", files=files, data=form)
    assert r.status_code == 200, r.text
    lib = r.json()
    assert "glb_filename" in lib
    lib_id = lib["id"]

    try:
        r2 = requests.get(f"{API}/files/models/{lib['glb_filename']}")
        assert r2.status_code == 200
        assert r2.content[:4] == b"glTF"

        # Check assembly resolution — two "12' RAMP" pieces should be resolved
        asm = requests.get(f"{API}/plan/{pid}/assembly").json()
        ramps_12 = [p for p in asm["pieces"] if p["label"].strip().upper() == "12' RAMP"]
        assert len(ramps_12) == 2
        for p in ramps_12:
            assert p["resolved"] is True, f"Not resolved: {p}"
    finally:
        requests.delete(f"{API}/library/{lib_id}")


def test_export_glb(demo_plan):
    plans = requests.get(f"{API}/plans").json()
    pid = [p for p in plans if p["name"] == "Sample Ramp Plan (demo)"][0]["id"]
    r = requests.get(f"{API}/plan/{pid}/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("model/gltf-binary")
    assert r.content[:4] == b"glTF"
