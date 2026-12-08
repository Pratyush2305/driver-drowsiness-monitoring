import { api } from "../api.js";
import { clock } from "../lib/rows.js";

export default function TopBar({
  session, live, level, muted, onMute, mesh, onMesh, onRecalibrate, onEnd, onReset, replay, fps,
}) {
  return (
    <header className="topbar">
      <div className="brand">
        <strong>Driver Drowsiness Monitor</strong>
        <span className={`badge ${level.toLowerCase()}`}>{level}</span>
      </div>
      <div className="meta mono">
        {session.source} · {session.profile}{live && fps ? ` · ${fps} fps` : ""}
      </div>
      <div className="spacer" />

      {!live && replay && (
        <div className="replay">
          <button className="btn sm" onClick={() => replay.setPlaying(!replay.playing)} aria-label={replay.playing ? "Pause" : "Play"}>
            {replay.playing ? "Pause" : replay.cursor >= replay.length - 1 ? "Replay" : "Play"}
          </button>
          <select className="field sm" value={replay.speed} onChange={(e) => replay.setSpeed(Number(e.target.value))} aria-label="Playback speed">
            {[1, 2, 4, 8].map((s) => <option key={s} value={s}>{s}×</option>)}
          </select>
          <input
            type="range" min="0" max={Math.max(replay.duration, 1)} step="0.1" value={replay.t}
            onChange={(e) => { replay.setPlaying(false); replay.seek(Number(e.target.value)); }} aria-label="Seek"
          />
          <span className="mono">{clock(replay.t)} / {clock(replay.duration)}</span>
        </div>
      )}

      {live && (
        <>
          <label className="toggle"><input type="checkbox" checked={mesh} onChange={(e) => onMesh(e.target.checked)} /> 468-point mesh</label>
          <button className="btn sm ghost" onClick={onRecalibrate}>Recalibrate</button>
        </>
      )}
      <label className="toggle"><input type="checkbox" checked={!muted} onChange={(e) => onMute(!e.target.checked)} /> Sound</label>
      <a className="btn sm ghost" href={api.exportUrl(session.id)} download={`session-${session.id}.json`}>Export</a>
      {live ? <button className="btn sm" onClick={onEnd}>End session</button> : <button className="btn sm" onClick={onReset}>New session</button>}
    </header>
  );
}
