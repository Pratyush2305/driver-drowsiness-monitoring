# System Architecture & Technical Design

## 1. High-Level Architecture

Driver Drowsiness Monitor is a camera-only pipeline that converts each video frame into 468 facial landmarks, reduces them to three geometric indicators, and decides on an alert level using personal thresholds learned at the start of the session. The detection core is plain Python and NumPy. Only the landmark provider depends on a neural network.

```
┌────────────────────────────────────────────────────────────────────────┐
│                           Detection Core                               │
│                                                                        │
│  Frame (BGR image)                                                     │
│     │                                                                  │
│     ▼                                                                  │
│  Preprocessing  (downscale to frame_width, CLAHE on luminance)         │
│     │                                                                  │
│     ▼                                                                  │
│  Landmark Provider                                                     │
│    ├── MediaPipeProvider (legacy FaceMesh or Tasks FaceLandmarker)     │
│    └── SyntheticProvider (landmarks from chosen EAR / MAR / d_head)    │
│     │   (468, 3) normalised landmarks, or None if no face              │
│     ▼                                                                  │
│  Geometry         EAR_left, EAR_right, EAR (bilateral), MAR, d_head    │
│     │                                                                  │
│     ├──► Calibrator (first 5 s): EAR_th = 0.80 mu_E, d_th = mu_D + 7.5 │
│     │                                                                  │
│     ▼                                                                  │
│  Raw flags: EAR < EAR_th | d_head > d_th | MAR > 0.65                  │
│     │                                                                  │
│     ▼                                                                  │
│  TemporalGate x3  (N-frame persistence + 1 s hysteresis)               │
│     │                                                                  │
│     ▼                                                                  │
│  Fatigue score S = 2*eye + 2*head + 1*yawn  ──►  NORMAL/WARNING/CRITICAL│
│     │                                                                  │
│     ▼                                                                  │
│  AlertEngine (state transitions only)                                  │
│     ├── audio callback on escalation                                   │
│     └── AlertEvent ──► SessionLogger (events.csv, session_logs.csv)    │
└─────────┬──────────────────────────────────────────────────────────────┘
          │  FrameResult / events / timeline
          ▼
┌────────────────────────────────────────────────────────────────────────┐
│                       FastAPI Service & Web UI                         │
│                                                                        │
│  FastAPI (server.py / backend/api/app.py)                              │
│    ├── Bounded in-memory session registry (oldest evicted)             │
│    ├── POST /frame, WS /stream, /events, /timeline, /insights, ...     │
│    └── Static serving of the built UI (dist/)                          │
│                                                                        │
│  React 18 SPA (src/)                                                   │
│    ├── Webcam capture ──► JPEG frames ──► /frame  (live mode)          │
│    ├── Replay of a simulated or imported session (no camera)           │
│    ├── Canvas monitor (landmarks overlay) and 4 signal charts          │
│    └── Indicators / Events / Insights panels, beep on escalation       │
└────────────────────────────────────────────────────────────────────────┘

CLI (cli.py): run (OpenCV window), video, simulate, report, profiles, serve
```

The same `DrowsinessPipeline` object serves the web API, the OpenCV window, video analysis and simulation. There is one implementation of the detection logic and four ways to feed it.

---

## 2. Core Subsystems

### 2.1 Preprocessing (`backend/core/vision/preprocessing.py`)
Frames wider than `frame_width` (640 px) are downscaled. When `preprocessing.clahe` is on, the frame is converted to YCrCb, CLAHE (clip limit 2.0, 8x8 tiles) is applied to the Y channel only, and the frame is converted back. Equalising luminance alone improves local contrast in dim cabins without shifting colour. The `low-light` profile raises the clip limit to 4.0 and lowers FaceMesh confidence thresholds.

### 2.2 Landmark Providers (`backend/core/vision/providers.py`)
A provider maps an image to a `(468, 3)` array of normalised coordinates, or `None` when no face is found.

- **MediaPipeProvider** chooses its API at start-up. If `mediapipe.solutions.face_mesh` exists (releases before 0.10.22), it uses that. Otherwise it needs `FACE_LANDMARKER_MODEL` to point at a `face_landmarker.task` file and uses the Tasks `FaceLandmarker` in VIDEO mode. If neither works it raises `ProviderUnavailable`, which the API turns into a `503` with instructions.
- **SyntheticProvider** builds the 14 landmarks the system actually reads at positions that give chosen EAR, MAR and d_head values, plus a deterministic scatter for the rest of the mesh. It drives the simulator and the tests, so the detector is verified against known ground truth rather than against a camera.

