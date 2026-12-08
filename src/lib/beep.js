// Browser-side audio warning, fired only when the alert level escalates.
let ctx = null;

export function beep(level) {
  try {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    const pulses = level === "CRITICAL" ? 3 : 1;
    for (let i = 0; i < pulses; i++) {
      const osc = ctx.createOscillator(), gain = ctx.createGain();
      const t0 = ctx.currentTime + i * 0.28;
      osc.frequency.value = level === "CRITICAL" ? 1800 : 1000;
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.exponentialRampToValueAtTime(0.25, t0 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.22);
      osc.connect(gain).connect(ctx.destination);
      osc.start(t0); osc.stop(t0 + 0.24);
    }
  } catch { /* audio is best-effort */ }
}
