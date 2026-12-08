import { useRef, useState } from "react";
import { api } from "../api.js";

const HINTS = {
  default: "Balanced for daylight and indoor light.",
  "low-light": "Stronger contrast enhancement for night driving.",
  sensitive: "Warns on yawning alone and reacts a little sooner.",
  conservative: "Fewer false alarms: needs longer persistence.",
};

export default function StartScreen({ health, error, onOpen }) {
  const [profile, setProfile] = useState("default");
  const [scenario, setScenario] = useState("default");
  const [busy, setBusy] = useState("");
  const [localError, setLocalError] = useState("");
  const fileRef = useRef(null);
  const profiles = health?.profiles || ["default"];
  const face = health?.face_provider;

  const run = async (kind, fn) => {
    setBusy(kind); setLocalError("");
    try { onOpen(await fn()); } catch (e) { setLocalError(e.message); } finally { setBusy(""); }
  };
  const p = profile === "default" ? "" : profile;

  const openFile = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    run("file", async () => api.importSession(JSON.parse(await file.text())));
    e.target.value = "";
  };

  return (
    <div className="start">
      <div className="start-card">
        <h1>Driver Drowsiness Monitor</h1>
        <p className="lede">
          Watches the driver through an ordinary camera and warns when the eyes stay shut, the mouth opens in a yawn, or the head
          drops forward. It learns your normal face in the first five seconds, so no manual setup is needed.
        </p>

        <label className="row">
          <span>Profile</span>
          <select className="field" value={profile} onChange={(e) => setProfile(e.target.value)}>
            {profiles.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <small className="hint">{HINTS[profile] || ""}</small>

        <div className="actions">
          <button className="btn primary" disabled={!!busy} onClick={() => run("camera", () => api.createSession({ profile: p }))}>
            {busy === "camera" ? "Starting…" : "Start camera"}
          </button>
          <div className="inline">
            <select className="field sm" value={scenario} onChange={(e) => setScenario(e.target.value)} aria-label="Demo scenario">
              <option value="default">Drowsy drive (60 s)</option>
              <option value="alert">Alert drive (60 s)</option>
            </select>
            <button className="btn" disabled={!!busy} onClick={() => run("demo", () => api.simulate({ profile: p, scenario }))}>
              {busy === "demo" ? "Running…" : "Replay demo"}
            </button>
          </div>
          <button className="btn ghost" disabled={!!busy} onClick={() => fileRef.current.click()}>Open saved session</button>
          <input ref={fileRef} type="file" accept="application/json,.json" hidden onChange={openFile} />
        </div>

        {(error || localError) && <div className="banner error">{localError || error}</div>}

        <div className="status mono">
          <span className={health ? "ok" : "bad"}>{health ? "backend online" : "backend offline"}</span>
          {face && (
            <span className={face.available ? "ok" : "bad"} title={face.detail || ""}>
              {face.available ? `face model: mediapipe ${face.api}` : "face model unavailable (demo and replay still work)"}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
