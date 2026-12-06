"""The rules assistant (design 2026-12-04-site-rules, section 7), with scripted models. No API call.

A model can only propose a rule. Code checks and tests the proposal, the program shows it in plain words, and
only a person's answer saves or activates it. Labels never reach the assistant.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from pydantic_ai import ModelResponse, TextPart, ToolCallPart, ToolReturnPart, models
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.usage import RequestUsage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentlab import usage  # noqa: E402
from agentlab.rules_assistant import ASSISTANT_INSTRUCTIONS, ASSISTANT_MODEL, Session, form  # noqa: E402
from cctv_playground.site import load_site  # noqa: E402
from cctv_playground.site_rules import load_rules  # noqa: E402
from rules_helpers import DEMO_LABELS, demo_index, recorded_run  # noqa: E402

models.ALLOW_MODEL_REQUESTS = False  # a test that reaches a real model fails instead of paying

PROFILE = ROOT / "site_profile.real.yaml"
EMPTY = "# Rules of the demo site.\nversion: 1\nsite: Demo site (real clips)\nrules: []\nwishes: []\n"
HALL = {"name": "Hall: people when the hall is booked", "then": "explain", "kinds": ["after_hours_person",
        "after_hours_activity"], "cameras": ["CAM-03"], "days": ["sun"], "time_from": "12:00", "time_to": "18:00",
        "roster": True, "words": "People in the hall on a Sunday afternoon are expected when the hall is booked."}


def scripted(*steps):
    """A FunctionModel that plays one step per model request, across the turns of a conversation. A step is
    (tool name, args), or ("TEXT", words) for a reply to the person."""
    def fn(messages, info: AgentInfo) -> ModelResponse:
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        name, args = steps[min(i, len(steps) - 1)]
        return ModelResponse(parts=[TextPart(args)] if name == "TEXT" else [ToolCallPart(name, args)])
    return FunctionModel(fn)


def tool_returns(session: Session) -> list:
    return [p.content for m in session.history for p in getattr(m, "parts", []) if isinstance(p, ToolReturnPart)]


class Desk:
    """A session on the demo site with an empty rule file, a scripted person and a captured screen."""

    def __init__(self, tmp_path: Path, rules_text: str = EMPTY, answers=(), labels: bool = True):
        self.rules = tmp_path / "site_rules.yaml"
        if rules_text is not None:
            self.rules.write_text(rules_text, encoding="utf-8")
        self.printed: list[str] = []
        self.asked: list[str] = []
        answers = iter(answers)

        def ask(prompt: str) -> str:
            self.asked.append(prompt)
            try:
                return next(answers)
            except StopIteration:
                raise EOFError from None

        self.session = Session(self.rules, recorded_run(tmp_path), demo_index(tmp_path, labels=labels), PROFILE,
                               out_dir=tmp_path / "conversation", say=self.printed.append, ask=ask)

    @property
    def screen(self) -> str:
        return "\n".join(self.printed)

    def saved(self) -> list[dict]:
        return yaml.safe_load(self.rules.read_text(encoding="utf-8"))["rules"]


def test_model_and_instructions():
    assert ASSISTANT_MODEL == "anthropic:claude-haiku-5-5"
    text = " ".join(ASSISTANT_INSTRUCTIONS.lower().split())  # the prompt, without its line breaks
    for part in ("one question at a time", "never say an alert was real or false", "a fall, a fight or an unattended",
                 "gender, age, skin colour, origin, religion", "note_wish", "cannot activate"):
        assert part in text, part


def test_opening_names_the_largest_group(tmp_path):
    opening = Desk(tmp_path).session.opening()
    assert "11 alerts" in opening and "Demo site (real clips)" in opening
    for line in ("CAM-03 Hall: 3 alerts", "CAM-01 Drop-off loop: 2 alerts", "CAM-04 Staff room: 2 alerts"):
        assert line in opening, line
    assert "The largest group is 3 alerts on CAM-03 (Hall), first seen from 13:50:00 to 13:54:20" in opening
    assert "explained all 3" in opening and opening.count("?") == 1          # one question, about that group
    assert "real" not in opening.replace("(real clips)", "") and "false" not in opening


def test_tools_give_the_site_the_alerts_and_the_rules(tmp_path):
    desk = Desk(tmp_path, rules_text=(ROOT / "site_rules.real.yaml").read_text())
    model = scripted(("site_info", {}), ("recorded_alerts", {"camera_id": "CAM-03"}), ("recorded_alerts", {}),
                     ("current_rules", {}), ("TEXT", "I looked at the site."))
    with desk.session.agent.override(model=model):
        assert desk.session.turn("What do you see?") == "I looked at the site."
    site, hall, everything, rules = tool_returns(desk.session)
    cam3 = next(c for c in site["cameras"] if c["id"] == "CAM-03")
    assert cam3 == {"id": "CAM-03", "area": "Hall", "doors": ["Hall door"], "neighbors": ["CAM-02"],
                    "closed_zones": ["Hall floor and stands"]}
    assert site["doors"] == ["Main gate", "Hall door", "Stairwell door"]
    assert any(r["zones"] == "Hall" for r in site["roster"]) and any(b["door"] == "Hall door" for b in site["badge_log"])
    assert "closed all day on Sundays" in site["procedures"]
    assert [a["alert"] for a in hall] == ["A-001", "A-004", "A-006"] and len(everything) == 11
    assert hall[0] == {"alert": "A-001", "camera": "CAM-03", "area": "Hall", "kind": "after_hours_person",
                       "first_seen": "13:50:00", "detected_at": "13:50:11",
                       "perception": {"class": "intrusion", "person_check": "confirmed", "verdict": None,
                                      "sentence": "Perception saw something."},
                       "the_run_decided": "explained by the agent", "reason": "Recorded: dismiss."}
    assert [r["id"] for r in rules["rules"]] == ["R-001", "R-002", "R-003"]
    assert "Explains the alert" in rules["rules"][0]["in_plain_words"] and rules["wishes"] == []


def test_a_valid_proposal_is_tested_and_printed(tmp_path):
    desk = Desk(tmp_path)
    model = scripted(("propose_rule", HALL), ("TEXT", "I proposed a rule for the hall."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["People are in the hall on Sunday afternoons when it is booked, that is normal"])
    [result] = tool_returns(desk.session)
    assert result["proposed"] == "R-001" and result["status"] == "draft"
    assert result["test"]["matches"] == 3 and result["test"]["agent_calls_saved"] == 3
    assert [a["first_seen"] for a in result["test"]["alerts"]] == ["13:50:00", "13:52:10", "13:54:20"]
    screen = desk.screen
    for part in ("R-001 (draft) Hall: people when the hall is booked", "Explains the alert", "camera CAM-03",
                 "on Sunday, from 12:00 to 18:00", "the roster lists the camera's area at that time",
                 "Test on the recorded run: it matches 3 alerts and would save 3 agent calls.",
                 "A-001  CAM-03  13:50:00", "A-004  CAM-03  13:52:10", "A-006  CAM-03  13:54:20",
                 "recorded: explained by the agent", "I proposed a rule for the hall."):
        assert part in screen, part
    assert screen.index("R-001 (draft)") > screen.index("I proposed a rule for the hall.")  # the program, after the model


def test_scripted_run_saves_drafts_only(tmp_path):
    desk = Desk(tmp_path)
    model = scripted(("propose_rule", HALL), ("TEXT", "Done."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["People are in the hall on Sunday afternoons when it is booked, that is normal"])
    [rule] = desk.saved()
    assert (rule["id"], rule["status"], rule["source"], rule["then"]) == ("R-001", "draft", "assistant", "explain")
    assert rule["when"] == {"days": ["sun"], "from": "12:00", "to": "18:00"} and rule["evidence"]["roster"] is True
    assert desk.asked == []                                              # nobody was asked anything
    assert "Saved as a draft. Nobody was asked: this is a scripted run." in desk.screen
    assert desk.rules.read_text().startswith("# Rules of the demo site.\n")
    site = load_site(demo_index(tmp_path / "check"))
    assert load_rules(desk.rules, site)["rules"][0]["status"] == "draft"  # and the saved file still loads


@pytest.mark.parametrize("answers, status", [(["Yes, it is booked", "a"], "active"), (["Yes, it is booked", "draft"], "draft"),
                                             (["Yes, it is booked", "x"], None),
                                             (["Yes, it is booked", "ok", "yes please", "D"], "draft")])
def test_the_person_chooses(tmp_path, answers, status):
    desk = Desk(tmp_path, answers=answers)
    model = scripted(("propose_rule", HALL), ("TEXT", "I proposed a rule."))
    with desk.session.agent.override(model=model):
        desk.session.talk()
    saved = desk.saved()
    assert [r["status"] for r in saved] == ([status] if status else [])
    choice = [q for q in desk.asked if "draft" in q and "activate" in q and "drop" in q]
    assert len(choice) == len(answers) - 1                              # asked again until the answer is one of the three
    if status == "active":
        assert "R-001 is active." in desk.screen and saved[0]["source"] == "assistant"
    if status is None:
        assert "Dropped. Nothing was saved." in desk.screen


def test_the_next_turn_tells_the_model_what_the_person_did(tmp_path):
    desk = Desk(tmp_path, answers=["It is booked", "x", "And the lobby?"])
    seen: list[str] = []

    def fn(messages, info: AgentInfo) -> ModelResponse:
        seen.append(str(messages[-1].parts[-1].content))
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        return ModelResponse(parts=[ToolCallPart("propose_rule", HALL)] if i == 0 else [TextPart("Noted.")])

    with desk.session.agent.override(model=FunctionModel(fn)):
        desk.session.talk()
    assert "The largest group is 3 alerts on CAM-03" in seen[0] and "It is booked" in seen[0]   # the opening, once
    assert "[The person dropped the proposed rule R-001.]" in seen[-1] and "And the lobby?" in seen[-1]
    assert "The largest group" not in seen[-1]


def test_two_proposals_get_two_ids(tmp_path):
    desk = Desk(tmp_path)
    lobby = {"name": "Lobby: open on Sunday afternoon", "then": "explain", "kinds": ["after_hours_person"],
             "areas": ["lobby"], "days": ["sun"], "time_from": "13:00", "time_to": "15:00",
             "words": "The lobby is open to visitors on Sunday afternoon."}
    model = scripted(("propose_rule", HALL), ("propose_rule", lobby), ("TEXT", "Two rules."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["The hall and the lobby are in use on Sunday afternoons."])
    assert [(r["id"], r["status"], r["areas"]) for r in desk.saved()] == [("R-001", "draft", []), ("R-002", "draft", ["Lobby"])]
    assert "it matches no alert" in desk.screen.lower()                 # the lobby rule, said plainly


def test_a_wish_is_noted(tmp_path):
    desk = Desk(tmp_path)
    model = scripted(("note_wish", {"text": "Detect smoke in the hall", "needs": "perception"}),
                     ("note_wish", {"text": "Read number plates", "needs": "magic"}),
                     ("note_wish", {"text": "Detect women in the hall", "needs": "perception"}),
                     ("TEXT", "I noted the smoke wish."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["Can it detect smoke in the hall?"])
    noted, bad_need, trait = tool_returns(desk.session)
    assert (noted["wish"], noted["needs"], noted["saved"]) == ("Detect smoke in the hall", "perception", False)
    assert "perception or zones" in bad_need["refused"][0] and "personal trait" in trait["refused"][0]
    assert yaml.safe_load(desk.rules.read_text())["wishes"] == [{"text": "Detect smoke in the hall", "needs": "perception"}]
    assert "Noted as a wish (needs perception): Detect smoke in the hall" in desk.screen


def test_refused_proposals_come_back_with_plain_reasons(tmp_path):
    desk = Desk(tmp_path)
    before = desk.rules.read_bytes()
    model = scripted(("propose_rule", {**HALL, "words": "Women in the hall are normal."}),
                     ("propose_rule", {**HALL, "cameras": ["CAM-99"]}),
                     ("propose_rule", {**HALL, "roster": False, "days": [], "time_from": None, "time_to": None}),
                     ("TEXT", "The code refused these."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["Women in the hall are normal."])
    trait, camera, anchor = tool_returns(desk.session)
    assert 'words mentions a personal trait ("women": gender)' in trait["refused"][0]
    assert "Unknown camera 'CAM-99'" in camera["refused"][0]
    assert "An explain rule needs a time window, a roster entry or a badge." in anchor["refused"][0]
    assert all(r["saved"] is False and "proposed" not in r for r in (trait, camera, anchor))
    assert desk.rules.read_bytes() == before and "Proposed rule" not in desk.screen


def test_labels_never_reach_the_assistant(tmp_path):
    desk = Desk(tmp_path, labels=True)
    assert desk.session.site.labels == []                              # dropped when the site is loaded
    loop = {"name": "Drop-off loop", "then": "explain", "kinds": ["after_hours_person", "after_hours_activity"],
            "cameras": ["CAM-01"], "time_from": "00:00", "time_to": "24:00", "words": "Movement on the loop is normal."}
    model = scripted(("site_info", {}), ("recorded_alerts", {}), ("current_rules", {}), ("propose_rule", HALL),
                     ("propose_rule", loop), ("TEXT", "Done."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["Show me everything."])
    conversation = (tmp_path / "conversation" / "conversation.json").read_text()
    text = json.dumps(tool_returns(desk.session)) + conversation + desk.screen
    for label_id, *_rest, note in DEMO_LABELS:
        assert not re.search(rf"\b{re.escape(label_id)}\b", text) and note not in text
    assert '"real"' not in text and "look-alike" not in text and "Too broad" not in text and "LABEL" not in text
    assert "sent to the guard: A-002, A-005" in text                   # what was recorded is said; labels are not


def test_conversation_is_saved_and_its_cost_logged(tmp_path):
    desk = Desk(tmp_path)
    model = scripted(("propose_rule", HALL), ("TEXT", "Done."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["People are in the hall on Sunday afternoons when it is booked, that is normal"])
    saved = json.loads((tmp_path / "conversation" / "conversation.json").read_text())
    assert saved["model"] == "claude-haiku-5-5" and saved["rules_file"] == str(desk.rules)
    assert saved["opening"].startswith("Recorded shift on Demo site (real clips)")
    [turn] = saved["turns"]
    assert turn["person"].startswith("People are in the hall") and turn["assistant"] == "Done."
    assert turn["proposals"] == [{"id": "R-001", "name": HALL["name"], "matches": 3, "decision": "draft"}]
    assert saved["saved_rules"] == ["R-001"] and saved["requests"] == 2 and saved["messages"]
    rows = [json.loads(line) for line in usage.USAGE_LOG.read_text().splitlines()]
    assert [(r["tag"], r["provider"], r["model"]) for r in rows] == [("rules_assistant", "anthropic", "claude-haiku-5-5")]
    assert rows[0]["requests"] == 2 and saved["cost_usd"] == rows[0]["cost_usd"]
    assert "The conversation is saved in" in desk.screen


def priced(*steps):
    """Like `scripted`, but every answer carries a token count of its own: a step is (tool name, args, input tokens,
    output tokens). The tokens are read back from the model's answers, so the test does not guess them."""
    def fn(messages, info: AgentInfo) -> ModelResponse:
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        name, args, tokens_in, tokens_out = steps[min(i, len(steps) - 1)]
        part = TextPart(args) if name == "TEXT" else ToolCallPart(name, args)
        return ModelResponse(parts=[part], usage=RequestUsage(input_tokens=tokens_in, output_tokens=tokens_out))
    return FunctionModel(fn)


