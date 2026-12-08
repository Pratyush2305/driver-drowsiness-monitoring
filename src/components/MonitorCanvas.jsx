import { useEffect, useRef } from "react";
import { drawOverlay, FRAME } from "../lib/face.js";

const LABEL = { NORMAL: "Alert", WARNING: "Drowsiness warning", CRITICAL: "Critical fatigue" };

export default function MonitorCanvas({ frame, videoRef, live, mesh, camError }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const ctx = canvasRef.current.getContext("2d");
    ctx.fillStyle = "#0c1113";
    ctx.fillRect(0, 0, FRAME.W, FRAME.H);
    if (live && videoRef.current?.readyState >= 2) {
      ctx.save();
      ctx.translate(FRAME.W, 0);
      ctx.scale(-1, 1);
      ctx.drawImage(videoRef.current, 0, 0, FRAME.W, FRAME.H);
      ctx.restore();
    } else if (!live) {
      ctx.fillStyle = "#1c2b30";
      for (let x = 20; x < FRAME.W; x += 32) for (let y = 20; y < FRAME.H; y += 32) ctx.fillRect(x, y, 2, 2);
    }
    if (frame?.face_detected && frame.points) {
      drawOverlay(ctx, frame.points, frame.level, { mirror: live, mesh: live && mesh ? frame.mesh : null, schematic: !live });
    }
  }, [frame, live, mesh, videoRef]);

  const level = frame?.level || "NORMAL";
  return (
    <div className={`monitor level-${level.toLowerCase()}`}>
      <video ref={videoRef} className="hidden-video" muted playsInline />
      <canvas ref={canvasRef} width={FRAME.W} height={FRAME.H} aria-label="Driver camera view with landmark overlay" />
      {frame && (
        <div className="hud">
          <span className={`badge ${level.toLowerCase()}`}>{LABEL[level]}</span>
          {!live && <span className="chip">replay</span>}
        </div>
      )}
      {frame?.calibrating && (
        <div className="hud-note">
          <strong>Learning your baseline</strong>
          <span>Eyes open, head level, looking ahead.</span>
          <div className="meter"><i style={{ width: `${Math.round(frame.calibration_progress * 100)}%` }} /></div>
        </div>
      )}
      {frame && !frame.face_detected && <div className="hud-note warn"><strong>No face detected</strong><span>Centre your face in the frame and add light.</span></div>}
      {live && !frame && !camError && <div className="hud-note"><strong>Starting camera…</strong></div>}
      {camError && <div className="hud-note warn"><strong>{camError}</strong></div>}
    </div>
  );
}
