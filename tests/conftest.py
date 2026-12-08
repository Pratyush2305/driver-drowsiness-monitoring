"""Pytest configuration and shared fixtures."""
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

# Ensure repository root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.api.app import app, registry
from backend.core.config import load_config


@pytest.fixture
def client():
    """Standard FastAPI TestClient for HTTP integration tests."""
    registry.clear()
    return TestClient(app)


@pytest.fixture
def cfg():
    return load_config()
