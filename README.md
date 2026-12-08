# Driver Drowsiness Monitor

A real-time, camera-only driver fatigue monitor. It reads facial landmarks from MediaPipe FaceMesh, turns them into three geometric fatigue indicators (eye closure, yawning, head droop), calibrates itself to each driver in the first five seconds, and raises graduated WARNING / CRITICAL alerts. Every alert is logged for post-trip review.

This repository is the working implementation of the paper *"Real-Time Driver Fatigue Monitoring System Using Adaptive Computer Vision Techniques"* (KIIT-DU). Equation numbers in the source comments (Eq. 14, Eq. 19, Eq. 23, ...) refer to that paper.

---

## Why This Project Was Built

Between 20% and 50% of road accidents involve drowsiness. Drivers are poor judges of their own impairment, and most existing detectors have a practical weakness:

1. **Wearable or invasive sensing**: EEG/ECG systems are accurate but nobody wears them to drive to work.
2. **Fixed thresholds**: A single EAR cut-off such as 0.25 false-alarms on drivers with smaller eyes or a camera further away.
3. **Unstable 3D head pose**: `solvePnP` pose estimation flips solutions beyond about 20° of rotation and produces spurious alerts.

This monitor needs only a webcam, learns each driver's normal eye and head position at start-up, and measures head droop with a 2D formula that stays stable under roll and yaw.

---

## Main Features

- **Three fatigue indicators** computed from FaceMesh landmarks:
  - **EAR**: Eye Aspect Ratio (Eq. 14), bilateral average of both eyes (Eq. 15).
  - **MAR**: Mouth Aspect Ratio (Eq. 17) for yawn detection.
  - **Head droop**: `d_head = y_nose - mean(y_eye_inner)` (Eq. 19), a 2D replacement for `solvePnP`.
- **Adaptive per-session calibration**: The first 5 s of face time set `EAR_th = 0.80 x mean(EAR)` and `d_th = mean(d_head) + 7.5 px`. No manual setup and no training dataset.
- **CLAHE preprocessing**: Contrast-limited histogram equalisation on the luminance channel keeps landmarks usable in low light.
- **Temporal gating with hysteresis**: A flag must hold for N consecutive frames (15 for eyes, 10 for head, 20 for yawns), which rejects blinks and speech. Once raised, it is held for 1 s so it does not flicker. Gate lengths are converted to time, so a 15 fps browser stream has the same latency as a 30 fps desktop camera.
- **Weighted fatigue score** `S = 2*[eye] + 2*[head] + 1*[yawn]`. S >= 2 is WARNING and S >= 4 is CRITICAL.
- **State-transition alerts**: A beep fires only when the level goes up, so a sustained condition beeps once instead of saturating the driver.
- **Event-based logging**: Only state transitions are written to `events.csv`, and a summary row per session goes to `session_logs.csv`, instead of about 108,000 rows per hour.
- **Three ways to run it**: a React web app (live camera or replayed session), an OpenCV desktop window, or a headless CLI for video files and simulations.
- **Session insights**: alert episodes, time in alert, which indicators triggered, peak score, and time spent at each level.
- **Four tuning profiles**: `default`, `sensitive`, `conservative`, and `low-light`.
- **No-camera demo**: A scripted scenario runs through the real pipeline, so the whole system can be shown and tested without a camera or a face.

---

## Architecture & Technology Stack

```
Camera frame (browser JPEG or OpenCV)
        │
        ▼
CLAHE preprocessing (luminance channel only)
        │
        ▼
Landmark provider (MediaPipe FaceMesh | Synthetic for tests/demo)
        │  468 (x, y, z) landmarks
        ▼
Geometry: EAR, MAR, d_head
        │
        ▼
Adaptive calibrator (first 5 s) ──► personal thresholds
        │
        ▼
Temporal gates + hysteresis ──► eye / head / yawn flags
        │
        ▼
Fatigue score S ──► NORMAL | WARNING | CRITICAL
        │
   ┌────┴───────────────────────┐
   ▼                            ▼
Alert engine (on escalation)   Session logger (CSV, transitions only)
   │
   ▼
FastAPI REST + WebSocket API ──► React 18 SPA (live charts, replay, insights)
```

### Technology Breakdown

| Subsystem | Technologies Used | Rationale |
|---|---|---|
| **Face landmarks** | MediaPipe FaceMesh (legacy `solutions` API or Tasks `FaceLandmarker`) | 468 landmarks on a CPU at 25-30 fps. Both MediaPipe APIs are supported because newer releases dropped the legacy one. |
| **Image processing** | OpenCV, NumPy | CLAHE, JPEG decoding, desktop preview window. |
| **Detection core** | Pure Python + NumPy | Geometry, calibration, gating and scoring have no ML dependency, so they are unit-testable with synthetic landmarks. |
| **Backend API** | FastAPI, uvicorn, pydantic | REST endpoints, a WebSocket stream, and static serving of the built UI. |
| **Frontend UI** | React 18, Vite, Canvas 2D | Live monitor, signal charts with threshold lines, session replay, and insights. |
| **Storage** | CSV (`events.csv`, `session_logs.csv`) | Human-readable and easy to open in a spreadsheet. |

