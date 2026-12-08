import { fmt } from "../lib/rows.js";

function Gauge({ label, value, threshold, max, active, rule, below }) {
  const pct = value == null ? 0 : Math.max(0, Math.min(100, (value / max) * 100));
  const tick = threshold == null ? null : Math.max(0, Math.min(100, (threshold / max) * 100));
  return (
    <div className={`gauge ${active ? "on" : ""}`}>
      <div className="gauge-head">
        <span className="lamp" aria-hidden="true" />
        <span className="gauge-label">{label}</span>
        <span className="gauge-val mono">{value == null ? "–" : fmt(value, max > 10 ? 1 : 3)}</span>
      </div>
      <div className="bar">
        <i style={{ width: `${pct}%` }} />
        {tick != null && <b style={{ left: `${tick}%` }} />}
      </div>
      <small className="mono">{rule} {threshold == null ? "" : fmt(threshold, max > 10 ? 1 : 3)}{active ? (below ? "  · sustained" : "  · sustained") : ""}</small>
    </div>
  );
}

export default function MetricsPanel({ frame, weights }) {
  if (!frame) return <p className="muted">Waiting for the first frame…</p>;
  const w = weights || { eye: 2, head: 2, yawn: 1 };
  const { flags } = frame;
  return (
    <div className="stack">
      <section>
        <h3>Indicators</h3>
        <Gauge label="Eye closure (EAR)" value={frame.ear} threshold={frame.ear_th} max={0.45} active={flags.eye} rule="alert below" below />
        <Gauge label="Yawn (MAR)" value={frame.mar} threshold={frame.mar_th} max={1} active={flags.yawn} rule="alert above" />
        <Gauge label="Head droop (px)" value={frame.d_head} threshold={frame.d_th} max={140} active={flags.head} rule="alert above" />
      </section>

      <section className="card">
        <h3>Fatigue score</h3>
        <p className="formula mono">
          S = {w.eye}·<span className={flags.eye ? "hit" : ""}>{flags.eye ? 1 : 0}</span> + {w.head}·<span className={flags.head ? "hit" : ""}>{flags.head ? 1 : 0}</span> + {w.yawn}·<span className={flags.yawn ? "hit" : ""}>{flags.yawn ? 1 : 0}</span> = <strong>{frame.score}</strong>
        </p>
        <small>eye + head + yawn · gates require the condition to persist, so a blink never counts.</small>
      </section>

      <section className="card">
        <h3>{frame.calibrating ? "Calibrating" : "Personal thresholds"}</h3>
        {frame.calibrating ? (
          <>
            <div className="meter"><i style={{ width: `${Math.round(frame.calibration_progress * 100)}%` }} /></div>
            <small>Sampling your open-eye EAR and head position. Alerts are paused until this finishes.</small>
          </>
        ) : (
          <dl className="kv mono">
            <dt>EAR threshold</dt><dd>{fmt(frame.ear_th, 3)}</dd>
            <dt>Droop threshold</dt><dd>{fmt(frame.d_th, 1)} px</dd>
            <dt>Yawn threshold</dt><dd>{fmt(frame.mar_th, 2)}</dd>
          </dl>
        )}
      </section>
    </div>
  );
}