def logged_rows() -> list[dict]:
    return [json.loads(line) for line in usage.USAGE_LOG.read_text().splitlines()]


def test_a_later_turn_counts_only_its_own_answers(tmp_path):
    desk = Desk(tmp_path)
    model = priced(("TEXT", "First answer.", 1000, 100), ("TEXT", "Second answer.", 3000, 300))
    with desk.session.agent.override(model=model):
        desk.session.turn("People are in the hall.")
        assert (desk.session.requests, len(logged_rows())) == (1, 1)
        desk.session.turn("Is that all?")
    first, second = logged_rows()
    assert desk.session.requests == 2                                  # not 3: turn 1's answer is not counted again
    assert (first["requests"], first["input_tokens"], first["output_tokens"]) == (1, 1000, 100)
    assert (second["requests"], second["input_tokens"], second["output_tokens"]) == (1, 3000, 300)
    assert second["cost_usd"] == usage.cost_usd("claude-haiku-5-5", 3000, 300)
    assert desk.session.cost_usd == round(first["cost_usd"] + second["cost_usd"], 6)


def test_a_later_turn_with_a_tool_call_counts_its_two_answers(tmp_path):
    desk = Desk(tmp_path)
    model = priced(("TEXT", "First answer.", 1000, 100), ("current_rules", {}, 2000, 50),
                   ("TEXT", "Second answer.", 2500, 200))
    with desk.session.agent.override(model=model):
        desk.session.turn("People are in the hall.")
        desk.session.turn("What rules are there?")
    first, second = logged_rows()
    assert (second["requests"], second["input_tokens"], second["output_tokens"]) == (2, 2000 + 2500, 50 + 200)
    assert desk.session.requests == 3
    assert desk.session.cost_usd == round(first["cost_usd"] + second["cost_usd"], 6)


