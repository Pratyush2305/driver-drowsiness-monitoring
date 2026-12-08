import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { FRAME } from "../lib/face.js";
import { resultToRow } from "../lib/rows.js";

const MAX_ROWS = 1800;      // ~1-2 minutes of chart history
const SEND_INTERVAL_MS = 55; // upper bound ~18 fps; slower if the backend is slower

/** Capture the webcam, stream JPEG frames to the backend and collect results. */
export function useLive(session, active, { mesh, onEscalate }) {
  const videoRef = useRef(null);
  const [frame, setFrame] = useState(null);
  const [rows, setRows] = useState([]);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState("");
  const [fps, setFps] = useState(0);
  const lastLevel = useRef("NORMAL");
  const meshRef = useRef(mesh);
  const escalateRef = useRef(onEscalate);
  meshRef.current = mesh;
  escalateRef.current = onEscalate;

  const reset = useCallback(() => { setRows([]); setEvents([]); lastLevel.current = "NORMAL"; }, []);

  useEffect(() => {
    if (!active || !session) return undefined;
    let stopped = false, stream = null, timer = null;
    const canvas = document.createElement("canvas");
    canvas.width = FRAME.W; canvas.height = FRAME.H;
    const ctx = canvas.getContext("2d");
    const t0 = performance.now();
    let n = 0, windowStart = t0;

    async function start() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: FRAME.W, height: FRAME.H, facingMode: "user" }, audio: false });
      } catch (e) {
        setError(`Camera unavailable: ${e.message}. Allow camera access (localhost or HTTPS only).`);
        return;
      }
      const video = videoRef.current;
      video.srcObject = stream;
      await video.play().catch(() => {});
      loop();
    }

    async function loop() {
      if (stopped) return;
      const began = performance.now();
      try {
        ctx.drawImage(videoRef.current, 0, 0, FRAME.W, FRAME.H);
        const image = canvas.toDataURL("image/jpeg", 0.7);
        const r = await api.frame(session.id, image, (began - t0) / 1000, meshRef.current);
        if (stopped) return;
        setFrame(r);
        setRows((prev) => {
          const next = prev.length >= MAX_ROWS ? prev.slice(prev.length - MAX_ROWS + 1) : prev.slice();
          next.push(resultToRow(r));
          return next;
        });
        if (r.event) {
          setEvents((prev) => [...prev, r.event]);
          if (r.event.kind === "WARNING" || r.event.kind === "CRITICAL") escalateRef.current?.(r.event.kind);
        }
        lastLevel.current = r.level;
        n += 1;
        const now = performance.now();
        if (now - windowStart > 1000) { setFps(Math.round((n * 1000) / (now - windowStart))); n = 0; windowStart = now; }
        setError("");
      } catch (e) {
        if (!stopped) setError(e.message);
      }
      timer = setTimeout(loop, Math.max(0, SEND_INTERVAL_MS - (performance.now() - began)));
    }

    start();
    return () => {
      stopped = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [session, active]);

  return { videoRef, frame, rows, events, error, fps, reset };
}
