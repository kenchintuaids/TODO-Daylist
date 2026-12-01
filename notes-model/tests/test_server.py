import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
TMP = tempfile.mkdtemp()
os.environ["NOTES_PAIRS_FILE"] = str(Path(TMP) / "data" / "pairs.jsonl")
os.environ["NOTES_BASE_MODEL"] = "/nonexistent/model"      # force the no-model mode: this test needs no downloads
os.environ["NOTES_MODEL_DIR"] = str(Path(TMP) / "no-model")
os.environ["NOTES_ALLOWED_ORIGINS"] = "http://localhost:5173,https://mysite.vercel.app"

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402

client = TestClient(server.app, base_url="http://127.0.0.1:8765")
GOOD = {"Origin": "https://mysite.vercel.app"}
NOTES = "Weekly sync. We decided to cache the daily aggregates. Rahul will write the caching job by Friday."


def test_health_reports_mode_and_counts():
    r = client.get("/health", headers=GOOD)
    j = r.json()
    assert r.status_code == 200 and j["ok"] and j["mode"] == "extractive" and j["pairs"] == 0 and j["train_at"] == 30
    assert r.headers["access-control-allow-origin"] == "https://mysite.vercel.app"


def test_pointers():
    r = client.post("/pointers", json={"notes": NOTES}, headers=GOOD)
    j = r.json()
    assert r.status_code == 200 and j["mode"] == "extractive" and len(j["pointers"]) >= 2
    assert client.post("/pointers", json={"notes": ""}, headers=GOOD).status_code == 422


def test_pairs_are_saved_deduplicated_and_validated():
    p = {"notes": NOTES, "pointers": ["Cache daily aggregates", "Rahul builds caching job by Friday"]}
    assert client.post("/pairs", json=p, headers=GOOD).json()["pairs"] == 1
    p["pointers"] = ["Cache daily aggregates (final wording)"]
    assert client.post("/pairs", json={**p, "notes": NOTES.upper()}, headers=GOOD).json()["pairs"] == 1   # same minutes again replaces
    rows = [json.loads(x) for x in Path(os.environ["NOTES_PAIRS_FILE"]).read_text().splitlines()]
    assert len(rows) == 1 and rows[0]["pointers"] == ["Cache daily aggregates (final wording)"]
    assert client.post("/pairs", json={"notes": "too short", "pointers": ["x y"]}, headers=GOOD).status_code == 422
    assert client.post("/pairs", json={"notes": NOTES, "pointers": []}, headers=GOOD).status_code == 422
    other = {"notes": NOTES + " One more topic about onboarding.", "pointers": ["Onboarding topic"]}
    assert client.post("/pairs", json=other, headers=GOOD).json()["pairs"] == 2
    assert client.get("/health", headers=GOOD).json()["pairs"] == 2


def test_unknown_websites_are_refused():
    assert client.get("/health", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/pointers", json={"notes": NOTES}, headers={"Origin": "https://evil.example"}).status_code == 403
    pre = client.options("/pointers", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert pre.status_code == 403


def test_preflight_from_a_public_site_gets_the_private_network_header():
    pre = client.options("/pointers", headers={
        "Origin": "https://mysite.vercel.app", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type", "Access-Control-Request-Private-Network": "true"})
    assert pre.status_code == 200, pre.text
    assert pre.headers["access-control-allow-origin"] == "https://mysite.vercel.app"
    assert pre.headers["access-control-allow-private-network"] == "true"


def test_wrong_host_header_is_refused():
    bad = TestClient(server.app, base_url="http://evil.example:8765")
    assert bad.get("/health").status_code == 400


def test_no_docs_page_and_scripts_without_origin_still_work():
    assert client.get("/docs").status_code == 404
    assert client.get("/health").status_code == 200   # curl / python scripts send no Origin