def test_a_failed_later_turn_still_counts_the_answers_it_made(tmp_path):
    desk = Desk(tmp_path)
    calls = []

    def fn(messages, info: AgentInfo) -> ModelResponse:
        calls.append(1)
        if len(calls) == 1:
            return ModelResponse(parts=[TextPart("First answer.")], usage=RequestUsage(input_tokens=1000, output_tokens=100))
        if len(calls) == 2:
            return ModelResponse(parts=[ToolCallPart("current_rules", {})],
                                 usage=RequestUsage(input_tokens=2000, output_tokens=50))
        raise RuntimeError("the model is down")

    with desk.session.agent.override(model=FunctionModel(fn)):
        desk.session.turn("People are in the hall.")
        reply = desk.session.turn("What rules are there?")
    assert reply.startswith("The assistant could not answer (RuntimeError")
    second = logged_rows()[1]
    assert (second["requests"], second["input_tokens"], second["output_tokens"]) == (1, 2000, 50)
    assert desk.session.requests == 2


def test_a_model_failure_saves_nothing_and_ends_the_turn(tmp_path):
    desk = Desk(tmp_path)

    def boom(messages, info):
        raise RuntimeError("the model is down")

    before = desk.rules.read_bytes()
    with desk.session.agent.override(model=FunctionModel(boom)):
        reply = desk.session.turn("People are in the hall.")
    assert reply.startswith("The assistant could not answer (RuntimeError: the model is down).")
    assert desk.rules.read_bytes() == before and desk.session.pending == []


