"""Configuration loader supporting base defaults and profile overrides."""
import json
from pathlib import Path
from typing import Any

CONFIG_DIRECTORY = Path(__file__).resolve().parents[2] / "config"


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge ``override`` into ``base`` (returns a new dict)."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def list_profiles() -> list[str]:
    """Return available preset names from config/profiles/."""
    profile_dir = CONFIG_DIRECTORY / "profiles"
    if not profile_dir.is_dir():
        return []
    return sorted(p.stem for p in profile_dir.glob("*.json"))


def load_config(profile: str = "", overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Load default configuration, optionally merge a profile and runtime overrides."""
    default_path = CONFIG_DIRECTORY / "default-config.json"
    if not default_path.is_file():
        raise FileNotFoundError(f"Base configuration not found at {default_path}")
    config = json.loads(default_path.read_text(encoding="utf-8"))

    if profile and profile != "default":
        profile_path = CONFIG_DIRECTORY / "profiles" / f"{profile}.json"
        if not profile_path.exists():
            raise ValueError(
                f"Unknown profile '{profile}'. Choose from available presets: {list_profiles()}"
            )
        config = deep_merge(config, json.loads(profile_path.read_text(encoding="utf-8")))
        config["profile"] = profile

    if overrides:
        config = deep_merge(config, overrides)
    return config
