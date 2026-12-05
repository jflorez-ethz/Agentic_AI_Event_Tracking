"""scripts/run_perception.py --frozen-tag (site rules design, section 9, job 2). No API call, no perception code.

The checks run on a small git repository made in tmp_path: the script's own functions never import the
perception code, and a paid run is never started here.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_perception_script", ROOT / "scripts" / "run_perception.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
           "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.com",
           "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.com"}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=GIT_ENV)


@pytest.fixture
def repo(tmp_path) -> Path:
    """A stand-in for the perception worktree: src/ and tests/ committed and tagged v9-test."""
    r = tmp_path / "perception"
    (r / "src").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "src" / "chain.py").write_text("FROZEN = True\n")
    (r / "tests" / "test_chain.py").write_text("def test_it():\n    pass\n")
    git(r, "init", "-q")
    git(r, "add", ".")
    git(r, "commit", "-q", "-m", "frozen")
    git(r, "tag", "v9-test")
    return r


def test_default_tag_is_v1_gel():
    args = script.parser().parse_args(["--run", "x"])
    assert args.frozen_tag == "v1-gel" == script.FROZEN_TAG
    assert script.parser().parse_args(["--run", "x", "--frozen-tag", "v2-ice"]).frozen_tag == "v2-ice"


def test_code_version_follows_the_tag(repo):
    version = script.code_version(repo, "v9-test")
    assert version["tag"] == "v9-test" and version["frozen"] is True
    assert version["same_as_tag"] is True and version["clean"] is True
    assert script.refusal(version) is None


def test_default_tag_missing_names_the_option(repo):
    version = script.code_version(repo)  # the default tag, v1-gel, is not in this repository
    assert version["tag"] == "v1-gel" and version["frozen"] is False
    assert "v1-gel not found" in version["why"] and "--frozen-tag" in version["why"]
    message = script.refusal(version)
    assert message.startswith("refusing a paid run: the perception code is not the frozen v1-gel")
    assert "--frozen-tag" in message


def test_refusal_names_the_option_after_a_local_change(repo):
    (repo / "src" / "chain.py").write_text("FROZEN = False\n")
    version = script.code_version(repo, "v9-test")
    assert version["frozen"] is False and version["clean"] is False
    message = script.refusal(version)
    assert "the frozen v9-test" in message and "--frozen-tag" in message


def test_a_commit_after_the_tag_is_not_frozen(repo):
    (repo / "src" / "chain.py").write_text("FROZEN = 2\n")
    git(repo, "commit", "-q", "-am", "after the freeze")
    version = script.code_version(repo, "v9-test")
    assert version["same_as_tag"] is False and version["frozen"] is False
    git(repo, "tag", "v10-test")
    assert script.code_version(repo, "v10-test")["frozen"] is True  # frozen again under a new tag


def test_the_script_imports_no_perception_code_at_import():
    assert "security_augmented" not in sys.modules and "send_common" not in sys.modules
