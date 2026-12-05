"""Model provider choice (Claude or Gemini), the agent's budget per run, and the guard's clip when the agent
does not finish (5 December 2026). No API call: key checks, clients and models are all fakes."""
from __future__ import annotations

import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pydantic_ai import ModelResponse, ToolCallPart, models  # noqa: E402
from pydantic_ai.messages import ModelRequest  # noqa: E402
from pydantic_ai.models.function import AgentInfo, FunctionModel  # noqa: E402

from agentlab import event_check, providers, video_check  # noqa: E402
from agentlab.triage_agent import AgentTriage  # noqa: E402
from cctv_playground.clock import ReplayClock  # noqa: E402
from cctv_playground.context import SiteContext  # noqa: E402
from cctv_playground.recorder import Recorder  # noqa: E402
from cctv_playground.routes import fallback_clip  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.tools import AgentTools  # noqa: E402

models.ALLOW_MODEL_REQUESTS = False  # a test that reaches a real model fails instead of paying

CANDIDATE = {"candidate_id": "CAM-B-1", "camera_id": "CAM-B", "zone": "Dock", "kind": "after_hours_person",
             "first_seen": "2026-01-10T02:00:12", "detected_at": "2026-01-10T02:00:14"}
OK = lambda: None  # noqa: E731 - a key check that passes
NO = lambda why: (lambda: why)  # noqa: E731 - a key check that is refused


@pytest.fixture(autouse=True)
def no_settings_from_outside(monkeypatch, tmp_path):
    """No CCTV_* variable and no models.yaml from the machine running the tests."""
    for name in providers.ENV.values():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(providers, "ROOT", tmp_path)


@pytest.fixture
def tools(site_dir, tmp_path) -> AgentTools:
    site = load_site(site_dir / "site" / "index.json")
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.start + timedelta(seconds=14))  # now = 02:00:14
    return AgentTools(Recorder(site, clock, tmp_path / "clips"), SiteContext(site, clock))


class FakeChecker:
    calls, cost_usd, ask_escalated, models_used = 0, 0.0, False, []


def verdict_model(reason="A person on the dock at 02:00:12, no record explains it.", seen=None):
    """A brain that answers at once (escalate, high), recording the instructions it was given."""
    def fn(messages, info: AgentInfo) -> ModelResponse:
        if seen is not None:
            seen.extend(m.instructions for m in messages if isinstance(m, ModelRequest) and m.instructions)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,
                                                 {"verdict": "escalate", "priority": "high", "reason": reason})])
    return FunctionModel(fn)


def failing_model():
    def fn(messages, info):
        raise RuntimeError("ModelAuthenticationError: status_code: 401, invalid x-api-key")
    return FunctionModel(fn)


# --- settings: defaults, config file, environment, command line -------------------------------
def test_defaults():
    req = providers.resolve({}, env={})
    assert req.provider == "auto" and req.budget_usd == 0.30
    assert req.models["claude"] == {"triage": "claude-haiku-5-5", "video": "claude-haiku-5-5",
                                    "second_look": "claude-sonnet-5-5"}
    assert req.models["gemini"] == {"triage": "gemini-3.6-flash", "video": "gemini-3.6-flash",
                                    "second_look": "gemini-4-hydrogen"}


def test_command_line_beats_environment_beats_config(tmp_path):
    cfg = tmp_path / "models.yaml"
    cfg.write_text("provider: claude\nbudget_usd: 0.5\nmodels:\n  gemini: {second_look: gemini-3.8-flash}\n"
                   "  claude: {triage: claude-sonnet-5-5}\n")
    req = providers.resolve({"config": str(cfg)}, env={})
    assert (req.provider, req.budget_usd) == ("claude", 0.5)
    assert req.models["gemini"]["second_look"] == "gemini-3.8-flash"
    assert req.models["claude"]["triage"] == "claude-sonnet-5-5"

    env = {"CCTV_PROVIDER": "gemini", "CCTV_BUDGET_USD": "0.2", "CCTV_TRIAGE_MODEL": "claude-haiku-5-5"}
    req = providers.resolve({"config": str(cfg)}, env=env)
    assert (req.provider, req.budget_usd, req.models["claude"]["triage"]) == ("gemini", 0.2, "claude-haiku-5-5")
    assert req.sources["provider"] == "environment"

    req = providers.resolve({"config": str(cfg), "provider": "auto", "budget_usd": 0.1,
                             "video": "gemini-3.5-flash-lite"}, env=env)
    assert (req.provider, req.budget_usd) == ("auto", 0.1)
    assert req.models["gemini"]["video"] == "gemini-3.5-flash-lite"
    assert req.models["claude"]["video"] == "claude-haiku-5-5"  # a model name only sets its own provider
    assert req.sources["provider"] == "command line"


