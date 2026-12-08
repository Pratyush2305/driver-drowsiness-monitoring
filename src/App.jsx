import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api.js";
import StartScreen from "./components/StartScreen.jsx";
import TopBar from "./components/TopBar.jsx";
import MonitorCanvas from "./components/MonitorCanvas.jsx";
import SignalChart from "./components/SignalChart.jsx";
import SidePanel from "./components/SidePanel.jsx";
import { useLive } from "./hooks/useLive.js";
import { useReplay } from "./hooks/useReplay.js";
import { beep } from "./lib/beep.js";

const LIVE_WINDOW_S = 30;

export default function App() {
  const [health, setHealth] = useState(null);
  const [session, setSession] = useState(null);
  const [rows, setRows] = useState([]);          // recorded timeline (replay / after ending a live session)
  const [recorded, setRecorded] = useState([]);  // recorded events
  const [tab, setTab] = useState("live");
  const [muted, setMuted] = useState(false);
  const [mesh, setMesh] = useState(false);
  const [error, setError] = useState("");
  const mutedRef = useRef(muted);
  mutedRef.current = muted;

  useEffect(() => {
    api.health().then(setHealth).catch(() => setError("Cannot reach backend server. Ensure 'python server.py' is running on port 8000."));
  }, []);

  const live = !!session && session.source === "camera" && !session.ended;
  const onEscalate = useCallback((level) => { if (!mutedRef.current) beep(level); }, []);
  const liveState = useLive(session, live, { mesh, onEscalate });
  const replay = useReplay(rows, recorded, session, !!session && !live);

  // Replays also sound the alarm when the playhead crosses an escalation.
  const lastEvent = useRef(0);
  useEffect(() => {
    if (live) return;
    const ev = replay.visibleEvents;
    if (ev.length < lastEvent.current) lastEvent.current = 0;
    if (ev.length > lastEvent.current && replay.playing) {
      const e = ev[ev.length - 1];
      if ((e.kind === "WARNING" || e.kind === "CRITICAL") && !mutedRef.current) beep(e.kind);
    }
    lastEvent.current = ev.length;
  }, [live, replay.visibleEvents, replay.playing]);

  const handleOpen = async (opened) => {
    setError(""); setTab("live");
    if (opened.source !== "camera") {
      try {
        const [tl, ev] = await Promise.all([api.timeline(opened.id), api.events(opened.id)]);
        setRows(tl.rows); setRecorded(ev.events);
      } catch (e) { setError(e.message); return; }
    } else { setRows([]); setRecorded([]); liveState.reset(); }
    setSession(opened);
  };

  const handleEnd = async () => {
    const ended = await api.end(session.id).catch((e) => { setError(e.message); return null; });
    if (!ended) return;
    setRows(liveState.rows); setRecorded(liveState.events);   // review the drive that just finished
    setSession(ended);
  };

  const handleRecalibrate = async () => {
    await api.recalibrate(session.id).catch((e) => setError(e.message));
    liveState.reset();
  };

  const frame = live ? liveState.frame : replay.frame;
  const shownRows = live ? liveState.rows : replay.visibleRows;
  const shownEvents = live ? liveState.events : replay.visibleEvents;
  const domain = useMemo(() => {
    if (!live) return [0, Math.max(replay.duration, 1)];
    const end = shownRows.length ? shownRows[shownRows.length - 1][0] : LIVE_WINDOW_S;
    return [Math.max(0, end - LIVE_WINDOW_S), Math.max(end, LIVE_WINDOW_S)];
  }, [live, replay.duration, shownRows]);
  const visibleLive = useMemo(() => shownRows.filter((r) => r[0] >= domain[0]), [shownRows, domain]);

  if (!session) return <StartScreen health={health} error={error} onOpen={handleOpen} />;

  return (
    <div className="app">
      <TopBar
        session={session} live={live} level={frame?.level || "NORMAL"} fps={liveState.fps}
        muted={muted} onMute={setMuted} mesh={mesh} onMesh={setMesh}
        onRecalibrate={handleRecalibrate} onEnd={handleEnd}
        onReset={() => { setSession(null); setRows([]); setRecorded([]); }}
        replay={{
          playing: replay.playing, setPlaying: replay.setPlaying, speed: replay.speed, setSpeed: replay.setSpeed,
          seek: replay.seek, duration: replay.duration, t: frame?.t ?? 0, cursor: replay.cursor, length: rows.length,
        }}
      />
      <main className="workspace">
        <section className="canvas-wrap">
          {(error || liveState.error) && !frame?.face_detected && <div className="banner error">{error || liveState.error}</div>}
          <MonitorCanvas frame={frame} videoRef={liveState.videoRef} live={live} mesh={mesh} camError={live && liveState.error.startsWith("Camera") ? liveState.error : ""} />
          <SignalChart
            rows={live ? visibleLive : shownRows} domain={domain} marTh={frame?.mar_th}
            onSeek={live ? undefined : (t) => { replay.setPlaying(false); replay.seek(t); }}
          />
        </section>
        <SidePanel
          session={session} tab={tab} onTab={setTab} frame={frame} events={shownEvents} live={live}
          onSeek={live ? undefined : (t) => { replay.setPlaying(false); replay.seek(Math.max(0, t - 1)); }}
        />
      </main>
    </div>
  );
}
