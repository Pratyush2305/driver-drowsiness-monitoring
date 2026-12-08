"""FastAPI application: live frame analysis, simulation, session logs and insights."""
from dataclasses import dataclass, field
from typing import Any, Optional
import base64
import os
import threading
import time
import uuid

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ..core.analyzers.insights import analyze
from ..core.config import list_profiles, load_config
from ..core.pipeline import TIMELINE_COLUMNS, DrowsinessPipeline
from ..core.session_io import EXPORT_FORMAT, build_export
from ..core.simulation import SCENARIOS, run_simulation
from ..core.vision.providers import ProviderUnavailable, get_provider, mediapipe_status

VERSION = "1.0.0"

app = FastAPI(
    title="Driver Drowsiness Monitor",
    version=VERSION,
    description="Real-time driver fatigue detection from facial landmarks (EAR, MAR, head droop).",
)

allowed_origins_env = os.getenv("CORS_ORIGINS", "")
cors_origins = [o.strip() for o in allowed_origins_env.split(",") if o.strip()] or [
    "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000",
]
app.add_middleware(
    CORSMiddleware, allow_origins=cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"]
)


# ---- Session registry ---------------------------------------------------------

@dataclass
class Session:
    """A live, simulated or imported monitoring session."""
    id: str
    source: str                                   # camera | simulated | imported
    cfg: dict[str, Any]
    pipeline: Optional[DrowsinessPipeline] = None
    snapshot: Optional[dict[str, Any]] = None     # read-only data for imported sessions
    ended: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)

    def summary(self) -> dict[str, Any]:
        return self.snapshot["summary"] if self.snapshot else self.pipeline.summary()

    def events(self) -> list[dict[str, Any]]:
        return self.snapshot["events"] if self.snapshot else list(self.pipeline.events)

    def timeline(self) -> list[list[Any]]:
        return self.snapshot["timeline"]["rows"] if self.snapshot else list(self.pipeline.timeline)

    def thresholds(self) -> dict[str, Any]:
        return self.snapshot["thresholds"] if self.snapshot else self.pipeline.thresholds()


class SessionRegistry:
    """Bounded in-memory store; evicts the oldest session when full."""

    def __init__(self, max_sessions: int = 25):
        self._sessions: dict[str, Session] = {}
        self._max = max_sessions
        self._lock = threading.Lock()

    def register(self, source: str, cfg: dict[str, Any], pipeline=None, snapshot=None) -> Session:
        with self._lock:
            if len(self._sessions) >= self._max:
                oldest_id = next(iter(self._sessions))
                old = self._sessions.pop(oldest_id)
                if old.pipeline and not old.ended:
                    old.pipeline.close()
            sid = uuid.uuid4().hex[:8]
            session = Session(id=sid, source=source, cfg=cfg, pipeline=pipeline, snapshot=snapshot)
            if pipeline is not None:
                pipeline.session_id = sid
            self._sessions[sid] = session
            return session

    def get(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            raise HTTPException(404, f"Session '{session_id}' not found. Start a session first.")
        return self._sessions[session_id]

    def clear(self) -> None:
        for s in self._sessions.values():
            if s.pipeline and not s.ended:
                s.pipeline.close()
        self._sessions.clear()


registry = SessionRegistry()


# ---- Request models -----------------------------------------------------------

class SessionRequest(BaseModel):
    profile: str = Field(default="", description="Preset profile name (see /api/profiles).")
    provider: str = Field(default="", description="'auto', 'mediapipe' or 'synthetic'.")
    log: bool = Field(default=False, description="Write events/summary CSV rows to the log directory.")


class FrameRequest(BaseModel):
    image: str = Field(..., description="Base64 JPEG/PNG (a data: URL prefix is accepted).")
    t: Optional[float] = Field(default=None, description="Capture time in seconds (client clock).")
    mesh: bool = Field(default=False, description="Also return all 468 normalised landmarks.")


class SimulateRequest(BaseModel):
    profile: str = ""
    duration_s: float = Field(default=60.0, ge=10, le=900)
    fps: float = Field(default=30.0, ge=5, le=60)
    seed: int = 7
    scenario: str = "default"


# ---- Helpers ------------------------------------------------------------------

def _config_for(profile: str, log: bool = False) -> dict[str, Any]:
    try:
        overrides = {"logging": {"enabled": True, "dir": os.getenv("LOG_DIR", "logs")}} if log else None
        return load_config(profile, overrides)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _format_session(s: Session) -> dict[str, Any]:
    return {
        "id": s.id, "source": s.source, "profile": s.cfg.get("profile", "default"), "ended": s.ended,
        "summary": s.summary(), "thresholds": s.thresholds(),
        "config": {k: s.cfg[k] for k in ("gating", "scoring", "calibration", "thresholds", "preprocessing")},
    }


def _decode_image(data: str | bytes) -> np.ndarray:
    if isinstance(data, str):
        if "," in data[:64]:
            data = data.split(",", 1)[1]
        try:
            data = base64.b64decode(data, validate=False)
        except Exception as exc:
            raise HTTPException(400, "image is not valid base64") from exc
    frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "image could not be decoded")
    return frame