def test_config_from_the_environment_and_default_file(tmp_path, monkeypatch):
    cfg = tmp_path / "other.yaml"
    cfg.write_text("provider: gemini\n")
    assert providers.resolve({}, env={"CCTV_MODEL_CONFIG": str(cfg)}).provider == "gemini"
    (tmp_path / "models.yaml").write_text("budget_usd: 1.0\n")  # providers.ROOT is tmp_path here
    assert providers.resolve({}, env={}).budget_usd == 1.0


@pytest.mark.parametrize("cli, message", [
    ({"provider": "openai"}, "use auto, claude or gemini"),
    ({"triage": "gpt-9"}, "must start with claude or gemini"),
    ({"budget_usd": 0}, "must be above 0"),
])
def test_bad_settings_stop(cli, message):
    with pytest.raises(providers.ProviderError, match=message):
        providers.resolve(cli, env={})


def test_bad_config_file_stops(tmp_path):
    cfg = tmp_path / "m.yaml"
    cfg.write_text("provder: claude\n")
    with pytest.raises(providers.ProviderError, match="unknown keys"):
        providers.resolve({"config": str(cfg)}, env={})


def test_model_prefix_is_accepted():
    req = providers.resolve({"triage": "anthropic:claude-sonnet-5-5"}, env={})
    assert req.models["claude"]["triage"] == "claude-sonnet-5-5"


# --- the start-up choice ------------------------------------------------------------------------
def test_auto_prefers_claude_when_its_key_works():
    c = providers.choose(providers.resolve({}, env={}), {"claude": OK, "gemini": NO("not checked")})
    assert (c.provider, c.triage, c.video, c.second_look) == \
        ("claude", "claude-haiku-5-5", "claude-haiku-5-5", "claude-sonnet-5-5")
    assert c.evaluated and c.key_check == {"claude": "ok"}


def test_auto_falls_back_to_gemini_when_claude_is_refused():
    c = providers.choose(providers.resolve({}, env={}),
                         {"claude": NO("AuthenticationError: invalid x-api-key"), "gemini": OK})
    assert (c.provider, c.triage, c.video, c.second_look) == \
        ("gemini", "gemini-3.6-flash", "gemini-3.6-flash", "gemini-4-hydrogen")
    assert c.key_check == {"claude": "AuthenticationError: invalid x-api-key", "gemini": "ok"}
    assert not c.evaluated


def test_auto_stops_when_no_key_works():
    with pytest.raises(providers.ProviderError) as err:
        providers.choose(providers.resolve({}, env={}), {"claude": NO("not set"), "gemini": NO("refused")})
    assert "No model provider can be used" in str(err.value) and "Nothing was processed" in str(err.value)
    assert "claude: not set" in str(err.value) and "gemini: refused" in str(err.value)


@pytest.mark.parametrize("forced, other", [("claude", "gemini"), ("gemini", "claude")])
def test_forced_provider_never_falls_back(forced, other):
    checks = {forced: NO("refused"), other: lambda: pytest.fail("the other provider was checked")}
    with pytest.raises(providers.ProviderError, match=f"--provider {forced}: the key does not work"):
        providers.choose(providers.resolve({"provider": forced}, env={}), checks)


