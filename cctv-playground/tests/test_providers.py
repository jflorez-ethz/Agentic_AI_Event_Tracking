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
OK = lambda wanted=None: None  # noqa: E731 - a key check that passes
NO = lambda why: (lambda wanted=None: why)  # noqa: E731 - a key check that is refused


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test in this file may open a connection: a request that would leave the machine fails here."""
    import socket

    def refuse(self, *a, **kw):
        raise AssertionError("a test tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)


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
    checks = {forced: NO("refused"), other: lambda wanted=None: pytest.fail("the other provider was checked")}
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

        def close(self):
            calls.append("closed")

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    assert providers.check_anthropic("sk-test") is None
    assert calls == [("client", "sk-test"), {"limit": 100}, "closed"]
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
            return iter([])

        def close(self):
            seen.append("closed")

    monkeypatch.setattr(genai, "Client", FakeClient)
    assert providers.check_gemini("g-key") is None
    assert seen == ["g-key", {"page_size": 100}, "closed"]


# --- a closed client refuses every request (the 5 December rehearsal bug) -------------------------
class _Connection:
    """The inner connection of a client: refuses any request once closed, like httpx."""

    def __init__(self):
        self.closed = False

    def send(self):
        if self.closed:
            raise RuntimeError("Cannot send a request, as the client has been closed.")


class _Model:
    def __init__(self, name):
        self.name = self.id = name


class _ModelsResource:
    """Holds only the connection, not the client: exactly what google.genai's Client.models does."""

    def __init__(self, conn, names):
        self._conn, self._names = conn, names

    def list(self, **kw):
        self._conn.send()
        return iter([_Model(n) for n in self._names])

    def generate_content(self, **kw):
        self._conn.send()
        return "answer"


def closing_client(names):
    """A fake SDK client class that closes its connection when closed or garbage-collected and refuses any
    request after that, as the real google.genai Client does; and the list of the connections it made.
    Nothing here keeps a client alive, or the bug would be hidden."""
    conns: list[_Connection] = []

    class Client:
        def __init__(self, *a, **kw):
            self._conn = _Connection()
            self.models = _ModelsResource(self._conn, list(names))
            conns.append(self._conn)

        def close(self):
            self._conn.closed = True

        def __del__(self):
            self.close()

    return Client, conns


GEMINI_ALL = ["models/gemini-3.6-flash", "models/gemini-3.8-flash", "models/gemini-4-hydrogen"]
CLAUDE_ALL = ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"]


def test_gemini_check_works_with_a_client_that_closes_when_collected(monkeypatch):
    from google import genai

    Client, conns = closing_client(GEMINI_ALL)
    monkeypatch.setattr(genai, "Client", Client)
    assert providers.check_gemini("g-key", providers.DEFAULTS["gemini"]) is None
    assert len(conns) == 1 and conns[0].closed  # the check's own client, closed at the end


def test_anthropic_check_works_with_a_client_that_closes_when_collected(monkeypatch):
    import anthropic

    Client, conns = closing_client(CLAUDE_ALL)
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    assert providers.check_anthropic("sk-key", providers.DEFAULTS["claude"]) is None
    assert len(conns) == 1 and conns[0].closed


@pytest.mark.parametrize("provider", ["gemini", "claude"])
def test_every_role_gets_an_open_client_after_the_key_check(provider, monkeypatch):
    """The start-up check closes its own client; the video check and the second look (one shared client)
    then get a new, open one, which still works after garbage collection."""
    import gc

    import anthropic
    from google import genai

    Client, conns = closing_client(GEMINI_ALL + CLAUDE_ALL)
    monkeypatch.setattr(genai, "Client", Client)
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-key")
    monkeypatch.setattr(providers, "load_keys", lambda: None)

    choice = providers.start({"provider": provider}, out=lambda line: None)  # the real CHECKS, fake SDK
    assert choice.provider == provider and conns[0].closed

    if provider == "gemini":
        brain = providers.brain_model("gemini", choice.triage)  # Pydantic AI's own client (real SDK)
    agent = AgentTriage(choice=choice)
    for kind, role_model in (("after_hours_person", choice.video), ("unattended_object", choice.second_look)):
        checker = agent._default_checker(kind, "t")
        gc.collect()
        assert checker.client.models.generate_content(model=role_model) == "answer"
    assert len(conns) == 2 and not conns[1].closed  # one client for the video check and the second look
    if provider == "gemini":
        gc.collect()
        assert not brain.client._api_client._async_httpx_client.is_closed