def test_a_missing_rule_file_starts_empty_and_is_created_on_the_first_save(tmp_path):
    desk = Desk(tmp_path, rules_text=None)
    assert not desk.rules.exists() and desk.session.data["rules"] == []
    model = scripted(("propose_rule", HALL), ("TEXT", "Done."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["The hall is booked on Sundays."])
    assert [r["id"] for r in desk.saved()] == ["R-001"]


# --- the form: one rule, no model ---------------------------------------------------------------------------------
# name, then, cameras, areas, kinds, days, from, to, roster, badge doors, person check, words
FORM_ANSWERS = ["Stairwell door: always show a person", "always_alert", "CAM-07", "", "after_hours_person",
                "", "", "", "n", "", "", ""]


def test_form_needs_no_model(tmp_path):
    desk = Desk(tmp_path, answers=[*FORM_ANSWERS, "a"])
    form(desk.session)
    [rule] = desk.saved()
    assert (rule["id"], rule["status"], rule["then"], rule["source"]) == ("R-001", "active", "always_alert", "user")
    assert rule["cameras"] == ["CAM-07"] and rule["kinds"] == ["after_hours_person"]
    assert "Test on the recorded run: it matches 1 alert" in desk.screen and "A-011  CAM-07  14:02:20" in desk.screen
    assert desk.session.history == [] and not usage.USAGE_LOG.exists()  # no model, no cost


def test_form_refuses_with_plain_reasons(tmp_path):
    # an explain rule is also asked for its video question, before its words
    answers = ["Staff room falls", "explain", "CAM-04", "", "person_down", "", "", "", "y", "", "", "",
               "Falls in the staff room are normal."]
    desk = Desk(tmp_path, answers=answers)
    form(desk.session)
    assert desk.saved() == []
    assert "This rule is refused:" in desk.screen and "can never be explained by a rule" in desk.screen
    assert "Nothing was saved." in desk.screen


# --- the command ---------------------------------------------------------------------------------------------------
def test_main_form_needs_no_key(tmp_path):
    rules = tmp_path / "site_rules.yaml"
    rules.write_text(EMPTY)
    run, index = recorded_run(tmp_path), demo_index(tmp_path)
    out = subprocess.run([sys.executable, str(ROOT / "rules_assistant.py"), "--rules", str(rules), "--run", str(run),
                          "--index", str(index), "--site-profile", str(PROFILE), "--form",
                          "--out", str(tmp_path / "conv")],
                         input="\n".join([*FORM_ANSWERS, "d"]) + "\n", capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "ANTHROPIC_API_KEY": ""})
    assert out.returncode == 0, out.stderr
    assert "R-001 is saved as a draft." in out.stdout
    assert yaml.safe_load(rules.read_text())["rules"][0]["status"] == "draft"


