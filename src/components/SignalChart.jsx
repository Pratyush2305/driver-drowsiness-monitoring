import { useEffect, useRef } from "react";
import { COL } from "../lib/rows.js";

const BANDS = ["transparent", "rgba(255,179,71,0.16)", "rgba(255,93,93,0.22)"];

/** Four stacked strips (EAR, MAR, head droop, score) sharing one time axis, with alert bands behind. */
function draw(canvas, rows, domain, marTh) {
  const dpr = window.devicePixelRatio || 1;
  const { clientWidth: w, clientHeight: h } = canvas;
  if (!w || !h) return;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, w, h);
  const css = getComputedStyle(document.documentElement);
  const chalk = css.getPropertyValue("--chalk").trim(), faint = css.getPropertyValue("--faint").trim();
  const lamp = css.getPropertyValue("--lamp").trim(), rule = css.getPropertyValue("--rule").trim();
  ctx.font = '11px "IBM Plex Mono", monospace';

  const L = 46, R = 10, T = 6, GAP = 8;
  const [t0, t1] = domain;
  const x = (t) => L + ((t - t0) / Math.max(t1 - t0, 1e-6)) * (w - L - R);
  const dVals = rows.map((r) => r[COL.D]).filter((v) => v != null);
  const dLo = Math.min(40, ...(dVals.length ? dVals : [40])) - 5, dHi = Math.max(110, ...(dVals.length ? dVals : [110])) + 5;
  const strips = [
    { name: "EAR", col: COL.EAR, th: COL.EAR_TH, lo: 0, hi: 0.45, unit: 2, below: true },
    { name: "MAR", col: COL.MAR, thConst: marTh, lo: 0, hi: 1, unit: 2 },
    { name: "Head", col: COL.D, th: COL.D_TH, lo: dLo, hi: dHi, unit: 0 },
    { name: "S", col: COL.SCORE, lo: 0, hi: 5, unit: 0, step: true, lines: [2, 4] },
  ];
  const sh = (h - T - GAP * (strips.length - 1) - 16) / strips.length;

  strips.forEach((s, k) => {
    const top = T + k * (sh + GAP);
    const y = (v) => top + sh - ((v - s.lo) / (s.hi - s.lo)) * sh;
    ctx.fillStyle = "rgba(255,255,255,0.02)"; ctx.fillRect(L, top, w - L - R, sh);
    // alert bands
    for (let i = 0; i < rows.length; i++) {
      const lv = rows[i][COL.LEVEL];
      if (!lv) continue;
      const xa = x(rows[i][COL.T]), xb = x(rows[Math.min(i + 1, rows.length - 1)][COL.T]);
      ctx.fillStyle = BANDS[lv]; ctx.fillRect(xa, top, Math.max(xb - xa, 1), sh);
    }
    ctx.strokeStyle = rule; ctx.lineWidth = 1; ctx.strokeRect(L + 0.5, top + 0.5, w - L - R - 1, sh - 1);
    ctx.fillStyle = faint; ctx.textAlign = "right";
    ctx.fillText(s.name, L - 8, top + 12);
    ctx.fillText(s.hi.toFixed(s.unit), L - 8, top + 24 > top + sh ? top + sh : top + 24);
    ctx.fillText(s.lo.toFixed(s.unit), L - 8, top + sh - 2);

    // thresholds
    ctx.setLineDash([5, 4]); ctx.strokeStyle = lamp; ctx.lineWidth = 1.2;
    if (s.lines) s.lines.forEach((v) => { ctx.beginPath(); ctx.moveTo(L, y(v)); ctx.lineTo(w - R, y(v)); ctx.stroke(); });
    else if (s.thConst != null) { ctx.beginPath(); ctx.moveTo(L, y(s.thConst)); ctx.lineTo(w - R, y(s.thConst)); ctx.stroke(); }
    else if (s.th != null && rows.length) {
      ctx.beginPath();
      rows.forEach((r, i) => (i ? ctx.lineTo(x(r[COL.T]), y(r[s.th])) : ctx.moveTo(x(r[COL.T]), y(r[s.th]))));
      ctx.stroke();
    }
    ctx.setLineDash([]);

    // signal
    ctx.strokeStyle = chalk; ctx.lineWidth = 1.5; ctx.beginPath();
    let pen = false, prevY = 0;
    for (const r of rows) {
      const v = r[s.col];
      if (v == null) { pen = false; continue; }
      const px = x(r[COL.T]), py = Math.max(top, Math.min(top + sh, y(v)));
      if (!pen) { ctx.moveTo(px, py); pen = true; }
      else if (s.step) { ctx.lineTo(px, prevY); ctx.lineTo(px, py); }
      else ctx.lineTo(px, py);
      prevY = py;
    }
    ctx.stroke();
  });

  // time axis
  ctx.fillStyle = faint; ctx.textAlign = "center";
  const span = t1 - t0, stepT = span > 120 ? 30 : span > 40 ? 10 : 5;
  for (let t = Math.ceil(t0 / stepT) * stepT; t <= t1; t += stepT) ctx.fillText(`${Math.round(t)}s`, x(t), h - 3);
  // playhead
  if (rows.length) {
    const px = x(rows[rows.length - 1][COL.T]);
    ctx.strokeStyle = lamp; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(px, T); ctx.lineTo(px, h - 16); ctx.stroke();
  }
}

export default function SignalChart({ rows, domain, marTh = 0.65, onSeek }) {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current;
    draw(c, rows, domain, marTh);
    const ro = new ResizeObserver(() => draw(c, rows, domain, marTh));
    ro.observe(c);
    return () => ro.disconnect();
  }, [rows, domain, marTh]);

  const click = (e) => {
    if (!onSeek) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const f = (e.clientX - rect.left - 46) / (rect.width - 56);
    onSeek(Math.max(0, Math.min(1, f)) * (domain[1] - domain[0]) + domain[0]);
  };
  return <canvas ref={ref} className="chart" onClick={click} aria-label="EAR, MAR, head droop and fatigue score over time" />;
}
