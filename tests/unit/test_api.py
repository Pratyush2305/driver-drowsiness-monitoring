"""Integration tests for FastAPI endpoints using the standard TestClient."""
import base64

import cv2
import numpy as np

from backend.api.app import registry


def _jpeg_b64():
    ok, buf = cv2.imencode(".jpg", np.full((480, 640, 3), 90, dtype=np.uint8))
    return base64.b64encode(buf.tobytes()).decode()


def test_health_and_profiles(client):
    data = client.get("/api/health").json()
    assert data["status"] == "ok" and "sensitive" in data["profiles"]
    assert "gating" in client.get("/api/profiles").json()["default"]


def test_simulate_insights_export_import_flow(client):
    res = client.post("/api/simulate", json={"duration_s": 60})
    assert res.status_code == 200
    data = res.json()
    sid = data["id"]
    assert data["source"] == "simulated" and data["summary"]["criticals"] == 1

    events = client.get(f"/api/sessions/{sid}/events").json()["events"]
    assert events[0]["kind"] == "WARNING"

    tl = client.get(f"/api/sessions/{sid}/timeline", params={"stride": 10}).json()
    assert tl["columns"][:4] == ["t", "ear", "mar", "d_head"] and len(tl["rows"]) == 180

    ins = client.get(f"/api/sessions/{sid}/insights").json()
    assert ins["stats"]["episodes"] == 1

    exported = client.get(f"/api/sessions/{sid}/export").json()
    imported = client.post("/api/import", json=exported)
    assert imported.status_code == 200 and imported.json()["source"] == "imported"
    assert client.get(f"/api/sessions/{imported.json()['id']}/insights").json()["stats"]["peak_score"] == 4


def test_simulate_validation(client):
    assert client.post("/api/simulate", json={"scenario": "nope"}).status_code == 400
    assert client.post("/api/simulate", json={"profile": "nope"}).status_code == 400
    assert client.post("/api/simulate", json={"duration_s": 1}).status_code == 422


def test_import_rejects_garbage(client):
    assert client.post("/api/import", json={"hello": 1}).status_code == 400
    assert client.post("/api/import", json={"format": "ddm-session"}).status_code == 400


def test_unknown_session_is_404(client):
    assert client.get("/api/sessions/deadbeef").status_code == 404


def test_frame_endpoint_with_synthetic_provider(client):
    sid = client.post("/api/sessions", json={"provider": "synthetic"}).json()["id"]
    res = client.post(f"/api/sessions/{sid}/frame", json={"image": _jpeg_b64(), "t": 0.0, "mesh": True})
    assert res.status_code == 200
    r = res.json()
    assert r["face_detected"] and abs(r["ear"] - 0.31) < 0.01 and r["calibrating"]
    assert len(r["mesh"]) == 468 and "left_eye" in r["points"]

    # Drive past the 5 s calibration window with explicit client timestamps.
    for i in range(1, 170):
        r = client.post(f"/api/sessions/{sid}/frame", json={"image": _jpeg_b64(), "t": i / 30}).json()
    assert not r["calibrating"] and r["level"] == "NORMAL"
    assert client.get(f"/api/sessions/{sid}").json()["thresholds"]["calibrated"]

    # Recalibrate then end; ended sessions refuse frames.
    assert client.post(f"/api/sessions/{sid}/recalibrate").status_code == 200
    assert client.post(f"/api/sessions/{sid}/end").json()["ended"] is True
    assert client.post(f"/api/sessions/{sid}/frame", json={"image": _jpeg_b64()}).status_code == 409


def test_frame_endpoint_rejects_bad_images(client):
    sid = client.post("/api/sessions", json={"provider": "synthetic"}).json()["id"]
    bad = base64.b64encode(b"not an image").decode()
    assert client.post(f"/api/sessions/{sid}/frame", json={"image": bad}).status_code == 400


def test_simulated_sessions_do_not_accept_frames(client):
    sid = client.post("/api/simulate", json={}).json()["id"]
    assert client.post(f"/api/sessions/{sid}/frame", json={"image": _jpeg_b64()}).status_code == 409


def test_websocket_stream(client):
    sid = client.post("/api/sessions", json={"provider": "synthetic"}).json()["id"]
    ok, buf = cv2.imencode(".jpg", np.full((480, 640, 3), 90, dtype=np.uint8))
    with client.websocket_connect(f"/api/sessions/{sid}/stream") as ws:
        ws.send_bytes(buf.tobytes())
        assert ws.receive_json()["face_detected"] is True
        ws.send_text("{\"image\": \"%s\", \"t\": 0.5}" % _jpeg_b64())
        assert "ear" in ws.receive_json()


def test_registry_is_bounded(client):
    for _ in range(registry._max + 3):
        client.post("/api/simulate", json={"duration_s": 10})
    assert len(registry._sessions) == registry._max


def test_camera_session_without_mediapipe_gives_503_not_500(client):
    res = client.post("/api/sessions", json={"provider": "mediapipe"})
    assert res.status_code in (200, 503)
    if res.status_code == 503:
        assert "FACE_LANDMARKER_MODEL" in res.json()["detail"] or "mediapipe" in res.json()["detail"].lower()