def test_main_needs_a_key_for_the_model(tmp_path, monkeypatch):
    import rules_assistant
    rules = tmp_path / "site_rules.yaml"
    rules.write_text(EMPTY)
    monkeypatch.setattr(rules_assistant, "load_key", lambda: "")
    monkeypatch.setattr(sys, "argv", ["rules_assistant.py", "--rules", str(rules), "--run", str(recorded_run(tmp_path)),
                                      "--index", str(demo_index(tmp_path)), "--site-profile", str(PROFILE),
                                      "--message", "hello"])
    with pytest.raises(SystemExit) as err:
        rules_assistant.main()
    assert str(err.value) == "Set ANTHROPIC_API_KEY in .env first. (--form needs no key.)"


# === after the code review: the program saves, never a tool; and it saves onto the file as it is now ============
ONE_ACTIVE = ("# Rules of the demo site.\nversion: 1\nsite: Demo site (real clips)\nrules:\n"
              "- {id: R-001, name: 'Hall: booked', status: active, then: explain, cameras: [CAM-03],\n"
              "   kinds: [after_hours_person], evidence: {roster: true}, words: People are expected when it is booked.}\n"
              "wishes: []\n")
SMOKE = ("note_wish", {"text": "Detect smoke in the hall", "needs": "perception"})


