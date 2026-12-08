#!/usr/bin/env python3
"""Command-line interface for Driver Drowsiness Monitor."""
import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

from backend.core.analyzers.insights import alert_episodes, analyze
from backend.core.config import list_profiles, load_config
from backend.core.session_io import build_export
from backend.core.simulation import SCENARIOS, run_simulation
from backend.core.storage.session_logger import read_events

LEVEL_COLORS = {"NORMAL": (80, 200, 120), "WARNING": (40, 170, 255), "CRITICAL": (60, 60, 255)}


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ddm",
        description="Detect driver drowsiness from a camera using EAR, MAR and head-droop geometry.",
    )
    sub = parser.add_subparsers(dest="command", required=True, help="Subcommand to execute")

    def add_profile(p):
        p.add_argument("--profile", default="", choices=[""] + list_profiles(),
                       help="Preset configuration profile (e.g. low-light, sensitive)")

    p_run = sub.add_parser("run", help="Live webcam monitoring in an OpenCV window (q quit, r recalibrate)")
    add_profile(p_run)
    p_run.add_argument("--camera", type=int, default=int(os.getenv("CAMERA_INDEX", "0")), help="Camera index")
    p_run.add_argument("--audio", action="store_true", help="Play audio warnings on level escalation")
    p_run.add_argument("--no-log", action="store_true", help="Do not write CSV logs")
    p_run.add_argument("--log-dir", default=os.getenv("LOG_DIR", "logs"), help="Directory for CSV logs")

    p_video = sub.add_parser("video", help="Analyze a recorded video file")
    p_video.add_argument("path", help="Video file to analyze")
    add_profile(p_video)
    p_video.add_argument("-o", "--output", default=None, help="Write the session export as JSON")
    p_video.add_argument("--annotated", default=None, metavar="FILE", help="Write an annotated MP4")

    p_sim = sub.add_parser("simulate", help="Run a scripted scenario through the real pipeline (no camera)")
    add_profile(p_sim)
    p_sim.add_argument("--scenario", choices=SCENARIOS, default="default")
    p_sim.add_argument("--duration", type=float, default=60.0, help="Seconds of simulated driving")
    p_sim.add_argument("--fps", type=float, default=30.0)
    p_sim.add_argument("--seed", type=int, default=7)
    p_sim.add_argument("-o", "--output", default=None, help="Write the session export as JSON")

    p_report = sub.add_parser("report", help="Summarize CSV logs written by `run`")
    p_report.add_argument("log_dir", nargs="?", default=os.getenv("LOG_DIR", "logs"), help="Directory with events.csv")

    sub.add_parser("profiles", help="List available configuration profiles")

    p_serve = sub.add_parser("serve", help="Start the FastAPI backend server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true")
    return parser


# ---- helpers ------------------------------------------------------------------

def _print_summary(summary: dict, events: list[dict]) -> None:
    print(f"Duration     : {summary['duration_s']} s  ({summary['frames']} frames, {summary['mean_fps']} fps)")
    print(f"Baseline     : EAR {summary['baseline_ear']}  d_head {summary['baseline_d']} px")
    print(f"Alerts       : {summary['warnings']} warning, {summary['criticals']} critical")
    print(f"Time in alert: {summary['alert_seconds']} s ({summary['alert_pct']}%)")
    for ev in events:
        ind = "+".join(ev["indicators"]) or "-"
        print(f"  t={ev['t']:7.2f}s  {ev['kind']:<11} S={ev['score']}  [{ind}]")