def test_changed_claude_model_is_not_the_evaluated_set():
    c = providers.choose(providers.resolve({"second_look": "claude-opus-5-5"}, env={}), {"claude": OK})
    assert c.second_look == "claude-opus-5-5" and not c.evaluated


def test_start_prints_provider_and_models(monkeypatch):
    monkeypatch.setattr(providers, "load_keys", lambda: None)
    lines: list[str] = []
    c = providers.start({}, checks={"claude": NO("not set"), "gemini": OK}, out=lines.append)
    assert c.provider == "gemini"
    assert lines[0] == ("Models: provider gemini | triage gemini-3.6-flash | video check gemini-3.6-flash | "
                        "second look gemini-4-hydrogen | budget 0.30 USD per run")
    assert "Claude not usable: not set" in lines[1]


# --- the free key checks (fake clients) ----------------------------------------------------------
def test_anthropic_check_lists_one_model(monkeypatch):
    import anthropic

    calls = []

    class FakeModels:
        def list(self, **kw):
            calls.append(kw)
            return []

    class FakeClient:
        def __init__(self, **kw):
            calls.append(("client", kw["api_key"]))
            self.models = FakeModels()

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    assert providers.check_anthropic("sk-test") is None
    assert calls == [("client", "sk-test"), {"limit": 1}]
    assert providers.check_anthropic("") == "ANTHROPIC_API_KEY is not set"


def test_refused_key_gives_the_reason(monkeypatch):
    import anthropic
    from google import genai

    class Refused:
        def __init__(self, **kw):
            raise RuntimeError("401 invalid x-api-key")

    monkeypatch.setattr(anthropic, "Anthropic", Refused)
    monkeypatch.setattr(genai, "Client", Refused)
    assert providers.check_anthropic("bad") == "RuntimeError: 401 invalid x-api-key"
    assert providers.check_gemini("bad") == "RuntimeError: 401 invalid x-api-key"
    assert providers.check_gemini("") == "GEMINI_API_KEY (or GOOGLE_API_KEY) is not set"


def test_gemini_check_lists_one_model(monkeypatch):
    from google import genai

    seen = []

    class FakeClient:
        def __init__(self, api_key):
            seen.append(api_key)
            self.models = self

        def list(self, config):
            seen.append(config)
            return iter(["gemini-3.6-flash"])

    monkeypatch.setattr(genai, "Client", FakeClient)
    assert providers.check_gemini("g-key") is None
    assert seen == ["g-key", {"page_size": 1}]