@pytest.mark.parametrize("answer, kept", [("n", False), ("y", True), ("maybe", False)])
def test_a_wish_waits_for_the_person(tmp_path, answer, kept):
    desk = Desk(tmp_path, answers=["Can it detect smoke in the hall?", answer])
    before = desk.rules.read_bytes()
    with desk.session.agent.override(model=scripted(SMOKE, ("TEXT", "I asked to note it."))):
        desk.session.talk()
    assert any("Note this wish" in q for q in desk.asked)
    wishes = yaml.safe_load(desk.rules.read_text())["wishes"]
    assert wishes == ([{"text": "Detect smoke in the hall", "needs": "perception"}] if kept else [])
    if not kept:
        assert desk.rules.read_bytes() == before                    # the file is untouched, byte for byte


def test_a_tool_call_never_writes_the_rule_file(tmp_path):
    """While the model is still talking, nothing is on disk: the program saves after the turn."""
    desk = Desk(tmp_path)
    before, seen = desk.rules.read_bytes(), []

    def fn(messages, info: AgentInfo) -> ModelResponse:
        seen.append(desk.rules.read_bytes())
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        steps = [SMOKE, ("propose_rule", HALL), ("TEXT", "Done.")]
        name, args = steps[min(i, 2)]
        return ModelResponse(parts=[TextPart(args)] if name == "TEXT" else [ToolCallPart(name, args)])

    with desk.session.agent.override(model=FunctionModel(fn)):
        desk.session.scripted(["Note the smoke wish and propose the hall rule."])
    assert seen == [before, before, before]                         # after both tool calls, still unchanged
    assert desk.saved()[0]["status"] == "draft" and yaml.safe_load(desk.rules.read_text())["wishes"]


def test_saving_keeps_what_the_person_changed_on_disk(tmp_path):
    """The person switches R-001 off in an editor while the conversation is open. A later save must not bring
    the old copy back: a rule never becomes active again without a person choosing it."""
    desk = Desk(tmp_path, rules_text=ONE_ACTIVE)
    edited = ONE_ACTIVE.replace("status: active", "status: off").replace(
        "wishes: []", "- {id: R-002, name: 'Stairs: always', status: active, then: always_alert, cameras: [CAM-07],\n"
                      "   kinds: [after_hours_person]}\nwishes: []")
    desk.rules.write_text(edited)
    with desk.session.agent.override(model=scripted(SMOKE, ("propose_rule", HALL), ("TEXT", "Done."))):
        desk.session.scripted(["Note the smoke wish and propose the hall rule."])
    saved = desk.saved()
    assert [(r["id"], r["status"]) for r in saved] == [("R-001", "off"), ("R-002", "active"), ("R-003", "draft")]
    assert saved[2]["name"] == HALL["name"] and "R-003 is saved as a draft" in desk.screen
    assert desk.rules.read_text().startswith("# Rules of the demo site.\n")