See [ARCHITECTURE.md](ARCHITECTURE.md) for the detailed pipeline and the design decisions.

---

## Installation & Setup

### Prerequisites
- **Python 3.10+**
- **Node.js 18+** & **npm** (only needed to develop or rebuild the React frontend; the pre-built UI is in `dist/`)
- A webcam for live monitoring. Without one, use the replay demo, `simulate`, or `video`.

### 1. Clone the Repository
```bash
git clone https://github.com/your-username/driver-drowsiness-monitor.git
cd driver-drowsiness-monitor
```

### 2. Configure Python Environment & Dependencies
```bash
python -m venv .venv

# Linux / macOS
source .venv/bin/activate
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 3. Choose a MediaPipe setup
MediaPipe changed its API, so there are two supported setups:

**Option A (simplest): a release that still has the legacy FaceMesh API**
```bash
pip install "mediapipe<0.10.22"
```

**Option B: a current MediaPipe release plus the model file**
1. Download `face_landmarker.task` from the [MediaPipe Face Landmarker page](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker).
2. Point to it in `.env`:
   ```ini
   FACE_LANDMARKER_MODEL=/path/to/face_landmarker.task
   ```

If neither is set up, the API returns a clear `503` explaining what is missing. The replay demo, `simulate` and the test suite never need MediaPipe.

### 4. (Optional) Configure Environment Variables
```bash
cp .env.example .env
```
See `.env.example` for `HOST`, `PORT`, `CORS_ORIGINS`, `FACE_PROVIDER`, `FACE_LANDMARKER_MODEL`, `LOG_DIR` and `CAMERA_INDEX`.

### 5. (Optional) Install Frontend Dependencies
```bash
npm install
```

---

## Running the Application

### Option A: Development Mode (Interactive UI + API)
**Terminal 1 (Backend API):**
```bash
python server.py
# API on http://localhost:8000, OpenAPI docs at http://localhost:8000/docs
```
**Terminal 2 (Vite dev server):**
```bash
npm run dev
# UI on http://localhost:5173 (proxies /api to :8000)
```

### Option B: Production Mode (Single Server)
```bash
npm run build      # only needed after editing src/ (dist/ is committed)
python server.py   # serves API and UI on http://localhost:8000
```

### Using the web app
1. **Start camera**: Allow camera access. The first 5 s calibrate to you, so look at the road with eyes open and a neutral face.
2. **Replay demo**: Plays a 60 s simulated drive (blinks, a yawn, then eye closure and head droop) through the real pipeline. It needs no camera and is the quickest way to see all three alert levels.
3. Watch the **Indicators**, **Events**, and **Insights** tabs. **Export** saves the session as JSON and **New session** returns to the start screen.

### Option C: Command-Line Interface
```bash
python cli.py profiles                        # list tuning profiles
python cli.py simulate --scenario default     # scripted drive, no camera
python cli.py simulate -o session.json        # also save the session export
python cli.py video drive.mp4 --annotated out.mp4 -o session.json
python cli.py run --audio                     # live OpenCV window (q quit, r recalibrate)
python cli.py report logs                     # summarise events.csv from earlier runs
python cli.py serve --port 8000               # same as python server.py
```
Add `--profile low-light` (or `sensitive`, `conservative`) to any analysis command.

Example output of `python cli.py simulate`:
```
Duration     : 59.97 s  (1800 frames, 30.02 fps)
Baseline     : EAR 0.3097  d_head 62.01 px
Alerts       : 1 warning, 1 critical
Time in alert: 24.07 s (40.13%)
  t=  30.20s  WARNING     S=2  [EAR]
  t=  41.73s  CRITICAL    S=4  [EAR+HEAD]
  t=  54.23s  DEESCALATED S=2  [HEAD]
  t=  54.27s  RECOVERED   S=0  [-]