def test_gemini_key_names(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", " g2 ")
    assert providers.gemini_key() == "g2"
    monkeypatch.setenv("GEMINI_API_KEY", "g1")
    assert providers.gemini_key() == "g1"


# --- the video check on Gemini (fake client) ------------------------------------------------------
def test_video_checker_on_gemini_uses_gemini_models(monkeypatch, tmp_path):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    monkeypatch.setattr(video_check, "probe_duration", lambda p: 20.0)
    calls = []

    def fake_check(client, model, clip, duration, **kw):
        calls.append(model)
        return {"scene": "s", "video_visible": True, "events": [], "usage": {"cost_usd": 0.003}}

    monkeypatch.setattr(video_check, "gemini_frames_check", fake_check)
    monkeypatch.setattr(video_check, "claude_check", lambda *a, **k: pytest.fail("Claude was called"))
    vc = video_check.VideoChecker(object(), "after_hours_person", default_model="gemini-3.6-flash",
                                  strong_model="gemini-4-hydrogen", provider="gemini")
    out = vc.check(str(clip), "anyone?")  # no event of the alert's type: the rule asks the strong model
    assert calls == ["gemini-3.6-flash", "gemini-4-hydrogen"] == vc.models_used
    assert out["model"] == "gemini-4-hydrogen" and vc.cost_usd == pytest.approx(0.006)


def test_gemini_frames_check_sends_the_same_frames_and_schema(monkeypatch, tmp_path):
    frames = []
    for i in range(3):
        p = tmp_path / f"f{i}.jpg"
        p.write_bytes(b"\xff\xd8jpeg")
        frames.append((float(i), p))
    monkeypatch.setattr(event_check, "extract_frames", lambda clip, duration, n: frames)
    sent = {}

    class Usage:
        prompt_token_count, candidates_token_count, thoughts_token_count = 2000, 100, 50

    class Response:
        text = json.dumps({"scene": "dock", "video_visible": True, "events": [
            {"event_type": "after_hours_person", "start_s": 1, "end_s": 2, "real": True, "reason": "walks"}]})
        usage_metadata = Usage()

    class Client:
        class models:  # noqa: N801
            @staticmethod
            def generate_content(model, contents, config):
                sent.update(model=model, contents=contents, config=config)
                return Response()

    out = event_check.gemini_frames_check(Client(), "gemini-3.6-flash", tmp_path / "c.mp4", 20.0, n_frames=3,
                                          focus="who is on the dock?")
    parts = sent["contents"][0].parts
    assert sent["model"] == "gemini-3.6-flash"
    assert sum(1 for p in parts if p.inline_data is not None) == 3
    assert parts[-1].text.endswith("Focus from the operator: who is on the dock?")
    assert sent["config"].response_json_schema == event_check.load_prompt()["schema"]
    assert str(sent["config"].thinking_config.thinking_level).endswith("LOW")
    assert out["events"][0]["event_type"] == "after_hours_person"
    assert out["usage"]["provider"] == "google" and out["usage"]["output_tokens"] == 150
    assert out["usage"]["cost_usd"] == pytest.approx((2000 * 0.75 + 150 * 3.75) / 1e6, abs=1e-6)


# --- the agent on a chosen provider ---------------------------------------------------------------
def gemini_choice(budget=0.30):
    return providers.Choice(provider="gemini", triage="gemini-3.6-flash", video="gemini-3.6-flash",
                            second_look="gemini-4-hydrogen", budget_usd=budget)


def test_agent_on_gemini(tools, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-never-used")
    triage = AgentTriage(choice=gemini_choice(), checker_factory=lambda kind, tag: FakeChecker())
    from pydantic_ai.models.google import GoogleModel
    assert isinstance(triage.agent.model, GoogleModel) and triage.agent.model.model_name == "gemini-3.6-flash"
    seen: list[str] = []
    with triage.agent.override(model=verdict_model(seen=seen)):
        final = triage(CANDIDATE, tools, [])
    assert final["verdict"] == "escalate"
    assert "gemini-4-hydrogen" in seen[0] and "claude-sonnet-5-5" not in seen[0]
    s = triage.stats["CAM-B-1"]
    assert s["provider"] == "gemini" and s["models_used"] == ["gemini-3.6-flash"]


def test_agent_without_a_choice_is_unchanged(tools):
    triage = AgentTriage(checker_factory=lambda kind, tag: FakeChecker())
    assert triage.agent.model == "anthropic:claude-haiku-5-5" and triage.budget_usd is None
    seen: list[str] = []
    with triage.agent.override(model=verdict_model(seen=seen)):
        triage(CANDIDATE, tools, [])
    assert "claude-sonnet-5-5" in seen[0]
    assert triage.stats["CAM-B-1"]["provider"] == "claude"


def test_claude_choice_keeps_joshuas_models(tools):
    c = providers.choose(providers.resolve({}, env={}), {"claude": OK})
    triage = AgentTriage(choice=c, checker_factory=lambda kind, tag: FakeChecker())
    assert triage.agent.model == "anthropic:claude-haiku-5-5"
    checker = triage._default_checker("after_hours_person", "t")
    assert (checker.provider, checker.default_model, checker.strong_model) == \
        ("claude", "claude-haiku-5-5", "claude-sonnet-5-5")


# --- the budget per run ----------------------------------------------------------------------------
def test_budget_reached_passes_the_alert_to_a_person_without_a_model(tools, tmp_path):
    c = providers.choose(providers.resolve({"budget_usd": 0.01}, env={}), {"claude": OK})
    triage = AgentTriage(choice=c, run_dir=tmp_path / "run", checker_factory=lambda kind, tag: FakeChecker())
    triage.stats["EARLIER"] = {"cost_usd": 0.012}  # an earlier alert spent past the cap
    with triage.agent.override(model=FunctionModel(lambda m, i: pytest.fail("a model was called"))):
        final = triage(CANDIDATE, tools, [])
    assert final["verdict"] == "escalate"
    assert "agent budget for this run reached (0.0120 of 0.01 USD)" in final["reason"]
    assert final["reason"].endswith("Passed to a person.")
    assert len(final["evidence"]) == 1 and Path(final["evidence"][0]).is_file()  # the guard still gets the clip
    assert triage.budget_stops == ["CAM-B-1"]
    assert triage.stats["CAM-B-1"]["budget_stop"] and triage.stats["CAM-B-1"]["cost_usd"] == 0.0
    assert json.loads((tmp_path / "run" / "CAM-B-1.json").read_text())["stats"]["budget_stop"]


def test_budget_not_reached_runs_the_agent(tools):
    triage = AgentTriage(budget_usd=1.0, checker_factory=lambda kind, tag: FakeChecker())
    with triage.agent.override(model=verdict_model()):
        final = triage(CANDIDATE, tools, [])
    assert final["reason"].startswith("A person on the dock") and triage.budget_stops == []


# --- the clip when the agent does not finish (the G509 rehearsal, 5 December) -------------------
def test_failed_agent_still_gives_the_guard_a_clip(tools):
    """The rehearsal's agent failed on a 401 before any tool call: the card said "evidence clip missing"."""
    triage = AgentTriage(checker_factory=lambda kind, tag: FakeChecker())
    with triage.agent.override(model=failing_model()):
        final = triage(CANDIDATE, tools, [])
    assert final["reason"].startswith("Agent could not finish") and final["reason"].endswith("Passed to a person.")
    [clip] = final["evidence"]
    # 20 s before first seen (01:59:52), clamped to the start of the recording (02:00:00), up to detection
    assert Path(clip).is_file() and Path(clip).name == "CAM-B_20260110-020000_020014.mp4"
    assert tools.trace == []  # cut by the recorder, not by a tool: the agent's trace is unchanged


def test_finished_agent_keeps_its_own_evidence(tools):
    triage = AgentTriage(checker_factory=lambda kind, tag: FakeChecker())
    with triage.agent.override(model=verdict_model()):
        final = triage(CANDIDATE, tools, [])
    assert final["evidence"] == []  # as before: no clip is added to a verdict the agent finished


def test_fallback_clip_never_raises(tools):
    assert fallback_clip({**CANDIDATE, "camera_id": "NO-SUCH-CAMERA"}, tools) == []
    assert fallback_clip({"camera_id": "CAM-B"}, tools) == []


def test_routes_give_a_clip_when_the_triage_raises(site_dir, tmp_path):
    import evaluate
    from cctv_playground import routes
    from cctv_playground.alerts import AlertStore

    site = load_site(site_dir / "site" / "index.json")
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.start + timedelta(seconds=14))
    recorder, context = Recorder(site, clock, tmp_path / "clips"), SiteContext(site, clock)
    store = AlertStore(tmp_path / "store")

    def broken(*a):
        raise RuntimeError("boom")

    item = {**CANDIDATE, "route": "agent_first", "kind": "after_hours_activity"}
    out = routes.handle(item, store, broken, lambda: AgentTools(recorder, context), clock.now)
    alert = next(a for a in store.all() if a["id"] == out["alert_id"])
    assert alert["reason"].endswith("Passed to a person.") and len(alert["evidence"]) == 1
    assert evaluate  # imported for its side effects on sys.path only


# --- evaluate.py: start-up check, run.json, audit log and run log ---------------------------------
def test_evaluate_stops_before_any_alert_when_no_key_works(site_dir, monkeypatch, tmp_path):
    import evaluate

    monkeypatch.setattr(evaluate, "_CHOSEN", [])
    monkeypatch.setattr(providers, "load_keys", lambda: None)
    monkeypatch.setattr(providers, "CHECKS", {"claude": NO("not set"), "gemini": NO("not set")})
    monkeypatch.setattr(evaluate, "run_dir_for", lambda now, repeat=None: tmp_path / "never")
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--triage", "agent", "--index",
                                      str(site_dir / "site" / "index.json")])
    with pytest.raises(SystemExit, match="No model provider can be used"):
        evaluate.main()
    assert not (tmp_path / "never").exists()