def _draw_hud(cv2, frame, r) -> None:
    color = LEVEL_COLORS.get(r.level, (255, 255, 255))
    if r.calibrating:
        text = f"Calibrating {int(r.calibration_progress * 100)}% - look at the road"
        cv2.putText(frame, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 215, 255), 2)
        return
    if r.face_detected:
        cv2.putText(frame, f"EAR {r.ear:.3f} (<{r.ear_th:.3f})", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.putText(frame, f"MAR {r.mar:.2f}", (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        cv2.putText(frame, f"HeadDrop {r.d_head:.1f} (>{r.d_th:.1f})", (12, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    else:
        cv2.putText(frame, "No face detected", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    cv2.putText(frame, f"Fatigue: {r.level} (S={r.score})", (12, 112), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
    if r.points:
        h, w = frame.shape[:2]
        for eye in (r.points["left_eye"], r.points["right_eye"]):
            for x, y in eye:
                cv2.circle(frame, (int(x * w), int(y * h)), 2, color, -1)
        for x, y in r.points["mouth"]:
            cv2.circle(frame, (int(x * w), int(y * h)), 2, color, -1)
        nx, ny = r.points["nose"]
        cv2.circle(frame, (int(nx * w), int(ny * h)), 3, (255, 255, 255), -1)


def _make_pipeline(cfg, session_id):
    from backend.core.detection.audio import play_async
    from backend.core.pipeline import DrowsinessPipeline
    from backend.core.vision.providers import ProviderUnavailable, get_provider

    try:
        provider = get_provider(os.getenv("FACE_PROVIDER", "auto"), cfg)
    except ProviderUnavailable as exc:
        print(f"error: {exc}", file=sys.stderr)
        return None
    on_escalate = play_async if cfg["alerts"]["audio"] else None
    return DrowsinessPipeline(cfg, provider=provider, session_id=session_id, on_escalate=on_escalate)


# ---- commands -----------------------------------------------------------------

def cmd_run(args) -> int:
    import cv2

    overrides = {"alerts": {"audio": args.audio}, "logging": {"enabled": not args.no_log, "dir": args.log_dir}}
    cfg = load_config(args.profile, overrides)
    pipe = _make_pipeline(cfg, session_id="cli")
    if pipe is None:
        return 2
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"error: cannot open camera {args.camera}", file=sys.stderr)
        return 2
    print("Monitoring. Keep your eyes open and head level for the first 5 s. Press q to quit, r to recalibrate.")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame = cv2.flip(frame, 1)
            r = pipe.process_frame(frame)
            view = pipe.pre.resize(frame)
            _draw_hud(cv2, view, r)
            cv2.imshow("Driver Drowsiness Monitor", view)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                pipe.recalibrate()
    finally:
        cap.release()
        cv2.destroyAllWindows()
        summary = pipe.close()
    _print_summary(summary, pipe.events)
    return 0


def cmd_video(args) -> int:
    import cv2

    path = Path(args.path)
    if not path.is_file():
        print(f"error: {path} not found", file=sys.stderr)
        return 2
    cfg = load_config(args.profile)
    pipe = _make_pipeline(cfg, session_id=path.stem)
    if pipe is None:
        return 2
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    writer, i = None, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        r = pipe.process_frame(frame, t=i / fps)  # deterministic timestamps from the file's own clock
        if args.annotated:
            view = pipe.pre.resize(frame)
            _draw_hud(cv2, view, r)
            if writer is None:
                writer = cv2.VideoWriter(args.annotated, cv2.VideoWriter_fourcc(*"mp4v"), fps, (view.shape[1], view.shape[0]))
            writer.write(view)
        i += 1
    cap.release()
    if writer:
        writer.release()
    summary = pipe.close()
    _print_summary(summary, pipe.events)
    if args.output:
        data = build_export(summary["session_id"], "video", cfg, summary, pipe.thresholds(), pipe.events, list(pipe.timeline))
        Path(args.output).write_text(json.dumps(data), encoding="utf-8")
        print(f"Wrote {args.output}")
    return 0


def cmd_simulate(args) -> int:
    cfg = load_config(args.profile)
    pipe = run_simulation(cfg, args.duration, args.fps, args.seed, args.scenario, session_id="sim")
    summary = pipe.close()
    _print_summary(summary, pipe.events)
    if args.output:
        data = build_export("sim", "simulated", cfg, summary, pipe.thresholds(), pipe.events, list(pipe.timeline))
        Path(args.output).write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        print(f"Wrote {args.output}")
    return 0


def cmd_report(args) -> int:
    events_path = Path(args.log_dir) / "events.csv"
    if not events_path.is_file():
        print(f"error: no events.csv in {args.log_dir}. Run `python cli.py run` first.", file=sys.stderr)
        return 2
    by_session: dict[str, list[dict]] = defaultdict(list)
    for row in read_events(events_path):
        level = {"RECOVERED": "NORMAL", "CRITICAL": "CRITICAL"}.get(row["event_type"], "WARNING")
        by_session[row["session_id"]].append({
            "t": float(row["t"]), "kind": row["event_type"], "level": level, "score": int(row["score"]),
            "indicators": [i for i in row["indicators"].split("+") if i],
        })
    for sid, events in by_session.items():
        end = events[-1]["t"]
        eps = alert_episodes(events, end)
        print(f"Session {sid}: {len(events)} events, {len(eps)} episode(s)")
        for ep in eps:
            print(f"  {ep['start']:8.1f}s -> {ep['end']:8.1f}s  {ep['duration_s']:6.1f}s  peak={ep['peak']}  [{'+'.join(ep['indicators'])}]")
    return 0


def main(argv=None) -> int:
    args = build_argument_parser().parse_args(argv)
    if args.command == "serve":
        import uvicorn
        from backend.api.app import app
        uvicorn.run(app, host=args.host, port=args.port, reload=args.reload)
        return 0
    if args.command == "profiles":
        print("\n".join(["default"] + list_profiles()))
        return 0
    return {"run": cmd_run, "video": cmd_video, "simulate": cmd_simulate, "report": cmd_report}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