def test_gemini_brain_keeps_its_client_open(monkeypatch):
    """The triage brain on Gemini (Pydantic AI) owns its google.genai client: still open after collection."""
    import gc

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-never-used")  # passed only when the shell had a key
    model = providers.brain_model("gemini", "gemini-3.6-flash")
    gc.collect()
    api = model.client._api_client
    assert not api._httpx_client.is_closed and not api._async_httpx_client.is_closed


def test_real_gemini_sdk_check_without_network(monkeypatch):
    """The real google.genai client, with the HTTP transport answering locally: no request leaves the
    machine. Before the fix this failed with 'the client has been closed' before reaching the transport."""
    import httpx

    sent = []

    def handle(self, request):
        sent.append(str(request.url))
        return httpx.Response(200, json={"models": [{"name": n} for n in GEMINI_ALL]}, request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    assert providers.check_gemini("g-key", providers.DEFAULTS["gemini"]) is None
    assert len(sent) == 1 and "models" in sent[0]
    why = providers.check_gemini("g-key", {"second_look": "gemini-4-hydrogn"})
    assert why.startswith("model not available to this key: gemini-4-hydrogn (second look)")
    assert "did you mean gemini-4-hydrogen?" in why


def test_real_anthropic_sdk_check_without_network(monkeypatch):
    """The same with the real anthropic client (it sends through httpx2)."""
    import httpx2

    sent = []

    def handle(self, request):
        sent.append(str(request.url))
        return httpx2.Response(200, json={"data": [{"id": n, "type": "model", "display_name": n,
                                                   "created_at": "2026-01-01T00:00:00Z"} for n in CLAUDE_ALL],
                                         "has_more": False, "first_id": CLAUDE_ALL[0], "last_id": CLAUDE_ALL[-1]},
                              request=request)

    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", handle)
    assert providers.check_anthropic("sk-key", providers.DEFAULTS["claude"]) is None
    assert len(sent) == 1 and "/v1/models" in sent[0]


# --- every chosen model must be listed for the key -------------------------------------------------
def test_missing_model_names_the_role_and_a_close_name():
    why = providers.missing_models({"triage": "gemini-3.6-flash", "second_look": "gemini-4-hydrogn"},
                                   {"gemini-3.6-flash", "gemini-4-hydrogen"})
    assert why == ("model not available to this key: gemini-4-hydrogn (second look), did you mean "
                   "gemini-4-hydrogen? (2 models listed). Check the name or choose another with "
                   "--second-look-model.")
    assert providers.missing_models({"triage": "claude-haiku-5-5"}, {"claude-haiku-5-5-20261001"}) is None
    assert providers.missing_models(providers.DEFAULTS["gemini"], {n[7:] for n in GEMINI_ALL}) is None


def test_forced_provider_with_a_missing_model_stops_with_a_clear_message(monkeypatch):
    from google import genai

    Client, _ = closing_client(["models/gemini-3.6-flash"])  # no gemini-4-hydrogen for this key
    monkeypatch.setattr(genai, "Client", Client)
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    with pytest.raises(providers.ProviderError) as err:
        providers.choose(providers.resolve({"provider": "gemini"}, env={}))
    msg = str(err.value)
    assert msg.startswith("--provider gemini: the key works but a chosen model is missing")
    assert "gemini-4-hydrogen (second look)" in msg and "Nothing was processed" in msg


def test_auto_falls_back_when_a_claude_model_is_missing(monkeypatch):
    import anthropic
    from google import genai

    Claude, _ = closing_client(["claude-haiku-5-5"])  # no claude-sonnet-5-5 for this key
    Gemini, _ = closing_client(GEMINI_ALL)
    monkeypatch.setattr(anthropic, "Anthropic", Claude)
    monkeypatch.setattr(genai, "Client", Gemini)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-key")
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    c = providers.choose(providers.resolve({}, env={}))
    assert c.provider == "gemini"
    assert c.key_check["claude"].startswith("model not available to this key: claude-sonnet-5-5 (second look)")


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


def test_finished_agent_without_a_clip_gets_the_default_clip(tools):
    """G509 rehearsal on Gemini (5 December): the agent escalated without cutting a clip, and the card said
    "evidence clip missing". A finished verdict without evidence now gets the default clip too."""
    triage = AgentTriage(checker_factory=lambda kind, tag: FakeChecker())
    with triage.agent.override(model=verdict_model()):
        final = triage(CANDIDATE, tools, [])
    assert final["verdict"] == "escalate" and final["reason"].startswith("A person on the dock")
    [clip] = final["evidence"]
    assert Path(clip).is_file() and Path(clip).name == "CAM-B_20260110-020000_020014.mp4"
    assert tools.trace == []  # the agent's trace is unchanged


def test_agent_clip_is_kept_as_it_is(tools):
    """When the agent cut its own clip, that clip is the evidence: no default clip is added."""
    def fn(messages, info: AgentInfo) -> ModelResponse:
        if sum(1 for m in messages if isinstance(m, ModelResponse)) == 0:
            return ModelResponse(parts=[ToolCallPart("get_clip", {"camera_id": "CAM-B", "start": "02:00:05",
                                                                  "end": "02:00:14"})])
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,
                                                 {"verdict": "escalate", "priority": "high", "reason": "Seen."})])
    triage = AgentTriage(checker_factory=lambda kind, tag: FakeChecker())
    with triage.agent.override(model=FunctionModel(fn)):
        final = triage(CANDIDATE, tools, [])
    [clip] = final["evidence"]
    assert Path(clip).name == "CAM-B_20260110-020005_020014.mp4"  # the agent's window, not the default one