def test_evaluate_records_provider_and_models(site_dir, monkeypatch, tmp_path, capsys):
    import evaluate

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-never-used")
    monkeypatch.setattr(evaluate, "_CHOSEN", [])
    monkeypatch.setattr(providers, "load_keys", lambda: None)
    monkeypatch.setattr(providers, "CHECKS", {"claude": NO("AuthenticationError: invalid x-api-key"),
                                              "gemini": OK})
    made = []

    def real_agent_with_fake_brain(now, repeat=None):
        return tmp_path / "run"

    monkeypatch.setattr(evaluate, "run_dir_for", real_agent_with_fake_brain)
    original = evaluate.make_agent

    def make_agent(*a, **kw):
        agent = original(*a, **kw)
        agent.checker_factory = lambda kind, tag: FakeChecker()
        agent.agent = agent.perception_agent = _overridden(agent.agent)
        made.append(agent)
        return agent

    monkeypatch.setattr(evaluate, "make_agent", make_agent)
    monkeypatch.setattr(sys, "argv", ["evaluate.py", "--triage", "agent", "--delay", "2", "--budget-usd", "0.5",
                                      "--index", str(site_dir / "site" / "index.json")])
    evaluate.main()
    out = capsys.readouterr().out
    assert "Models: provider gemini | triage gemini-3.6-flash" in out
    info = json.loads((tmp_path / "run" / "run.json").read_text())
    assert info["provider"] == "gemini" and info["budget_usd"] == 0.5
    assert info["models"] == {"triage": "gemini-3.6-flash", "video": "gemini-3.6-flash",
                              "second_look": "gemini-4-hydrogen"}
    assert info["models_used"] == ["gemini-3.6-flash"] and info["evaluated_configuration"] is False
    assert info["key_check"]["claude"].startswith("AuthenticationError")
    first = json.loads((tmp_path / "run" / "audit.jsonl").read_text().splitlines()[0])
    assert first["type"] == "models" and first["provider"] == "gemini"