`landmarks.py` converts normalised coordinates to pixels (Eq. 12, applied to the full frame because FaceMesh already reports frame-relative coordinates).

### 2.3 Geometric Features (`backend/core/features/geometry.py`)
Pure functions over pixel landmarks.

| Feature | Definition | Notes |
|---|---|---|
| EAR (Eq. 14) | `(‖p2−p6‖ + ‖p3−p5‖) / (2‖p1−p4‖)` | Scale-invariant. Returns 0 for a degenerate eye width instead of dividing by zero. |
| Bilateral EAR (Eq. 15) | mean of left and right EAR | Independent landmark errors partly cancel. |
| MAR (Eq. 17) | `‖p_u−p_l‖ / ‖p_L−p_R‖` | Lip midpoints 13 and 14, corners 78 and 308. |
| d_head (Eq. 19) | `y_nose − mean(y_eye_inner)` | Landmarks 1, 133, 362. Image y grows downward, so a larger value means a forward droop. Needs no camera model. |

Landmark indices live in `config/default-config.json`, not in code.

### 2.4 Adaptive Calibration (`backend/core/detection/calibration.py`)
For the first `duration_s` (5 s) of frames with a detected face, EAR and d_head are collected. Then:

```
EAR_th = mean(E) * 0.80
d_th   = mean(D) + 7.5 px
```

Design decisions:
- **Trimmed mean.** The lowest 10% of EAR samples are dropped, so a blink inside the window does not lower the baseline. `trim_fraction: 0` reproduces the paper's plain mean.
- **Minimum sample count.** If fewer than `min_samples` face frames were seen (for example, the driver looked away), the window restarts instead of locking in a bad baseline.
- **No scoring while calibrating.** The driver is not compared against fallback thresholds during the window. Fixed fallbacks (EAR 0.22, droop 70 px) are only reported until calibration completes.
- Gates are reset when calibration finishes, so nothing from the learning window leaks into detection.

### 2.5 Temporal Gating (`backend/core/detection/gating.py`)
`TemporalGate` turns a noisy per-frame boolean into a stable flag. A flag becomes active after its condition has held for `N` consecutive frames (eye 15, head 10, yawn 20 at 30 fps). Once active it stays on for at least `hold_s` seconds (hysteresis).

The paper's frame counts only mean 500 ms at 30 fps. A browser stream often runs at 15 to 18 fps, which would double the latency. The gate therefore converts `N` into a duration, `(N − 1) / nominal_fps`, and measures it on frame timestamps. At 30 fps it is exactly the paper's behaviour, and at lower frame rates the alert latency stays the same. A gate also requires at least two consecutive frames when `N > 1`, so a single noisy sample can never trigger it.

### 2.6 Scoring & Alert Engine (`scoring.py`, `alerts.py`)
`S = 2*eye + 2*head + 1*yawn`, with WARNING at S >= 2 and CRITICAL at S >= 4. Eye and head carry equal weight because eyelid fatigue precedes postural failure, and head droop is a strong late confirmation. Yawning is a weaker, intermittent signal and carries weight 1.

`AlertEngine` compares the new level with the previous one:

| Transition | Event kind | Audio |
|---|---|---|
| level goes up | `WARNING` or `CRITICAL` | yes (once) |
| CRITICAL to WARNING | `DEESCALATED` | no |
| back to NORMAL | `RECOVERED` | no |

Emitting events only on transitions prevents alert saturation. The extra `DEESCALATED` and `RECOVERED` kinds mean that alert durations can be reconstructed from the log, which a log of escalations alone cannot do.

### 2.7 Audio (`backend/core/detection/audio.py`)
Beeps run on a background thread, so playback never blocks frame processing. In the browser, `src/lib/beep.js` plays the equivalent tone through the Web Audio API on escalation.

### 2.8 Pipeline (`backend/core/pipeline.py`)
`DrowsinessPipeline` ties the stages together.
- `process_frame` is for images: preprocess, provider, then `process_landmarks`.
- `process_landmarks` is for everything after the provider, which is how the simulator and the tests drive it.
- Each frame yields a `FrameResult` (features, thresholds, flags, score, level, overlay points, optional full mesh, latency, smoothed FPS) and optionally an alert event.
- A compact per-frame timeline (bounded by `timeline_max_frames`) and the event list are kept for charts, replay, insights and export.

