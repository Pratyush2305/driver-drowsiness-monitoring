import { clock, fmt } from "../lib/rows.js";

const WORD = { WARNING: "Warning", CRITICAL: "Critical", DEESCALATED: "Eased to warning", RECOVERED: "Recovered" };

export default function EventsPanel({ events, onSeek }) {
  if (!events.length) return <p className="muted">No alert events yet. Events are logged only when the alert level changes.</p>;
  return (
    <ol className="events">
      {[...events].reverse().map((e, i) => (
        <li key={`${e.t}-${i}`}>
          <button className={`event ${e.kind.toLowerCase()}`} onClick={() => onSeek?.(e.t)} disabled={!onSeek}>
            <span className="mono time">{clock(e.t)}</span>
            <span className="event-main">
              <strong>{WORD[e.kind] || e.kind}</strong>
              <small>{e.indicators.length ? e.indicators.join(" + ") : "all indicators clear"} · S={e.score}</small>
            </span>
            <span className="mono vals">EAR {fmt(e.ear, 2)}<br />MAR {fmt(e.mar, 2)}<br />HD {fmt(e.d_head, 0)}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}