class _overridden:
    """An agent whose run_sync always uses a scripted brain (for a whole evaluate.main run)."""

    def __init__(self, agent):
        self.agent = agent

    def run_sync(self, *a, **kw):
        with self.agent.override(model=verdict_model()):
            return self.agent.run_sync(*a, **kw)


def test_run_log_rows_name_the_provider_only_for_agent_runs():
    from agentlab import run_log

    alert = {"id": "A-001", "verdict": "escalate", "priority": "high", "reason": "r", "trace": [],
             "candidate": {"candidate_id": "C-1", "detected_at": "2026-01-10T02:00:14",
                           "first_seen": "2026-01-10T02:00:12", "route": "agent_first"}}
    row = run_log._triaged(alert, {"A-001": alert}, {"C-1": {"seconds": 1, "cost_usd": 0.001,
                                                               "provider": "gemini",
                                                               "models_used": ["gemini-3.6-flash"]}})
    assert (row["agent_provider"], row["agent_models"], row["agent_budget_stop"]) == \
        ("gemini", ["gemini-3.6-flash"], False)
    row = run_log._triaged(alert, {"A-001": alert}, None)
    assert "agent_provider" not in row


# --- the rehearsal site points at the G509 video ----------------------------------------------------
def test_rehearsal_site_points_at_the_g509_video():
    site = load_site(ROOT.parent / "rehearsal" / "g509" / "index.json")
    [cam] = site.cameras
    assert cam.id == "G509"
    assert cam.path == (ROOT.parent / "data" / "meva" / "videos"
                        / "2018-03-11.16-10-00.16-15-00.bus.G509.r13.avi").resolve()
    assert cam.start.isoformat() == "2018-03-11T16:10:00" and cam.duration_s == 300