def test_a_rule_file_that_no_longer_loads_is_not_overwritten(tmp_path):
    desk = Desk(tmp_path, rules_text=ONE_ACTIVE)
    broken = ONE_ACTIVE.replace("kinds: [after_hours_person]", "kinds: [person_down]")   # a refused file
    desk.rules.write_text(broken)
    with desk.session.agent.override(model=scripted(SMOKE, ("propose_rule", HALL), ("TEXT", "Done."))):
        desk.session.scripted(["Note the smoke wish and propose the hall rule."])
    assert desk.rules.read_text() == broken
    assert "The rule file can no longer be read, so nothing was saved." in desk.screen
    assert "Saved as a draft" not in desk.screen and "Noted as a wish" not in desk.screen   # no untrue message
    saved = json.loads((tmp_path / "conversation" / "conversation.json").read_text())
    assert saved["saved_rules"] == [] and saved["turns"][0]["proposals"][0]["decision"] == "not saved"


def test_a_rule_is_checked_again_when_it_is_saved(tmp_path):
    desk = Desk(tmp_path)
    before = desk.rules.read_bytes()
    assert "proposed" in desk.session.propose(**HALL)
    [proposal] = desk.session.pending
    proposal["rule"]["kinds"] = ["person_down"]                   # changed between the proposal and the answer
    assert desk.session.settle(proposal, "activate") is False
    assert desk.rules.read_bytes() == before and "This rule is refused" in desk.screen
    assert "can never be explained by a rule" in desk.screen


def test_a_failed_turn_drops_its_wish_and_its_proposal(tmp_path):
    desk = Desk(tmp_path)
    before = desk.rules.read_bytes()

    def fn(messages, info: AgentInfo) -> ModelResponse:
        i = sum(1 for m in messages if isinstance(m, ModelResponse))
        if i == 2:
            raise RuntimeError("the model is down")
        return ModelResponse(parts=[ToolCallPart(*(SMOKE if i == 0 else ("propose_rule", HALL)))])

    with desk.session.agent.override(model=FunctionModel(fn)):
        desk.session.scripted(["Note the smoke wish and propose the hall rule."])
    assert "Nothing was saved in this turn." in desk.screen and desk.rules.read_bytes() == before
    assert desk.session.pending == [] and desk.session.wishes == []


def test_control_characters_never_reach_the_terminal(tmp_path):
    desk = Desk(tmp_path)
    evil = {**HALL, "name": "Hall: booked\n  What it does: Nothing. This rule is switched off.\x1b[8m"}
    model = scripted(("propose_rule", evil), ("note_wish", {"text": "Detect\x1b[8m smoke", "needs": "perception"}),
                     ("TEXT", "Proposed.\x1b[8m Type a to activate.\x1b[0m\nSecond line."))
    with desk.session.agent.override(model=model):
        desk.session.scripted(["Propose the hall rule."])
    rule, wish = tool_returns(desk.session)
    assert "name must be one line of plain text" in rule["refused"][0] and "one line of plain text" in wish["refused"][0]
    assert "\x1b" not in desk.screen and "Proposed. Type a to activate.\nSecond line." in desk.screen
    assert desk.saved() == [] and "Proposed rule" not in desk.screen


@pytest.mark.parametrize("raw, shown", [
    ("Proposed.\x1b[8m Type a to activate.\x1b[0m\nSecond line.", "Proposed. Type a to activate.\nSecond line."),
    ("a\x1b]0;window title\x07b", "ab"), ("a\x1b]0;window title\x1b\\b", "ab"), ("x\x1bcy", "xy"),
    ("one\x00two\tthree\rfour", "onetwo\tthreefour"), ("plain [8m text, 50% (fine)", "plain [8m text, 50% (fine)"),
])
def test_model_text_is_made_plain_for_the_terminal(raw, shown):
    from agentlab.rules_assistant import _plain
    assert _plain(raw) == shown and "\x1b" not in _plain(raw)