def _analyze_frame(session: Session, data: str | bytes, t: Optional[float], mesh: bool) -> dict[str, Any]:
    if session.pipeline is None or session.source != "camera":
        raise HTTPException(409, "This session does not accept camera frames.")
    if session.ended:
        raise HTTPException(409, "Session has ended.")
    frame = _decode_image(data)
    with session.lock:
        result = session.pipeline.process_frame(frame, t=t if t is not None else time.perf_counter(), with_mesh=mesh)
    return result.to_dict()


# ---- Routes -------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok", "version": VERSION, "face_provider": mediapipe_status(),
        "profiles": ["default"] + list_profiles(), "scenarios": list(SCENARIOS),
    }


@app.get("/api/profiles")
def profiles() -> dict[str, Any]:
    return {"profiles": ["default"] + list_profiles(), "default": load_config()}


@app.post("/api/sessions")
def create_session(req: SessionRequest) -> dict[str, Any]:
    cfg = _config_for(req.profile, req.log)
    try:
        provider = get_provider(req.provider, cfg)
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    pipeline = DrowsinessPipeline(cfg, provider=provider)
    session = registry.register("camera", cfg, pipeline=pipeline)
    return _format_session(session)


@app.post("/api/simulate")
def simulate(req: SimulateRequest) -> dict[str, Any]:
    cfg = _config_for(req.profile)
    try:
        pipeline = run_simulation(cfg, req.duration_s, req.fps, req.seed, req.scenario)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    session = registry.register("simulated", cfg, pipeline=pipeline)
    session.ended = True
    pipeline.close()
    return _format_session(session)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> dict[str, Any]:
    return _format_session(registry.get(session_id))


@app.post("/api/sessions/{session_id}/frame")
def post_frame(session_id: str, req: FrameRequest) -> dict[str, Any]:
    return _analyze_frame(registry.get(session_id), req.image, req.t, req.mesh)


@app.websocket("/api/sessions/{session_id}/stream")
async def stream(ws: WebSocket, session_id: str) -> None:
    """Low-overhead alternative to POST /frame: send JPEG bytes, receive result JSON."""
    try:
        session = registry.get(session_id)
    except HTTPException:
        await ws.close(code=4404)
        return
    await ws.accept()
    try:
        while True:
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            try:
                if message.get("bytes") is not None:
                    payload = _analyze_frame(session, message["bytes"], None, False)
                else:
                    import json
                    body = json.loads(message.get("text") or "{}")
                    payload = _analyze_frame(session, body["image"], body.get("t"), bool(body.get("mesh")))
                await ws.send_json(payload)
            except HTTPException as exc:
                await ws.send_json({"error": exc.detail, "status": exc.status_code})
    except WebSocketDisconnect:
        pass


@app.post("/api/sessions/{session_id}/recalibrate")
def recalibrate(session_id: str) -> dict[str, Any]:
    session = registry.get(session_id)
    if session.pipeline is None or session.ended:
        raise HTTPException(409, "Only active sessions can be recalibrated.")
    with session.lock:
        session.pipeline.recalibrate()
    return _format_session(session)


@app.post("/api/sessions/{session_id}/end")
def end_session(session_id: str) -> dict[str, Any]:
    session = registry.get(session_id)
    if session.pipeline is not None and not session.ended:
        with session.lock:
            session.pipeline.close()
    session.ended = True
    return _format_session(session)


@app.get("/api/sessions/{session_id}/events")
def events(session_id: str) -> dict[str, Any]:
    return {"events": registry.get(session_id).events()}


@app.get("/api/sessions/{session_id}/timeline")
def timeline(session_id: str, stride: int = 1) -> dict[str, Any]:
    rows = registry.get(session_id).timeline()
    return {"columns": TIMELINE_COLUMNS, "rows": rows[:: max(1, stride)]}


@app.get("/api/sessions/{session_id}/insights")
def insights(session_id: str) -> dict[str, Any]:
    s = registry.get(session_id)
    return analyze(s.summary(), s.events(), s.timeline())


@app.get("/api/sessions/{session_id}/export")
def export(session_id: str) -> dict[str, Any]:
    s = registry.get(session_id)
    return build_export(s.id, s.source, s.cfg, s.summary(), s.thresholds(), s.events(), s.timeline())


@app.post("/api/import")
def import_session(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("format") != EXPORT_FORMAT:
        raise HTTPException(400, f"Not a '{EXPORT_FORMAT}' file.")
    try:
        snapshot = {k: payload[k] for k in ("summary", "thresholds", "events", "timeline")}
        cfg = payload.get("config") or load_config()
        if snapshot["timeline"]["columns"] != TIMELINE_COLUMNS:
            raise ValueError("timeline columns do not match this version")
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(400, f"Malformed session file: {exc}") from exc
    session = registry.register("imported", cfg, snapshot=snapshot)
    session.ended = True
    return _format_session(session)