```

---

## Detection Method in Brief

| Indicator | Formula | Default trigger | Gate |
|---|---|---|---|
| Eye closure | `EAR = (‖p2−p6‖ + ‖p3−p5‖) / (2‖p1−p4‖)` | `EAR < 0.80 × baseline` | 15 frames (~0.5 s) |
| Yawn | `MAR = ‖p_upper−p_lower‖ / ‖p_left−p_right‖` | `MAR > 0.65` | 20 frames |
| Head droop | `d_head = y_nose − mean(y_eye_inner)` | `d_head > baseline + 7.5 px` | 10 frames (~0.33 s) |

Landmark indices (MediaPipe FaceMesh): left eye `33,159,158,133,153,145`, right eye `362,386,385,263,380,374`, mouth `13,14,78,308`, head `1,133,362`. They are configurable in `config/default-config.json`.

| Score | Level |
|---|---|
| S < 2 | NORMAL |
| 2 <= S < 4 | WARNING |
| S >= 4 | CRITICAL |

### Deliberate differences from the paper
- **Frame-rate independent gating.** The paper's gate lengths assume 30 fps. They are converted to durations, so a slower browser stream does not double the alert latency.
- **Trimmed calibration mean.** The lowest 10% of EAR samples are dropped before averaging so a blink during calibration cannot pull the baseline down. Set `calibration.trim_fraction` to `0` to reproduce Eq. 21 exactly.
- **De-escalation events.** Level drops are logged as `DEESCALATED` / `RECOVERED` so alert durations can be reconstructed. Only escalations beep.

---

## REST & WebSocket API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Status, version, and MediaPipe availability |
| GET | `/api/profiles` | Profiles and demo scenarios |
| POST | `/api/sessions` | Start a live session (optional `profile`) |
| POST | `/api/sessions/{id}/frame` | Submit one JPEG frame (base64) and get the frame result |
| WS | `/api/sessions/{id}/stream` | Streaming alternative to `/frame` |
| POST | `/api/sessions/{id}/recalibrate` | Restart the 5 s calibration |
| POST | `/api/sessions/{id}/end` | Finish the session and write the summary |
| GET | `/api/sessions/{id}`, `/events`, `/timeline`, `/insights`, `/export` | Read session state and results |
| POST | `/api/simulate` | Run a scripted scenario and return the full session |
| POST | `/api/import` | Re-open an exported session JSON |

---

## Logs

Logging is on for `python cli.py run` (disable with `--no-log`) and for API sessions created with `"log": true` (off by default for the web app):

- `logs/events.csv`: `wall_time, session_id, t, event_type, indicators, ear, mar, d_head, score`
- `logs/session_logs.csv`: one summary row per session (duration, FPS, warnings, criticals, alert seconds and percent, baselines)

Use `python cli.py report logs` to summarise them.

---

## Testing

```bash
python -m pytest -q      # 47 tests, about 5 s, no camera or MediaPipe needed
```

| File | Covers |
|---|---|
| `tests/unit/test_geometry.py` | EAR, MAR and head-droop formulas against hand-computed landmark layouts |
| `tests/unit/test_detection.py` | Calibration thresholds, blink rejection by the gate, hysteresis, scoring, escalation-only alerts |
| `tests/unit/test_pipeline.py` | End-to-end scenarios through the pipeline using the synthetic landmark provider |
| `tests/unit/test_preprocessing.py` | CLAHE contrast gain on dark frames, CLAHE off switch, frame downscaling, provider factory and MediaPipe status |
| `tests/unit/test_api.py` | Route contracts, JPEG frame path, error handling, import/export round trip |
| `tests/unit/test_cli.py` | CLI commands and output files |

---

## Known Limitations & Future Improvements

### Current Limitations
- **No labelled benchmark.** As in the paper, there is no precision / recall / F1 against a ground-truth dataset. The accuracy figures in the paper come from five subjects and self-reported sleepiness scores. This repository does not reproduce them.
- **Real FaceMesh on a camera is only exercised on your machine.** The test suite and the replay demo use synthetic landmarks. The MediaPipe provider is only covered by a status check and a 503 error-path test, so run `python cli.py run` once with your camera to confirm your MediaPipe setup.
- MAR yawn detection degrades beyond about 30° of face rotation.
- Thick-framed glasses and face masks reduce FaceMesh confidence.
- Microsleeps are not distinguished from prolonged voluntary blinks.
- Sessions are held in server memory (bounded, oldest evicted). Exported JSON can be re-imported at any time.
- This is a research prototype, **not a certified safety device**. Do not rely on it as the only safeguard when driving.

### Roadmap
- [ ] Quantitative benchmarking on a labelled drowsiness dataset.
- [ ] Occlusion and extreme-lighting evaluation.
- [ ] Gaze direction as a fourth fatigue channel.
- [ ] Embedded deployment (Jetson Nano, Raspberry Pi 5).
- [ ] Lightweight on-device classifier trained from session logs.

---

## Reference

Tripathy, Singh, Sinha, Nasim, Mishra and Roy, *Real-Time Driver Fatigue Monitoring System Using Adaptive Computer Vision Techniques*, KIIT-DU, Bhubaneswar.

## License

This project is licensed under the [MIT License](LICENSE).
