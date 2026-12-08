import { useEffect, useState } from "react";
import { api } from "../api.js";
import { clock } from "../lib/rows.js";

function Share({ label, pct }) {
  return (
    <div className="share">
      <span>{label}</span>
      <div className="bar"><i style={{ width: `${Math.min(100, pct)}%` }} /></div>
      <span className="mono">{pct.toFixed(1)}%</span>
    </div>
  );
}

export default function InsightsPanel({ session, refreshKey, live }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    const load = () =>
      api.insights(session.id).then((d) => alive && (setData(d), setError(""))).catch((e) => alive && setError(e.message));
    load();
    const timer = live ? setInterval(load, 5000) : null;
    return () => { alive = false; if (timer) clearInterval(timer); };
  }, [session.id, refreshKey, live]);

  if (error) return <p className="muted">{error}</p>;
  if (!data) return <p className="muted">Analysing session…</p>;
  const s = data.stats;
  return (
    <div className="stack">
      <section>
        <h3>Session</h3>
        <dl className="kv big">
          <dt>Alert episodes</dt><dd className="mono">{s.episodes}</dd>
          <dt>Time in alert</dt><dd className="mono">{s.alert_seconds.toFixed(1)} s ({s.alert_pct}%)</dd>
          <dt>Peak score</dt><dd className="mono">{s.peak_score}</dd>
          <dt>Longest episode</dt><dd className="mono">{s.longest_episode_s.toFixed(1)} s</dd>
          <dt>First alert</dt><dd className="mono">{s.first_alert_s == null ? "–" : clock(s.first_alert_s)}</dd>
        </dl>
      </section>

      {data.notes.length > 0 && (
        <section className="card">
          {data.notes.map((n) => <p key={n} className="note">{n}</p>)}
        </section>
      )}

      <section>
        <h3>Time each indicator was active</h3>
        <Share label="Eye closure" pct={data.indicator_share.eye} />
        <Share label="Head droop" pct={data.indicator_share.head} />
        <Share label="Yawning" pct={data.indicator_share.yawn} />
      </section>

      <section>
        <h3>Time at each level</h3>
        <Share label="Normal" pct={data.level_share.NORMAL} />
        <Share label="Warning" pct={data.level_share.WARNING} />
        <Share label="Critical" pct={data.level_share.CRITICAL} />
      </section>

      {data.episodes.length > 0 && (
        <section>
          <h3>Episodes</h3>
          <ul className="plain">
            {data.episodes.map((ep) => (
              <li key={ep.start} className="episode">
                <span className={`badge ${ep.peak.toLowerCase()}`}>{ep.peak}</span>
                <span className="mono">{clock(ep.start)}–{clock(ep.end)}</span>
                <small>{ep.duration_s.toFixed(1)} s · {ep.indicators.join(" + ")}{ep.open ? " · ongoing" : ""}</small>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.trigger_combos.length > 0 && (
        <section>
          <h3>What triggered alerts</h3>
          <ul className="plain">
            {data.trigger_combos.map((c) => <li key={c.combo} className="combo"><span className="mono">{c.combo}</span><span className="mono">×{c.count}</span></li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
