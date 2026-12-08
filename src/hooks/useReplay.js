import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { COL, rowToResult } from "../lib/rows.js";
import { schematicPoints } from "../lib/face.js";

/** Play back a recorded/simulated timeline at 1x, 2x, 4x ... */
export function useReplay(rows, events, session, active) {
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(2);
  const state = useRef({ t: 0 });

  useEffect(() => { setCursor(0); setPlaying(true); state.current.t = 0; }, [rows]);

  useEffect(() => {
    if (!active || !playing || !rows.length) return undefined;
    let raf, last = performance.now();
    const end = rows[rows.length - 1][COL.T];
    const tick = (now) => {
      state.current.t = Math.min(end, state.current.t + ((now - last) / 1000) * speed);
      last = now;
      // binary search the first row at or after t
      let lo = 0, hi = rows.length - 1;
      while (lo < hi) { const mid = (lo + hi) >> 1; if (rows[mid][COL.T] < state.current.t) lo = mid + 1; else hi = mid; }
      setCursor(lo);
      if (state.current.t >= end) { setPlaying(false); return; }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [active, playing, speed, rows]);

  const seek = useCallback((t) => {
    state.current.t = t;
    let lo = 0, hi = rows.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (rows[mid][COL.T] < t) lo = mid + 1; else hi = mid; }
    setCursor(lo);
  }, [rows]);

  const calS = session?.config?.calibration?.duration_s ?? 5;
  const marTh = session?.config?.thresholds?.mar_yawn ?? 0.65;
  const frame = useMemo(() => {
    if (!rows.length) return null;
    const r = rowToResult(rows[Math.min(cursor, rows.length - 1)], calS, marTh);
    r.points = schematicPoints(r.ear, r.mar, r.d_head);
    return r;
  }, [rows, cursor, calS, marTh]);

  const visibleRows = useMemo(() => rows.slice(0, cursor + 1), [rows, cursor]);
  const visibleEvents = useMemo(() => (frame ? events.filter((e) => e.t <= frame.t) : []), [events, frame]);

  return { frame, visibleRows, visibleEvents, cursor, playing, setPlaying, speed, setSpeed, seek, duration: rows.length ? rows[rows.length - 1][COL.T] : 0 };
}
