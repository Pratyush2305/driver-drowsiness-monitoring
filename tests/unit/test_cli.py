"""Command-line interface execution and output."""
import json

from cli import build_argument_parser, main


def test_simulate_command_writes_valid_export(tmp_path, capsys):
    out = tmp_path / "s.json"
    assert main(["simulate", "-o", str(out)]) == 0
    data = json.loads(out.read_text())
    assert data["format"] == "ddm-session" and data["summary"]["criticals"] == 1
    assert "CRITICAL" in capsys.readouterr().out


def test_profiles_command(capsys):
    assert main(["profiles"]) == 0
    assert "low-light" in capsys.readouterr().out


def test_report_command_reads_logs(tmp_path, capsys):
    from backend.core.config import load_config
    from backend.core.simulation import run_simulation

    cfg = load_config(overrides={"logging": {"enabled": True, "dir": str(tmp_path)}})
    run_simulation(cfg, session_id="demo").close()
    assert main(["report", str(tmp_path)]) == 0
    assert "peak=CRITICAL" in capsys.readouterr().out


def test_report_without_logs_fails_cleanly(tmp_path):
    assert main(["report", str(tmp_path)]) == 2


def test_parser_rejects_unknown_profile():
    import pytest
    with pytest.raises(SystemExit):
        build_argument_parser().parse_args(["simulate", "--profile", "bogus"])
