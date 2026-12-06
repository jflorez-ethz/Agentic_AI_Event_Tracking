"""Shared fixtures for the guard screen tests.

- The cost log goes under tmp_path, never to the real runs/usage.jsonl.
- No test may call a model.
- The tests read the sample under screen/sample/ only, never runs/, site_real/ or never_seen/.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pydantic_ai.models  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from agentlab import usage  # noqa: E402
from screen.server.app import create_app  # noqa: E402
from screen.server.config import load_settings  # noqa: E402

pydantic_ai.models.ALLOW_MODEL_REQUESTS = False


@pytest.fixture(autouse=True)
def keep_logs_out_of_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(usage, "USAGE_LOG", tmp_path / "usage.jsonl")


@pytest.fixture(autouse=True)
def own_address(monkeypatch):
    """The server answers only at 127.0.0.1 or localhost on its own port, so a test client talks to
    http://127.0.0.1:<the app's port> unless the test names another address."""
    plain = TestClient.__init__

    def at_own_address(self, app, base_url=None, *args, **kwargs):
        if base_url is None:
            port = getattr(app.state, "port", None) or app.state.settings.port
            base_url = f"http://127.0.0.1:{port}"
        plain(self, app, base_url, *args, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", at_own_address)


@pytest.fixture
def settings(tmp_path):
    return load_settings(ROOT / "screen/tests/fixtures/settings.test.yaml", data_dir=tmp_path / "data")


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))
