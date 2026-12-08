"""Full pipeline behaviour on scripted scenarios, plus logging and insights."""
import csv

from backend.core.analyzers.insights import alert_episodes, analyze
from backend.core.config import load_config
from backend.core.pipeline import DrowsinessPipeline
from backend.core.simulation import generate_signals, run_simulation
from backend.core.storage.session_logger import read_events
from backend.core.vision.providers import SyntheticProvider


def test_alert_driver_never_triggers(cfg):
    pipe = run_simulation(cfg, scenario="alert")
    assert pipe.events == []
    assert pipe.summary()["alert_pct"] == 0.0
    assert pipe.thresholds()["calibrated"]


def test_drowsy_scenario_escalates_warning_then_critical_then_recovers(cfg):
    pipe = run_simulation(cfg)
    kinds = [e["kind"] for e in pipe.events]
    assert kinds[0] == "WARNING" and "CRITICAL" in kinds and kinds[-1] == "RECOVERED"
    warning, critical = pipe.events[0], next(e for e in pipe.events if e["kind"] == "CRITICAL")
    assert warning["indicators"] == ["EAR"] and warning["score"] == 2
    assert set(critical["indicators"]) == {"EAR", "HEAD"} and critical["score"] == 4
    assert 28 < warning["t"] < 33 and 40 < critical["t"] < 45


def test_natural_blinks_do_not_raise_alerts(cfg):
    pipe = run_simulation(cfg, scenario="alert", duration_s=30, seed=3)
    blinks = (generate_signals(30, 30, 3, "alert")["ear"] < 0.2).sum()
    assert blinks > 0 and pipe.events == []


def test_yawn_alone_is_normal_by_default_but_warning_in_sensitive_profile():
    default = run_simulation(load_config())
    sensitive = run_simulation(load_config("sensitive"))
    assert all(e["t"] > 25 for e in default.events)               # first yawn (~15 s) is silent
    assert sensitive.events[0]["indicators"] == ["YAWN"] and sensitive.events[0]["t"] < 20


def test_no_scoring_during_calibration(cfg):
    sp = SyntheticProvider()
    pipe = DrowsinessPipeline(cfg, provider=sp)
    closed = sp.build(ear=0.05, mar=0.1, d_head=62)
    for i in range(60):                                            # 2 s of closed eyes inside the 5 s window
        r = pipe.process_landmarks(closed, i / 30, 640, 480)
        assert r.calibrating and r.level == "NORMAL"


def test_missing_face_is_counted_not_scored(cfg):
    sp = SyntheticProvider()
    pipe = DrowsinessPipeline(cfg, provider=sp)
    for i in range(10):
        r = pipe.process_landmarks(None, i / 30, 640, 480)
        assert not r.face_detected and r.ear is None
    assert pipe.stats["no_face_frames"] == 10


def test_recalibrate_resets_state(cfg):
    pipe = run_simulation(cfg)
    pipe.recalibrate()
    assert not pipe.calibrator.done and pipe.alerts.level == "NORMAL"


def test_event_logger_writes_events_and_one_summary_row(tmp_path):
    cfg = load_config(overrides={"logging": {"enabled": True, "dir": str(tmp_path)}})
    pipe = run_simulation(cfg)
    summary = pipe.close()
    rows = read_events(tmp_path / "events.csv")
    assert [r["event_type"] for r in rows] == [e["kind"] for e in pipe.events]
    with open(tmp_path / "session_logs.csv", newline="") as f:
        summaries = list(csv.DictReader(f))
    assert len(summaries) == 1 and int(summaries[0]["criticals"]) == summary["criticals"]
    pipe.close()                                                   # idempotent
    with open(tmp_path / "session_logs.csv", newline="") as f:
        assert len(list(csv.DictReader(f))) == 1


def test_event_logging_is_orders_of_magnitude_smaller_than_frame_logging(cfg):
    pipe = run_simulation(cfg)
    assert len(pipe.events) < pipe.stats["frames"] / 100


def test_insights_episodes_and_shares(cfg):
    pipe = run_simulation(cfg)
    ins = analyze(pipe.summary(), pipe.events, list(pipe.timeline))
    assert ins["stats"]["episodes"] == 1 and ins["stats"]["peak_score"] == 4
    assert ins["episodes"][0]["peak"] == "CRITICAL"
    assert ins["indicator_share"]["eye"] > ins["indicator_share"]["head"] > 0
    assert abs(sum(ins["level_share"].values()) - 100) < 0.1


def test_open_episode_is_closed_at_session_end():
    eps = alert_episodes([{"t": 5.0, "kind": "WARNING", "level": "WARNING", "indicators": ["EAR"]}], 20.0)
    assert eps[0]["duration_s"] == 15.0 and eps[0]["open"]
