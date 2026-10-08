"""Backend tests for the STEP export units bug fix.

Verifies that assembled STEP exports have correct physical dimensions in feet:
- STEP file declares FOOT length unit
- CARTESIAN_POINT coordinate extents match expected feet dimensions (not mm)
"""
import os
import re
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL must be set"
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _poll_until_done(api, job_id, timeout_s=120):
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        r = api.get(f"{API}/export/{job_id}/status", timeout=30)
        assert r.status_code == 200, f"status {r.status_code}: {r.text}"
        last = r.json()
        if last["status"] == "done":
            return last
        if last["status"] == "error":
            pytest.fail(f"Export job errored: {last.get('error')}")
        time.sleep(2)
    pytest.fail(f"Export job did not finish in {timeout_s}s. Last: {last}")


# ---------- Deterministic unit test with placeholder platform ----------
class TestStepExportUnitsDeterministic:
    plan_id = None

    def test_01_create_plan(self, api):
        r = api.post(f"{API}/plan/create", json={"name": "UNIT_TEST_FEET"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert "id" in data
        TestStepExportUnitsDeterministic.plan_id = data["id"]
        assert data["name"] == "UNIT_TEST_FEET"

    def test_02_add_placeholder_piece(self, api):
        pid = TestStepExportUnitsDeterministic.plan_id
        payload = {"pieces": [{
            "id": "a", "label": "ph_unmatched_label_xyz",
            "type": "platform", "length_ft": 5, "width_ft": 3, "turn_deg": 0
        }]}
        r = api.put(f"{API}/plan/{pid}/pieces", json=payload)
        assert r.status_code == 200, r.text
        assert len(r.json()["pieces"]) == 1

    def test_03_start_export(self, api):
        pid = TestStepExportUnitsDeterministic.plan_id
        r = api.post(f"{API}/plan/{pid}/export", json={"filename": "unit_test"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert "job_id" in body
        assert body["filename"].endswith(".step")
        TestStepExportUnitsDeterministic.job_id = body["job_id"]
        TestStepExportUnitsDeterministic.filename = body["filename"]

    def test_04_poll_done(self, api):
        job_id = TestStepExportUnitsDeterministic.job_id
        status = _poll_until_done(api, job_id, timeout_s=90)
        assert status["status"] == "done"
        assert status["size"] > 0

    def test_05_download_and_check_units(self, api):
        job_id = TestStepExportUnitsDeterministic.job_id
        r = api.get(f"{API}/export/{job_id}/download", timeout=60)
        assert r.status_code == 200, r.text[:300]
        content = r.content
        # Content-Disposition filename check
        cd = r.headers.get("content-disposition", "")
        assert TestStepExportUnitsDeterministic.filename in cd, f"Content-Disposition: {cd}"

        # Must be a valid STEP file
        text = content.decode("latin-1", errors="replace")
        assert text.startswith("ISO-10303-21;"), f"Not a STEP file; starts with: {text[:40]!r}"

        # Must declare FOOT unit with 304.8 mm conversion
        assert "FOOT" in text or "'FOOT'" in text, "FOOT unit not declared in STEP"
        # Conversion-based unit should relate to 304.8 (MILLI metre)
        conv_match = re.search(r"LENGTH_MEASURE_WITH_UNIT\s*\(\s*([0-9.]+)\s*,", text)
        assert conv_match, "No LENGTH_MEASURE_WITH_UNIT found"
        conv_val = float(conv_match.group(1))
        assert abs(conv_val - 304.8) < 0.01, f"Expected 304.8 mm/ft conversion, got {conv_val}"

        # Parse all CARTESIAN_POINT tuples and check coordinate extents
        pts = re.findall(
            r"CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*([-0-9.E+]+)\s*,\s*([-0-9.E+]+)\s*,\s*([-0-9.E+]+)\s*\)",
            text,
        )
        assert len(pts) > 0, "No CARTESIAN_POINT tuples found"
        xs = [float(x) for x, _, _ in pts]
        ys = [float(y) for _, y, _ in pts]
        zs = [float(z) for _, _, z in pts]
        max_x = max(xs)
        min_x = min(xs)
        max_z = max(zs)
        min_z = min(zs)
        print(f"X range: [{min_x}, {max_x}], Y range: [{min(ys)}, {max(ys)}], Z range: [{min_z}, {max_z}]")
        # Expected: platform drawn -0.125 to 5.125 ft in X, +/- ~1.625 ft in Z
        assert 4.9 <= max_x <= 5.4, f"Max X expected ~5.0 ft, got {max_x} (feet). mm bug would give ~0.016, mm-literal would give ~1524."
        assert -0.3 <= min_x <= 0.0, f"Min X expected ~-0.125 ft, got {min_x}"
        assert 1.4 <= max_z <= 1.8, f"Max Z expected ~1.625 ft, got {max_z}"
        assert -1.8 <= min_z <= -1.4, f"Min Z expected ~-1.625 ft, got {min_z}"

    def test_06_cleanup(self, api):
        pid = TestStepExportUnitsDeterministic.plan_id
        r = api.delete(f"{API}/plan/{pid}")
        assert r.status_code == 200


# ---------- Real multi-part plan sanity check ----------
class TestRealPlanExportUnits:
    def test_my_ramp_export_feet_scale(self, api):
        r = api.get(f"{API}/plans")
        assert r.status_code == 200
        plans = r.json()
        my_ramps = [p for p in plans if p.get("name") == "My Ramp"]
        if not my_ramps:
            pytest.skip("No plan named 'My Ramp' present")
        # pick largest pieces array
        plan = max(my_ramps, key=lambda p: len(p.get("pieces") or []))
        if not plan.get("pieces"):
            pytest.skip("'My Ramp' has no pieces")
        pid = plan["id"]
        print(f"Testing 'My Ramp' plan {pid} with {len(plan['pieces'])} pieces")

        r = api.post(f"{API}/plan/{pid}/export", json={"filename": "my_ramp_unit_check"})
        assert r.status_code == 200
        job_id = r.json()["job_id"]
        _poll_until_done(api, job_id, timeout_s=180)

        # Stream download line by line to keep memory low
        r = api.get(f"{API}/export/{job_id}/download", stream=True, timeout=120)
        assert r.status_code == 200
        found_foot = False
        found_conv = False
        max_abs = 0.0
        sample_coords = []
        point_re = re.compile(
            r"CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*([-0-9.E+]+)\s*,\s*([-0-9.E+]+)\s*,\s*([-0-9.E+]+)\s*\)"
        )
        conv_re = re.compile(r"LENGTH_MEASURE_WITH_UNIT\s*\(\s*([0-9.]+)\s*,")

        buffer = ""
        for chunk in r.iter_content(chunk_size=65536, decode_unicode=False):
            if not chunk:
                continue
            buffer += chunk.decode("latin-1", errors="replace")
            # keep buffer bounded; process complete entries ending with ')'
            if "FOOT" in buffer:
                found_foot = True
            for m in conv_re.finditer(buffer):
                if abs(float(m.group(1)) - 304.8) < 0.01:
                    found_conv = True
            for m in point_re.finditer(buffer):
                x, y, z = float(m.group(1)), float(m.group(2)), float(m.group(3))
                for v in (x, y, z):
                    if abs(v) > max_abs:
                        max_abs = abs(v)
                if len(sample_coords) < 5:
                    sample_coords.append((x, y, z))
            # trim buffer to last 4KB to avoid double-matching but keep tails
            if len(buffer) > 200000:
                buffer = buffer[-4096:]

        print(f"max_abs_coord={max_abs}, foot={found_foot}, conv304.8={found_conv}, sample={sample_coords[:3]}")
        assert found_foot, "STEP did not declare FOOT unit"
        assert found_conv, "STEP did not have 304.8 conversion factor"
        # Plausible feet magnitudes: single/double digits to low hundreds (a long ramp assembly)
        assert 1.0 <= max_abs <= 500.0, (
            f"Coordinate magnitude {max_abs} not in plausible feet range. "
            "mm bug would give ~0.0x; mm-as-feet-literal would give thousands."
        )
