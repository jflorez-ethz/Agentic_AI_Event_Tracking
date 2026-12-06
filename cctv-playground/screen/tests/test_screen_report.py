"""The report of a card: its facts, the optional draft and the final text (step 6).

No test here calls a model. The draft is written by a fake writer (a FunctionModel, as in
tests/test_report_writer.py), and a test with no writer has no key, so no model is reached.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from pydantic_ai import ModelResponse
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.models.function import FunctionModel

from agentlab import audit, report_writer

from screen.server import report
from screen.server.app import create_app
from screen.server.errors import Refused

from .helpers import BASE, DAY, NEVER_SEEN, rule, run_of
from .test_screen_actions import NAME, SENT, session_at
from screen.server.session import Session

DRAFT = {
    "title": "Unattended bag in the waiting area",
    "summary": "A person left a black bag by the bench at 13:58:59. The guard was asked to check it.",
    "timeline": [{"time": "13:58:50", "what": "The camera first saw it."}],
    "context_checked": ["A second look at the clip, 13:58:45 to 13:59:15."],
    "open_points": ["Whose bag it is."],
}
SENTENCE = "Drafting the report calls a model and costs about 1 cent. Send confirm_paid: true to go on."
KEY = "sk-ant-made-up-key-for-the-test"


class Fake:
    """A report writer whose model returns a fixed draft, and counts its calls."""

    def __init__(self, draft: dict | None = None, error: Exception | None = None):
        self.calls, self.draft, self.error = 0, draft or DRAFT, error
        self.writer = report_writer.build_writer(FunctionModel(self._model))

    def _model(self, messages, info):
        self.calls += 1
        if self.error:
            raise self.error
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, self.draft)])

    def run_sync(self, *args, **kwargs):
        return self.writer.run_sync(*args, **kwargs)


def tree(folder) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def view(settings) -> Session:
    """The session of the app, as a reader: it starts nothing."""
    return Session(settings, run_of(settings))


def kinds(session) -> list[str]:
    return [e["type"] for e in session.events()]


@pytest.fixture
def api(settings):
    """(client, fake writer) on a started session with the front at 14:00:40."""
    fake = Fake()
    client = TestClient(create_app(settings, report_writer=fake))
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    assert client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "14:00:40"}).status_code == 200
    return client, fake


def ask(client, confirm=True, card="A-009"):
    body = {"run": BASE} if confirm is None else {"run": BASE, "confirm_paid": confirm}
    return client.post(f"/api/cards/{card}/report-draft", json=body)


def close(client, what="real", reason=SENT, at="14:00:41", card="A-009"):
    return client.post(f"/api/cards/{card}/close", json={"run": BASE, "what": what, "reason": reason, "note": "",
                                                         "replay_time": DAY + at})


# --- 1 to 4: the facts ------------------------------------------------------------------------------------
def test_the_facts_of_a_sent_object_alert_are_laid_out_as_the_template(settings):
    s = session_at(settings, "14:00:40")
    assert report.facts(s, "A-009") == {
        "card": "A-009", "title": "Incident report A-009: Unattended object",
        "fields": [["Incident id", "CAM-05-hint-0053"], ["Site", "Demo site (real clips)"],
                   ["Camera and zone", "CAM-05, Waiting area"], ["Event type", "Unattended object"],
                   ["First seen (site time)", "13:58:50"], ["Priority", "Medium"],
                   ["Agent verdict", "Sent to the guard"], ["Decision", None], ["Guard's note", None]],
        "timeline": [["13:58:50", "Camera first saw it."], ["13:59:30", "Sent to the agent."],
                     ["13:59:42", "Shown to the guard."]],
        "context_checked": ["Second look at the clip, 13:58:45 to 13:59:15."],
        "action": None, "draft": None, "reviewed_by": NAME}


def field(facts: dict, name: str):
    return dict(facts["fields"])[name]


def test_after_an_acknowledge_and_a_close_the_facts_hold_the_decision_and_the_action(settings):
    from screen.server import actions
    s = session_at(settings, "14:00:40")
    s.append("acknowledged", DAY + "14:00:40", card="A-009")
    actions.close_card(s, "A-009", "real", SENT, "", DAY + "14:00:41")
    facts = report.facts(s, "A-009")
    assert field(facts, "Decision") == f"A real incident, closed by {NAME}"
    assert facts["timeline"][-2:] == [["14:00:40", f"Acknowledged by {NAME}."],
                                      ["14:00:41", f"Closed by {NAME}: {SENT}."]]
    assert facts["action"] == "A guard checks the object in Waiting area in person. It is not moved before it is checked."


def test_a_false_alarm_in_words(settings):
    from screen.server import actions
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-002", "false_alarm", "Camera mistake", "A shadow.", DAY + "13:59:55")
    facts = report.facts(s, "A-002")
    assert field(facts, "Decision") == f"A false alarm, closed by {NAME}"
    assert facts["timeline"][-1] == ["13:59:55", f"Closed by {NAME}: Camera mistake (A shadow)."]


def test_the_guards_note_follows_the_decision_and_is_empty_until_the_close(settings):
    from screen.server import actions
    s = session_at(settings, "14:00:40")
    facts = report.facts(s, "A-009")
    names = [name for name, _ in facts["fields"]]
    assert names[names.index("Decision") + 1] == "Guard's note"
    assert field(facts, "Guard's note") is None
    s.append("acknowledged", DAY + "14:00:40", card="A-009")
    assert field(report.facts(s, "A-009"), "Guard's note") is None          # acknowledged is not closed


def test_the_guards_note_is_shown_after_a_close_with_a_note(settings):
    from screen.server import actions
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-002", "false_alarm", "Other, see the note", "A cleaner's bag.", DAY + "13:59:55")
    assert field(report.facts(s, "A-002"), "Guard's note") == "A cleaner's bag."


def test_the_guards_note_says_no_note_after_a_close_without_one(settings):
    from screen.server import actions
    s = session_at(settings, "14:00:40")
    s.append("acknowledged", DAY + "14:00:40", card="A-009")
    actions.close_card(s, "A-009", "real", SENT, "", DAY + "14:00:41")
    assert field(report.facts(s, "A-009"), "Guard's note") == "No note."


def test_the_guards_note_says_no_note_after_confirm_and_close(settings):
    from screen.server import actions
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:59:56")
    assert field(report.facts(s, "A-001"), "Guard's note") == "No note."


def test_a_confirmed_explanation_in_words(settings):
    from screen.server import actions
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-001", "confirm", "", "", DAY + "13:59:56")
    assert field(report.facts(s, "A-001"), "Decision") == f"Explanation confirmed by {NAME}"


def test_not_right_in_words(settings):
    from screen.server import actions
    s = session_at(settings, "13:59:55")
    actions.close_card(s, "A-001", "not_right", "Nobody booked the hall", "", DAY + "13:59:55")
    facts = report.facts(s, "A-001")
    assert field(facts, "Decision") == f"Not right, treated as an alert by {NAME}"
    assert facts["timeline"][-1] == ["13:59:55", f"Not right: treated as an alert by {NAME}. Reason: Nobody booked the hall."]


def test_context_checked_lists_what_was_read(settings):
    s = session_at(settings, "13:59:55")
    assert report.facts(s, "A-002")["context_checked"] == [
        "Nobody is listed for the Drop-off loop at 13:51:10.",
        "Main gate: no badge from 13:41:10 to 13:51:23.",
        "The agent asked the clip, 13:50:50 to 13:51:23."]
    assert report.facts(s, "A-010")["context_checked"] == ["Nothing was checked before the alert was shown."]


def test_the_timeline_of_a_checked_alert_has_the_agents_result(settings):
    s = session_at(settings, "13:59:55")
    assert report.facts(s, "A-002")["timeline"] == [
        ["13:51:10", "Camera first saw it."], ["13:51:23", "Shown to the guard."],
        ["13:51:40", "The agent's result came in."]]


def test_a_rule_that_explains_an_alert_is_named_in_the_agent_verdict(settings):
    s = session_at(settings, "13:59:55", rules=[rule(run_of(settings))])
    assert field(report.facts(s, "A-003"), "Agent verdict") == "Explained by rule R-004"
    assert field(report.facts(s, "A-001"), "Agent verdict") == "Explained by rule R-001"


def test_without_the_rule_the_alert_was_sent_to_the_guard(settings):
    s = session_at(settings, "13:59:55")
    assert field(report.facts(s, "A-003"), "Agent verdict") == "Sent to the guard"


def test_the_facts_refuse_an_unknown_card_and_a_session_not_started(settings):
    s = session_at(settings, "14:00:40")
    with pytest.raises(Refused) as err:
        report.facts(s, "A-099")
    assert (err.value.sentence, err.value.status) == ("There is no card A-099 in this run.", 404)
    with pytest.raises(Refused) as err:
        report.facts(Session(settings, run_of(settings, NEVER_SEEN)), "A-009")
    assert (err.value.sentence, err.value.status) == ("Start the shift first.", 409)


def test_the_facts_route(api):
    client, fake = api
    body = client.get("/api/cards/A-009/report-facts", params={"run": BASE}).json()
    assert body["title"] == "Incident report A-009: Unattended object" and body["draft"] is None
    answer = client.get("/api/cards/A-099/report-facts", params={"run": BASE})
    assert (answer.status_code, answer.json()) == (404, {"error": "There is no card A-099 in this run."})
    assert fake.calls == 0


# --- 5: the draft is paid, and says so -----------------------------------------------------------------------
@pytest.mark.parametrize("confirm", [None, False, "true", 1, "yes"])
def test_a_draft_without_a_true_confirm_calls_nothing_and_writes_nothing(api, settings, confirm):
    client, fake = api
    session = view(settings)
    lines, before = len(session.events()), tree(session.folder)
    answer = ask(client, confirm)
    assert (answer.status_code, answer.json()) == (400, {"error": SENTENCE})
    assert fake.calls == 0
    assert len(session.events()) == lines and tree(session.folder) == before
    assert not (session.folder / "drafts").exists()


# --- 6, 7: the draft with a fake writer -----------------------------------------------------------------------
def test_a_confirmed_draft_is_stored_logged_and_answered(api, settings):
    client, fake = api
    recorded = run_of(settings).config.folder
    before = tree(recorded)
    answer = ask(client)
    assert answer.status_code == 200
    body = answer.json()
    text = {k: v for k, v in body.items() if k not in ("front", "events")}
    assert text == {**DRAFT, "flags": [], "checks": "All times and cameras match the evidence."}
    assert fake.calls == 1
    s = view(settings)
    stored = json.loads((s.folder / "drafts" / "A-009.json").read_text())
    assert stored == {"draft": DRAFT, "flags": []}
    drafted = [e for e in s.events() if e["type"] == "report_drafted"]
    assert len(drafted) == 1 and (drafted[0]["card"], drafted[0]["flags"], drafted[0]["by"]) == ("A-009", 0, NAME)
    assert [e for e in audit.read(s.copy) if e["type"] == "report"][0]["alert_id"] == "A-009"
    assert len([e for e in audit.read(s.copy) if e["type"] == "report"]) == 1
    assert tree(recorded) == before
    facts = client.get("/api/cards/A-009/report-facts", params={"run": BASE}).json()
    assert facts["draft"] == text


def test_a_time_that_is_not_in_the_facts_is_flagged(api):
    client, fake = api
    fake.draft = {**DRAFT, "summary": "A person left a bag at 12:07:33."}
    body = ask(client).json()
    assert len(body["flags"]) == 1 and "12:07:33" in body["flags"][0]
    assert body["checks"] == body["flags"][0]
    drafted = [e for e in client.get("/api/session", params={"run": BASE}).json()["events"] if e["type"] == "report_drafted"]
    assert drafted[0]["flags"] == 1


# --- 8, 9: the close renders the stored draft, with no second call -------------------------------------------
def test_a_close_as_a_real_incident_answers_with_the_report(api, settings):
    client, fake = api
    ask(client)
    answer = close(client)
    assert answer.status_code == 200
    text = answer.json()["report"]
    decision_row = next(line for line in text.splitlines() if line.startswith("| Decision"))
    assert f"approve by {NAME}" in decision_row
    action = text.split("## Action taken\n", 1)[1].split("\n## ", 1)[0]
    assert "Approved, logged as a simulated dispatch" in action
    s = view(settings)
    assert (s.folder / "reports" / "A-009.md").read_text() == text
    assert fake.calls == 1


def test_a_close_with_no_draft_has_no_report_and_calls_nothing(api, settings):
    client, fake = api
    assert close(client).json()["report"] is None
    assert not (view(settings).folder / "reports").exists() and fake.calls == 0


def test_a_close_as_a_false_alarm_has_no_report(api, settings):
    client, fake = api
    ask(client)
    answer = close(client, "false_alarm", "Camera mistake")
    assert answer.status_code == 200 and answer.json()["report"] is None
    assert not (view(settings).folder / "reports").exists()
    assert fake.calls == 1


def test_final_is_none_without_a_draft(settings):
    s = session_at(settings, "14:00:40")
    assert report.final(s, "A-009") is None


# --- 10 to 12: failures ---------------------------------------------------------------------------------------
def test_a_writer_that_raises_gives_a_502_with_the_reason_and_leaves_the_facts(api, settings):
    client, fake = api
    fake.error = RuntimeError("The service did not answer: reading /Users/someone/secret/path/file.json failed")
    answer = ask(client)
    assert answer.status_code == 502
    sentence = answer.json()["error"]
    assert sentence.startswith("The report text was not drafted. ") and "RuntimeError" in sentence
    assert "/Users" not in sentence and "secret" not in sentence and len(sentence) < 260
    s = view(settings)
    assert not (s.folder / "drafts").exists() and "report_drafted" not in kinds(s)
    assert client.get("/api/cards/A-009/report-facts", params={"run": BASE}).json()["draft"] is None


def test_a_draft_for_a_card_explained_by_records_is_refused(settings):
    fake = Fake()
    client = TestClient(create_app(settings, report_writer=fake))
    client.post("/api/session/start", json={"run": BASE, "name": NAME})
    client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "13:59:55"})
    answer = ask(client, card="A-001")
    assert (answer.status_code, answer.json()) == (409, {"error": "A report is drafted only for a real incident."})
    assert fake.calls == 0


def test_a_draft_with_no_writer_and_no_key_reaches_no_model(settings, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    empty = tmp_path / "no-env"
    empty.mkdir()
    bare = dataclasses.replace(settings, root=empty)
    client = TestClient(create_app(bare))
    client.post("/api/session/start", json={"run": BASE, "name": NAME})
    client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "14:00:40"})
    answer = ask(client)
    assert (answer.status_code, answer.json()) == (400, {"error": "The report text was not drafted. Set ANTHROPIC_API_KEY in .env first."})
    s = view(bare)
    assert not (s.folder / "drafts").exists() and "report_drafted" not in kinds(s)


def test_the_key_is_read_from_the_env_file_of_the_root_only_when_a_draft_is_asked(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")     # so that the test restores the variable the draft sets
    root = tmp_path / "with-env"
    root.mkdir()
    (root / ".env").write_text(f"ANTHROPIC_API_KEY=  {KEY}  \n")
    bare = dataclasses.replace(settings, root=root)
    s = session_at(bare, "14:00:40")
    seen = {}

    fake = Fake()

    def fake_build(*args, **kwargs):
        import os
        seen["key"] = os.environ.get("ANTHROPIC_API_KEY")
        return fake

    monkeypatch.setattr(report_writer, "build_writer", fake_build)
    body = report.draft(s, "A-009")
    assert seen["key"] == KEY and body["summary"] == DRAFT["summary"]


# --- 13: nothing private leaves the server --------------------------------------------------------------------
def test_no_answer_holds_a_path_or_a_key(api, settings, monkeypatch):
    client, fake = api
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    answers = [client.get("/api/cards/A-009/report-facts", params={"run": BASE}), ask(client), ask(client, None),
               client.get("/api/cards/A-099/report-facts", params={"run": BASE})]
    fake.error = RuntimeError(f"bad key {KEY} at {settings.root}/x and {settings.data_dir}/y")
    answers.append(ask(client))
    answers.append(close(client))
    assert answers[-2].status_code == 502
    for answer in answers:
        for private in (str(settings.root), str(settings.data_dir), KEY):
            assert private not in answer.text


# --- a server started with --no-model (the browser tests use it, so that no test can reach a model) ---------------
def test_a_server_started_with_no_model_answers_a_draft_with_a_reason_and_calls_nothing(settings, monkeypatch):
    from screen.server import __main__ as server_main
    assert server_main.build_parser().parse_args(["--no-model"]).no_model is True
    assert server_main.build_parser().parse_args([]).no_model is False
    called = []
    monkeypatch.setattr(report_writer, "build_writer", lambda *a, **k: called.append("built"))
    client = TestClient(server_main.build_app(settings, no_model=True))
    client.post("/api/session/start", json={"run": BASE, "name": NAME})
    client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "14:00:40"})
    from agentlab import usage
    monkeypatch.setattr(report, "_load_key", lambda *a, **k: called.append("key"))
    monkeypatch.setattr(report_writer, "write_report", lambda *a, **k: called.append("written"))
    answer = ask(client)
    assert answer.status_code == 502
    assert answer.json() == {"error": "The report text was not drafted. This server was started with --no-model, "
                                      "so it calls no model."}
    assert called == []                              # no key was loaded, no writer built, nothing written
    assert not usage.USAGE_LOG.exists()              # and no row in the cost log
    assert client.get("/api/cards/A-009/report-facts", params={"run": BASE}).json()["draft"] is None


def test_the_draft_answer_carries_its_session_line(settings):
    """The browser adds the new line to its log without loading the session again."""
    client = TestClient(create_app(settings, report_writer=Fake()))
    client.post("/api/session/start", json={"run": BASE, "name": NAME})
    client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "14:00:40"})
    body = ask(client).json()
    assert [(e["type"], e["card"], e["by"]) for e in body["events"]] == [("report_drafted", "A-009", NAME)]
    assert body["front"] == DAY + "14:00:40"


def test_the_report_of_a_card_that_is_not_on_screen_yet_is_refused(api):
    client, fake = api                                         # the front is at 14:00:40; A-011 arrives at 14:02:33
    facts = client.get("/api/cards/A-011/report-facts", params={"run": BASE})
    assert (facts.status_code, facts.json()) == (409, {"error": "A-011 is not on the screen yet at 14:00:40."})
    draft = ask(client, card="A-011")
    assert (draft.status_code, draft.json()) == (409, {"error": "A-011 is not on the screen yet at 14:00:40."})
    assert fake.calls == 0