def test_routes_add_the_default_clip_to_a_finished_triage_without_one(site_dir, tmp_path):
    """Any triage (not only AgentTriage) that finishes without evidence: the stored card has a clip."""
    from cctv_playground import routes
    from cctv_playground.alerts import AlertStore

    site = load_site(site_dir / "site" / "index.json")
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.start + timedelta(seconds=14))
    recorder, context = Recorder(site, clock, tmp_path / "clips"), SiteContext(site, clock)
    store = AlertStore(tmp_path / "store")

    def finished_without_clip(*a):
        return {"verdict": "escalate", "priority": "high", "reason": "Seen.", "evidence": [], "linked_to": None}

    for route, kind in (("agent_first", "after_hours_activity"), ("shown_first", "person_down")):
        item = {**CANDIDATE, "candidate_id": f"CAM-B-{route}", "route": route, "kind": kind}
        out = routes.handle(item, store, finished_without_clip, lambda: AgentTools(recorder, context), clock.now)
        alert = next(a for a in store.all() if a["id"] == out["alert_id"])
        assert len(alert["evidence"]) == 1 and Path(alert["evidence"][0]).is_file(), route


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


# --- scripts/check_provider.py: the free check Christian runs with his own key ----------------------
def _check_provider_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("check_provider", ROOT / "scripts" / "check_provider.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_check_provider_ready_and_not_ready(monkeypatch):
    from google import genai

    mod = _check_provider_module()
    monkeypatch.setattr(providers, "load_keys", lambda: None)
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")

    Client, conns = closing_client(GEMINI_ALL)
    monkeypatch.setattr(genai, "Client", Client)
    lines: list[str] = []
    assert mod.main(["--provider", "gemini"], out=lines.append) == 0
    text = "\n".join(lines)
    assert "[ ok ] key accepted (3 models listed)" in text and "second look  gemini-4-hydrogen" in text
    assert lines[-1].startswith("READY. Models: provider gemini") and all(c.closed for c in conns)
    assert "g-key" not in text  # the key is never printed

    Client, _ = closing_client(["models/gemini-3.6-flash"])
    monkeypatch.setattr(genai, "Client", Client)
    lines = []
    assert mod.main(["--provider", "gemini"], out=lines.append) == 1
    text = "\n".join(lines)
    assert "[FAIL] second look  gemini-4-hydrogen" in text and lines[-1].startswith("NOT READY")


def test_check_provider_auto_reports_both_and_names_the_one_used(monkeypatch):
    import anthropic
    from google import genai

    mod = _check_provider_module()
    monkeypatch.setattr(providers, "load_keys", lambda: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: pytest.fail("no key: no client"))
    Client, _ = closing_client(GEMINI_ALL)
    monkeypatch.setattr(genai, "Client", Client)
    lines: list[str] = []
    assert mod.main([], out=lines.append) == 0
    text = "\n".join(lines)
    assert "[FAIL] key: ANTHROPIC_API_KEY is not set" in text
    assert lines[-1].startswith("READY. Models: provider gemini")


def test_review_o_opens_the_default_clip(site_dir, tmp_path, monkeypatch, capsys):
    """review.py [o] on a card whose agent finished without a clip opens the default clip kept in the run."""
    import review
    from agentlab import audit
    from cctv_playground import routes
    from cctv_playground.alerts import AlertStore

    site = load_site(site_dir / "site" / "index.json")
    clock = ReplayClock(site.start, site.end)
    clock.jump(site.start + timedelta(seconds=14))
    recorder, context = Recorder(site, clock, tmp_path / "work"), SiteContext(site, clock)
    run_dir = tmp_path / "run"
    store = AlertStore(run_dir)

    def keep(cid, verdict):
        return {**verdict, "evidence": audit.keep_evidence(run_dir, cid, verdict["evidence"])}

    def finished_without_clip(*a):
        return {"verdict": "escalate", "priority": "high", "reason": "Seen.", "evidence": [], "linked_to": None}

    item = {**CANDIDATE, "route": "agent_first", "kind": "after_hours_activity"}
    out = routes.handle(item, store, finished_without_clip, lambda: AgentTools(recorder, context), clock.now,
                        keep=keep)
    alert = next(a for a in store.all() if a["id"] == out["alert_id"])
    assert alert["evidence"] == ["evidence/CAM-B-1/CAM-B_20260110-020000_020014.mp4"]

    opened = []
    monkeypatch.setattr(review.subprocess, "Popen", lambda cmd, **kw: opened.append(cmd))
    review.open_clip(run_dir, alert)
    assert opened and Path(opened[0][1]) == run_dir / alert["evidence"][0] and Path(opened[0][1]).is_file()
    assert "evidence clip missing" not in capsys.readouterr().out


def test_card_rows_name_the_provider(tools):
    """The card row of run_log.jsonl (not only its follow-ups) carries the agent's provider and models."""
    from agentlab import run_log

    alert = {"id": "A-001", "verdict": "escalate", "priority": "high", "reason": "r", "trace": [], "evidence": [],
             "route": "agent_first", "title": "Person in a closed zone",
             "candidate": {"candidate_id": "C-1", "camera_id": "G509", "kind": "after_hours_person",
                           "detected_at": "2026-01-10T02:00:14", "first_seen": "2026-01-10T02:00:12"}}
    stats = {"C-1": {"seconds": 6, "cost_usd": 0.008, "provider": "gemini", "models_used": ["gemini-3.6-flash"]}}
    [row] = run_log.card_rows([alert], stats)
    assert (row["agent_provider"], row["agent_models"], row["agent_budget_stop"]) == \
        ("gemini", ["gemini-3.6-flash"], False)
    [row] = run_log.card_rows([alert], None)
    assert "agent_provider" not in row