### 2.9 Session Logging (`backend/core/storage/session_logger.py`)
Event-based logging as in the paper (Sec. 3.2.9). `events.csv` gets one row per state transition. `session_logs.csv` gets one summary row when the session ends. Writes are guarded by a lock, headers are written once, and `cli.py report` reads the result back.

### 2.10 Insights (`backend/core/analyzers/insights.py`)
Post-session analysis over events and timeline: alert episodes (first escalation to RECOVERED, with peak level, duration and indicators), time in alert, peak score, percent of time with each indicator active, time at each level, and trigger combinations such as `EAR` or `EAR+HEAD`.

### 2.11 Simulation (`backend/core/simulation.py`)
Scripted scenarios (`default`, `alert`) generate EAR, MAR and d_head curves with blinks, a yawn, gradual eye closure and head droop, plus noise. They go through `process_landmarks`, so the replay demo exercises the real calibration, gating, scoring and alert logic. The output is real pipeline output, not a canned animation.

---

## 3. Service Layer (`backend/api/app.py`, `server.py`)

| Concern | Approach |
|---|---|
| Sessions | `SessionRegistry` holds a bounded number of sessions (`session.max_sessions`) and evicts the oldest. |
| Live frames | `POST /api/sessions/{id}/frame` takes a base64 JPEG and an optional timestamp. `WS /stream` offers the same path over a socket. |
| Errors | Bad images give `400`. A missing MediaPipe setup gives `503` with a fix, never a `500`. Unknown sessions give `404`. Simulated sessions refuse frames. |
| Export / import | `/export` returns a self-contained JSON session. `/import` validates and re-opens it, so a recorded session can be replayed later without a camera. |
| Static UI | If `dist/` exists, `server.py` serves it, so one process gives API and UI. |

---

## 4. Frontend (`src/`)

- **`useLive`** captures the webcam with `getUserMedia`, draws frames to a 640x480 canvas, encodes JPEG, and posts them with a send interval that adapts to backend speed. It keeps a rolling window of rows for the charts.
- **`useReplay`** plays back a simulated or imported session with play/pause, speed (1x to 8x), and scrubbing. It feeds the same components as live mode, so both modes use identical rendering code.
- **`MonitorCanvas`** draws the face overlay (eye contours, mouth, nose) from the points returned by the backend. Overlay colour follows the alert level.
- **`SignalChart`** draws EAR, MAR, head droop and the score over time, with threshold lines and shaded WARNING/CRITICAL spans.
- **`MetricsPanel`, `EventsPanel`, `InsightsPanel`** show live values against thresholds, the event log, and the post-session breakdown.

The UI has no charting library. Charts are small canvas drawings, which keeps the production bundle to about 27 kB of application code plus React.

---

## 5. Testing Strategy

The detection core is tested against ground truth the tests construct themselves.

- **Geometry** is checked against hand-calculated landmark layouts, scale invariance, and degenerate inputs.
- **Calibration, gating and scoring** are tested in isolation: per-user thresholds, small-eye users getting a lower threshold than a fixed 0.25, blink rejection, frame-rate-independent latency, hysteresis, and escalation-only alerts.
- **Pipeline** scenarios push synthetic landmarks through the full chain and assert the resulting events.
- **API** tests use FastAPI's `TestClient` for route contracts, the JPEG path, WebSocket streaming, registry bounds, and the `503` error path.
- **CLI** tests run the commands and check their output files.

What the suite cannot cover is real FaceMesh accuracy on real faces. That depends on the MediaPipe model and the camera, and has to be validated on a real machine (see README, Known Limitations).

---

## 6. Design Decisions Summary

| Decision | Alternative | Why this one |
|---|---|---|
| 2D droop `d_head` | `solvePnP` 3D pose | Stable under roll and yaw, needs no camera calibration or 3D face model. |
| Per-session calibration | Fixed EAR threshold | A fixed 0.25 false-alarms for small eyes or distant cameras. |
| Time-based gates | Raw frame counts | Same latency at 15 and 30 fps. |
| Transition-only logging | Per-frame logging | About 108,000 rows/hour avoided, and the log reads like an incident list. |
| Provider abstraction | MediaPipe calls inline | Tests and the demo run without a camera, and both MediaPipe APIs are supported. |
| Server-side detection | Run everything in the browser | One implementation shared by web, desktop and CLI. |
