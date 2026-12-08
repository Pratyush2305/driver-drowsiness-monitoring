import MetricsPanel from "./MetricsPanel.jsx";
import EventsPanel from "./EventsPanel.jsx";
import InsightsPanel from "./InsightsPanel.jsx";

const TABS = [["live", "Indicators"], ["events", "Events"], ["insights", "Insights"]];

export default function SidePanel({ session, tab, onTab, frame, events, onSeek, live }) {
  return (
    <aside className="side">
      <nav className="tabs" role="tablist">
        {TABS.map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? "on" : ""} onClick={() => onTab(id)}>
            {label}{id === "events" && events.length > 0 ? ` (${events.length})` : ""}
          </button>
        ))}
      </nav>
      <div className="side-body">
        {tab === "live" && <MetricsPanel frame={frame} weights={session.config?.scoring?.weights} />}
        {tab === "events" && <EventsPanel events={events} onSeek={onSeek} />}
        {tab === "insights" && <InsightsPanel session={session} refreshKey={events.length} live={live} />}
      </div>
    </aside>
  );
}
