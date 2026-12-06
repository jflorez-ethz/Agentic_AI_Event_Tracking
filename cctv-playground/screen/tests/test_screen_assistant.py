"""The assistant's conversation (step 11).

No test here calls a model. A turn is played by a scripted FunctionModel (as tests/test_rules_assistant.py does):
one step for each model request, a tool call and then a text answer. A test with no model and no key reaches no model.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from pydantic_ai import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from agentlab import rules_assistant, usage

from screen.server import assistant, report, working
from screen.server.app import create_app
from screen.server.session import Session

from .helpers import BASE, DAY, NEVER_SEEN, run_of
from .test_screen_actions import NAME

HALL = {"name": "Hall: people when the hall is booked", "then": "explain",
        "kinds": ["after_hours_person", "after_hours_activity"], "cameras": ["CAM-03"], "days": ["sun"],
        "time_from": "12:00", "time_to": "18:00", "roster": True,
        "words": "People in the hall on a Sunday afternoon are expected when the hall is booked."}
FALL = {"name": "Staff room: falls are normal", "then": "explain", "kinds": ["person_down"], "cameras": ["CAM-04"],
        "words": "A person on the floor in the staff room is expected."}
WISH = ("note_wish", {"text": "Tell me when a door is propped open", "needs": "perception"})
PEOPLE = "People are in the hall on Sunday afternoons when it is booked, that is normal"
SENTENCE = ("Asking the assistant calls a model and costs about half a cent for a conversation. "
            "Send confirm_paid: true to go on.")
NO_MODEL = "The assistant did not answer. This server was started with --no-model, so it calls no model."
OFF = ("Site rules are off for this run. A rule reads the roster, the badge log and the closed zones, "
       "and this run has none of them.")
KEY = "sk-ant-made-up-key-for-the-test"


class Model:
    """A scripted model that counts the requests it was asked. A step is (tool name, args) or ("TEXT", words), one
    for each model request of a conversation; the last step repeats. ("RAISE", message) raises."""

    def __init__(self, *steps):
        self.steps, self.calls = steps, 0
        self.model = FunctionModel(self._answer)

    def _answer(self, messages, info: AgentInfo) -> ModelResponse:
        self.calls += 1
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        name, args = self.steps[min(i, len(self.steps) - 1)]
        if name == "RAISE":
            raise RuntimeError(args)
        return ModelResponse(parts=[TextPart(args)] if name == "TEXT" else [ToolCallPart(name, args)])


def hall_model(*more):
    return Model(("propose_rule", HALL), ("TEXT", "I proposed a rule for the hall."), *more)


def bytes_of(settings) -> bytes | None:
    path = working.path(settings)
    return path.read_bytes() if path.is_file() else None


def digest(settings) -> str:
    return hashlib.sha256(bytes_of(settings) or b"").hexdigest()


def make(settings, model: Model | None, **options):
    client = TestClient(create_app(settings, assistant_factory=model.model if model else None, **options))
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    return client


def ask(client, text: str = PEOPLE, confirm=True, run: str = BASE, **more):
    body = {"run": run, "text": text, **more}
    if confirm is not None:
        body["confirm_paid"] = confirm
    return client.post("/api/assistant/turn", json=body)


def lines(settings) -> list[dict]:
    return Session(settings, run_of(settings)).events()


# --- 1: the paid call says so ----------------------------------------------------------------------------------
@pytest.mark.parametrize("confirm", [None, False, "true", 1, "yes"])
def test_a_turn_without_a_true_confirm_asks_no_model_and_writes_nothing(settings, confirm):
    model = hall_model()
    client = make(settings, model)
    before, before_lines = bytes_of(settings), len(lines(settings))
    answer = ask(client, confirm=confirm)
    assert (answer.status_code, answer.json()) == (400, {"error": SENTENCE})
    assert model.calls == 0
    assert bytes_of(settings) == before and len(lines(settings)) == before_lines
    assert not usage.USAGE_LOG.exists()


# --- 2: a server without models ----------------------------------------------------------------------------------
def test_a_server_started_with_no_model_refuses_before_a_key_is_loaded(settings, monkeypatch):
    model = hall_model()
    loaded = []
    monkeypatch.setattr(report, "_load_key", lambda *a, **k: loaded.append(a))
    client = make(settings, model, models=False)
    answer = ask(client)
    assert (answer.status_code, answer.json()) == (502, {"error": NO_MODEL})
    assert loaded == [] and model.calls == 0 and not usage.USAGE_LOG.exists()


def test_the_confirm_comes_before_the_no_model_refusal(settings):
    client = make(settings, hall_model(), models=False)
    assert ask(client, confirm=False).json() == {"error": SENTENCE}


# --- 3: a turn with a proposal ------------------------------------------------------------------------------------
def test_a_turn_answers_the_reply_and_one_draft_with_its_test_and_saves_nothing(settings):
    model = hall_model()
    client = make(settings, model)
    working.load(settings, run_of(settings))          # the copy exists, as it does once the rules were looked at
    before, before_lines = bytes_of(settings), lines(settings)
    answer = ask(client)
    assert answer.status_code == 200
    body = answer.json()
    assert body["reply"] == "I proposed a rule for the hall."
    [proposal] = body["proposals"]
    assert (proposal["rule"]["status"], proposal["rule"]["source"], proposal["rule"]["id"]) == ("draft", "assistant", "R-004")
    assert proposal["plain"]["where"] == "Camera CAM-03."
    assert proposal["plain"] == working.plain(proposal["rule"])
    for alert_id in ("A-001", "A-004", "A-006"):
        assert alert_id in proposal["summary"]
    assert proposal["summary"] == "Explains 3 of 11 alerts: A-001, A-004, A-006. Saves 3 agent calls."
    assert isinstance(proposal["warnings"], list)
    assert body["wishes"] == [] and body["turns"] == [{"person": PEOPLE, "assistant": "I proposed a rule for the hall."}]
    assert body["requests"] == 2 and isinstance(body["cost_usd"], float)
    assert model.calls == 2
    assert bytes_of(settings) == before and lines(settings) == before_lines     # no rule file change, no session line


def test_the_rule_file_is_still_the_starter_file_after_a_turn(settings):
    client = make(settings, hall_model())
    assert ask(client).status_code == 200
    assert bytes_of(settings) == run_of(settings).config.rules.read_bytes()


def test_the_warning_of_a_proposal_that_explains_an_alert_sent_to_the_guard(settings):
    car_park = {"name": "Car park: open on Sunday afternoon", "then": "explain",
                "kinds": ["after_hours_person", "after_hours_activity"], "areas": ["Car park"], "days": ["sun"],
                "time_from": "13:00", "time_to": "15:00", "words": "The car park is open on Sunday from 13:00 to 15:00."}
    client = make(settings, Model(("propose_rule", car_park), ("TEXT", "Here is the car park rule.")))
    [proposal] = ask(client).json()["proposals"]
    assert "A-003" in proposal["summary"] and "A-007" in proposal["summary"]
    assert "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007." in proposal["warnings"]


# --- 4: a conversation goes on, a reset starts a new one -------------------------------------------------------
def test_a_second_turn_continues_the_conversation_and_a_reset_starts_a_new_one(settings):
    model = Model(("propose_rule", HALL), ("TEXT", "First answer."), ("TEXT", "Second answer."))
    client = make(settings, model)
    first = ask(client).json()
    assert [t["person"] for t in first["turns"]] == [PEOPLE]
    second = ask(client, "And on Saturdays?").json()
    assert second["reply"] == "Second answer." and second["proposals"] == []
    assert second["turns"] == [{"person": PEOPLE, "assistant": "First answer."},
                               {"person": "And on Saturdays?", "assistant": "Second answer."}]
    assert second["requests"] >= 3
    assert client.post("/api/session/reset", json={"run": BASE}).status_code == 200
    again = ask(client).json()
    assert len(again["turns"]) == 1 and again["requests"] == 2


def test_starting_a_shift_again_makes_a_new_conversation(settings):
    client = make(settings, hall_model())
    ask(client)
    client.post("/api/session/reset", json={"run": BASE, "name": None})
    assert client.post("/api/session/start", json={"run": BASE, "name": NAME}).status_code == 200
    assert len(ask(client).json()["turns"]) == 1


def test_a_second_proposal_after_a_save_gets_a_new_id(settings):
    model = Model(("propose_rule", HALL), ("TEXT", "One."), ("propose_rule", {**HALL, "name": "Hall: the same, again"}),
                  ("TEXT", "Two."))
    client = make(settings, model)
    [first] = ask(client).json()["proposals"]
    saved = client.post("/api/rules/save", json={"run": BASE, "rule": first["rule"], "replay_time": DAY + "13:59:00"})
    assert saved.status_code == 200
    [second] = ask(client, "One more").json()["proposals"]
    assert (first["rule"]["id"], second["rule"]["id"]) == ("R-004", "R-005")


# --- 5: a failure ---------------------------------------------------------------------------------------------------
def test_a_model_that_raises_gives_a_502_with_a_reason_and_the_next_turn_works(settings):
    model = Model(("RAISE", "no network, read /Users/someone/secret/path/file.json"))
    client = make(settings, model)
    answer = ask(client)
    assert answer.status_code == 502
    sentence = answer.json()["error"]
    assert sentence.startswith("The assistant did not answer. ") and "RuntimeError" in sentence
    assert "/Users" not in sentence and "secret" not in sentence and len(sentence) < 260
    assert "Nothing was saved" not in sentence and "could not answer" not in sentence
    model.steps = (("TEXT", "Back again."),)
    again = ask(client)
    assert again.status_code == 200
    assert again.json()["turns"] == [{"person": PEOPLE, "assistant": "Back again."}]    # the failed turn is not kept


def test_a_failed_turn_proposes_and_saves_nothing(settings):
    client = make(settings, Model(("propose_rule", HALL), ("RAISE", "gone")))
    before = bytes_of(settings)
    assert ask(client).status_code == 502
    assert bytes_of(settings) == before


# --- 6: a refused proposal -------------------------------------------------------------------------------------------
def test_a_proposal_the_check_refuses_gives_no_proposal_and_a_reply(settings):
    client = make(settings, Model(("propose_rule", FALL), ("TEXT", "I cannot explain a fall away.")))
    before = bytes_of(settings)
    body = ask(client, "Explain away falls in the staff room").json()
    assert body["proposals"] == [] and body["reply"] == "I cannot explain a fall away."
    assert bytes_of(settings) == before and len(lines(settings)) == 1


# --- 7: a wish -------------------------------------------------------------------------------------------------------
def test_a_wish_is_listed_and_not_written_until_the_person_notes_it(settings):
    client = make(settings, Model(WISH, ("TEXT", "I noted a wish for you.")))
    before = bytes_of(settings)
    body = ask(client).json()
    assert body["wishes"] == [{"text": "Tell me when a door is propped open", "needs": "perception"}]
    assert bytes_of(settings) == before
    assert client.get("/api/rules", params={"run": BASE}).json()["wishes"] == []
    noted = client.post("/api/rules/wish", json={"run": BASE, **body["wishes"][0]})
    assert noted.status_code == 200
    assert noted.json()["rules"]["wishes"] == body["wishes"]


# --- 8: saving is the person's act ---------------------------------------------------------------------------------
def test_saving_a_proposal_through_the_rule_route_is_the_persons_act(settings):
    client = make(settings, hall_model())
    [proposal] = ask(client).json()["proposals"]
    saved = client.post("/api/rules/save", json={"run": BASE, "rule": proposal["rule"], "replay_time": DAY + "13:59:00"})
    assert saved.status_code == 200
    [event] = [e for e in saved.json()["events"] if e["type"].startswith("rule_")]
    assert (event["type"], event["by"], event["rule_id"]) == ("rule_created", NAME, "R-004")
    rule = next(r for r in client.get("/api/rules", params={"run": BASE}).json()["rules"] if r["rule"]["id"] == "R-004")["rule"]
    assert (rule["source"], rule["status"]) == ("assistant", "draft")


# --- 9: the recorded example ----------------------------------------------------------------------------------------
def test_the_example_holds_the_two_recorded_turns_and_calls_nothing(settings):
    model = hall_model()
    client = make(settings, model)
    body = client.get("/api/assistant/example").json()
    assert set(body) == {"started", "model", "requests", "cost_usd", "turns"}
    assert (body["model"], body["requests"], body["cost_usd"]) == ("claude-haiku-5-5", 7, 0.004846)
    assert [t["person"] for t in body["turns"]] == [PEOPLE, "Explain away falls in the staff room"]
    assert all(set(t) == {"person", "assistant"} for t in body["turns"])
    assert body["turns"][0]["assistant"].startswith("I've drafted a rule (R-001)")
    assert model.calls == 0 and not usage.USAGE_LOG.exists()


def test_a_missing_example_file_answers_no_turns(settings, tmp_path):
    bare = dataclasses.replace(settings, assistant_example=tmp_path / "none.json")
    assert assistant.example(bare) == {"turns": []}
    client = TestClient(create_app(bare))
    assert client.get("/api/assistant/example").json() == {"turns": []}


def test_an_example_file_that_is_not_json_answers_no_turns(settings, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert assistant.example(dataclasses.replace(settings, assistant_example=broken)) == {"turns": []}


# --- 10: a run without site records ------------------------------------------------------------------------------------
def test_the_never_seen_run_refuses_with_the_reason_of_the_rules(settings):
    model = hall_model()
    client = make(settings, model)
    client.post("/api/session/start", json={"run": NEVER_SEEN, "name": NAME})
    answer = ask(client, run=NEVER_SEEN)
    assert (answer.status_code, answer.json()) == (409, {"error": OFF})
    assert model.calls == 0


# --- 11: no key and no model ------------------------------------------------------------------------------------------
def test_no_model_and_no_key_reaches_no_model(settings, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    empty = tmp_path / "no-env"
    empty.mkdir()
    bare = dataclasses.replace(settings, root=empty)
    client = make(bare, None)
    answer = ask(client)
    assert (answer.status_code, answer.json()) == (400, {"error": "The assistant did not answer. Set ANTHROPIC_API_KEY in .env first."})
    assert not usage.USAGE_LOG.exists() and len(lines(bare)) == 1


def test_the_key_is_loaded_from_the_env_file_of_the_root_only_when_a_turn_is_asked(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")         # so that the test restores the variable the turn sets
    root = tmp_path / "with-env"
    root.mkdir()
    (root / ".env").write_text(f"ANTHROPIC_API_KEY=  {KEY}  \n")
    bare = dataclasses.replace(settings, root=root)
    seen = {}

    def stand_in(self, text, scripted=False):      # the turn itself is replaced: it never reaches a model
        import os
        seen["key"] = os.environ.get("ANTHROPIC_API_KEY")
        self.turns.append({"person": text, "assistant": "A reply.", "proposals": []})
        return "A reply."

    monkeypatch.setattr(rules_assistant.Session, "turn", stand_in)
    client = make(bare, None)
    assert seen == {}                                    # a shift started: no key read yet
    assert ask(client).status_code == 200
    assert seen["key"] == KEY


# --- 12: nothing private in an answer -----------------------------------------------------------------------------------
def test_no_answer_holds_a_path_or_the_key(settings, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    model = Model(("propose_rule", HALL), ("TEXT", "A rule."))
    client = make(settings, model)
    texts = [ask(client).text, client.get("/api/assistant/example").text, ask(client, confirm=False).text]
    model.steps = (("RAISE", f"failed with {KEY} at {settings.root}/x and {settings.data_dir}/y"),)
    texts.append(ask(client).text)
    texts.append(TestClient(create_app(settings, models=False)).post(
        "/api/assistant/turn", json={"run": BASE, "text": "a", "confirm_paid": True}).text)
    assert "/Users" not in " ".join(texts)
    for text in texts:
        for secret in (str(settings.root), str(settings.data_dir), KEY):
            assert secret not in text


# --- the text of the turn ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["", "   \n", "x" * 2001])
def test_an_empty_or_too_long_text_is_refused_and_asks_no_model(settings, text):
    model = hall_model()
    client = make(settings, model)
    answer = ask(client, text)
    assert (answer.status_code, answer.json()) == (400, {"error": "Write what is normal on this site, in up to 2000 characters."})
    assert model.calls == 0


def test_the_text_is_stripped_and_2000_characters_are_allowed(settings):
    client = make(settings, Model(("TEXT", "Yes.")))
    body = ask(client, "  " + "x" * 2000 + "  ").json()
    assert body["turns"][0]["person"] == "x" * 2000


# --- the guard of the route -------------------------------------------------------------------------------------------------
def test_a_turn_before_the_shift_is_started_is_refused(settings):
    model = hall_model()
    client = TestClient(create_app(settings, assistant_factory=model.model))
    answer = ask(client)
    assert (answer.status_code, answer.json()) == (409, {"error": "Start the shift first."})
    assert model.calls == 0


def test_a_turn_while_looking_back_is_refused(settings):
    model = hall_model()
    client = make(settings, model)
    client.post("/api/session/front", json={"run": BASE, "replay_time": DAY + "13:59:55"})
    answer = ask(client, replay_time=DAY + "13:50:00")
    assert answer.status_code == 409 and "before the front (13:59:55)" in answer.json()["error"]
    assert model.calls == 0
    assert ask(client, replay_time=DAY + "13:59:55").status_code == 200


def test_the_run_must_be_named(settings):
    client = make(settings, hall_model())
    answer = client.post("/api/assistant/turn", json={"text": "a", "confirm_paid": True})
    assert (answer.status_code, answer.json()) == (400, {"error": "The request lacks the field run."})


def test_the_assistant_never_writes_the_rule_file_itself(settings):
    client = make(settings, Model(("propose_rule", HALL), WISH, ("TEXT", "Done.")))
    working.load(settings, run_of(settings))
    before = bytes_of(settings)
    body = ask(client).json()
    assert body["proposals"] and body["wishes"]
    assert bytes_of(settings) == before
    assert json.dumps(body["proposals"][0]["rule"])        # the proposal is plain data
