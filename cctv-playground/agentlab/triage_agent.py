"""The step 5 triage agent (task D2): checks each detector alert the way an operator would.

Drop-in replacement for cctv_playground.triage_stub.triage: an AgentTriage instance is called as
triage(candidate, tools, open_alerts) and returns {verdict, priority, reason, evidence, linked_to}.

- The brain is Claude Haiku 5.5 in Pydantic AI (v2), with a typed output (TriageVerdict).
- It touches the site only through AgentTools: now, list_cameras, get_clip, get_frame,
  access_log, roster, procedures, ask_video and second_look.
- Hard rules are applied in code after its verdict (apply_rules): person-down and fire always
  go to a person at high priority, links must point at an open alert on a neighbouring camera,
  evidence comes from the trace, and any failure sends the alert to a person.
- Each alert can leave a run file with the task, the messages, the trace, the verdict and the
  cost (tokens of the brain plus every video check).

No sampling settings (temperature, top_p, top_k) are set anywhere: claude-haiku-5-5 rejects
non-default values.

Provider (5 December 2026): AgentTriage(choice=...) takes an agentlab.providers.Choice, so the brain,
the video check and the second look can run on Claude or Gemini. Without a choice nothing changes
(Claude Haiku 5.5, Haiku then Sonnet 5.5 for the frames). budget_usd caps the agent's spend for one
run: once reached, no model is called and each remaining alert is passed to a person.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal

import pydantic_ai
from pydantic import BaseModel, Field
from pydantic_ai import (
    Agent, ModelMessagesTypeAdapter, ModelResponse, RunContext, UsageLimits, capture_run_messages,
)

from agentlab import providers
from agentlab.usage import log_call
from agentlab.video_check import ACCEPTED_TYPES, STRONG_MODEL, VideoChecker
from cctv_playground.perception import ZONE, is_hint
from cctv_playground.routes import with_clip
from cctv_playground.site_profile import closed_zones
from cctv_playground.tools import AgentTools
from cctv_playground.triage_stub import NEVER_DISMISS

pydantic_ai.BANNER_ENABLED = False  # keep evaluate.py's table output clean

BRAIN_MODEL = "anthropic:claude-haiku-5-5"
MAX_SECOND_LOOKS = 2
NEIGHBOUR_REASON_CHARS = 200  # how much of a neighbouring alert's reason the task shows
KEYS = ("verdict", "priority", "reason", "evidence", "linked_to")

SAFETY_NOTE = " [Rule: person-down and fire alerts always go to a person, priority high.]"
SAFETY_NOTES = {"fight": " [Rule: fight alerts always go to a person, priority high.]"}
BAD_LINK_NOTE = " [Rule: link target is not an open alert on a neighbouring camera; sent to a person.]"
UNCITED_NOTE = " [Rule: a dismissal must rest on the access log, the roster or the video; sent to a person.]"
HINT_NOTE = " [Rule: an object hint is dismissed only after a second look; sent to a person.]"
HINT_LINK_NOTE = " [Rule: an object hint is never linked; sent to a person.]"
RECORD_TOOLS = ("access_log", "roster")
VIDEO_TOOLS = ("ask_video", "second_look")

INSTRUCTIONS = """\
You are the triage step in the control room of an industrial or logistics site. The site is
closed, except for the people and zones the roster lists. A detector has raised an alert on one
camera. Check it the way an experienced operator would, then decide whether the guard on duty
needs to see it.

The usual route:
1. Cut a clip with get_clip. The first clip runs from 20 s before first seen to now. For more
   context, look at a neighbouring camera, not a longer clip.
2. Call ask_video on that clip's path, with a question about the alert's event type.
3. Check access_log for the doors of the alert's camera over the 10 minutes before first seen
   (up to now), and roster at the first-seen time. Read procedures when the case is unclear.
4. Check whether an open alert on a neighbouring camera (listed in the task with the start of its
   reason) covers the same event: compare its reason with what you saw.
5. Give your verdict.
You may leave this route when the evidence calls for it, for example to cut a neighbouring
camera's clip or to ask a narrower question.

Using the tools:
- Times are site clock times such as 02:10:05. Never ask for footage or log entries after the
  site time now: nothing later has been recorded. If a tool returns an error, read it, correct
  the request (for example an earlier end time) and carry on.
- ask_video takes clips of 60 s or less. It gives event times in seconds from the start of the
  clip, not site times. Add them to the clip's start time to get site times.
- A neighbouring camera's clip is 60 s or less, centred on the neighbouring alert's first-seen
  time (with no alert there, on this alert's first-seen time), and never past now.
- second_look has a stronger video model look again at 15 s either side of a site time. Use it
  only when the evidence conflicts, for example the video shows no one but nobody badged in.
  At most 2 second looks per alert, and none when ask_video already answered with the stronger
  model (its "model" field is claude-sonnet-5-5).

Your verdict:
- dismiss, priority low: only when the video shows a look-alike, or the access log or roster
  explains the activity (a granted badge at a door of this camera in the previous 10 minutes,
  or a roster entry for this zone at that time).
- linked: only to an open alert on a neighbouring camera, listed in the task, that shows the
  same event within 5 minutes. Link only when the neighbouring alert's reason describes the same
  kind of vehicle or person (type and colour match) and the timing fits. If the description
  differs or is unclear, escalate instead of linking. Put that alert's id in linked_to and use its
  priority.
- escalate: everything else, and whenever you are unsure. Priority high for a person-down, a
  fire, or a person or vehicle that nothing explains; medium for a blocked exit, an unattended
  object or an unclear case.
- person_down and fire alerts are always escalated with priority high.
- reason: one to three sentences saying what was seen, on which camera, when (site time), and
  which context you checked (access log, roster, neighbouring alerts).
- Never identify people or describe their face. The reason never mentions gender, age or
  ethnicity, even when ask_video's answer does; write "a person". For example "a person in a blue
  jacket", not "a woman in a blue jacket".
"""


PERCEPTION_INSTRUCTIONS = """\
You are the triage step in the control room of an industrial or logistics site. The site is
closed, except for the people and zones the roster lists. The perception chain watches the cameras
and has raised an alert. Check it the way an experienced operator would, then give your verdict.

The perception chain has already looked at the video. Its answer is in the task: start from it,
not from ask_video. The task gives its class, its person check (confirmed, not_confirmed,
unverified or none), the model's verdict, its sentence about the event and its summary of the scene.

Z1, Z2 and Z3 in perception's answer are zooms on the places it flagged in its image, and V is the whole
scene; t1, t2 and t3 are three instants of its 10-second piece. They are regions of perception's image,
not zones of the site. "Forbidden zone" is perception's name for the camera's closed zone, which the task
names when the site profile gives it. The closed zone is part of the camera's zone.

The usual route:
1. Read the perception answer in the task.
2. Check access_log for the doors of the alert's camera over the 10 minutes before first seen
   (up to now), and roster at the first-seen time. Read procedures when the case is unclear.
3. Check whether an open alert on a neighbouring camera (listed in the task with the start of its
   reason) covers the same event: compare its reason with the perception sentence.
4. Give your verdict.

Use ask_video or second_look only in three cases: a zone alert with no person confirmed (event type
after_hours_activity), an unattended object alert, or when the perception answer and the site context
disagree. For a zone alert with no person confirmed, cut a clip with get_clip from 20 s before first
seen to now and ask what moves in the zone: a person, a vehicle or nothing.

Using the tools:
- Times are site clock times such as 02:10:05. Never ask for footage or log entries after the
  site time now: nothing later has been recorded. If a tool returns an error, read it, correct
  the request (for example an earlier end time) and carry on.
- ask_video takes clips of 60 s or less. It gives event times in seconds from the start of the
  clip, not site times. Add them to the clip's start time to get site times.
- A neighbouring camera's clip is 60 s or less, centred on the neighbouring alert's first-seen
  time (with no alert there, on this alert's first-seen time), and never past now.
- second_look has a stronger video model look again at 15 s either side of a site time. At most
  2 second looks per alert, and none when ask_video already answered with the stronger model (its
  "model" field is claude-sonnet-5-5).

Your verdict:
- An alert marked shown first is already on the guard's screen. You cannot dismiss or delay it:
  give escalate, with the context you checked (access log, roster, neighbouring alerts), a priority
  and a reason. Name in the reason any open alert on a neighbouring camera that shows the same event.
- person_down and fight alerts are always escalated with priority high.
- dismiss, priority low. Dismiss only a zone alert, and only when the access log, the roster or the
  video explains it. The reason cites it: the door and time of the badge, the roster entry, or what
  the video shows.
- Apply procedure 1 as written: a roster entry for this zone at this time, or a valid badge at a door of
  this zone in the previous 10 minutes, explains people in a closed zone. Add no conditions of your own
  (for example one badge swipe per person) unless what perception reports clearly contradicts the record.
- The one exception is an object hint (perception class object_hint): an object perception saw outside its
  object rule. Call second_look first, at the time the task gives, not ask_video, and ask who put the object
  down or carried it and whether that person is still with it at the end of the clip. An object is attended
  only while the person who put it down or carried it is still with it. People sitting or standing nearby do
  not make it attended. Dismiss a hint only when the second look shows the object gone or that person back
  with it, and cite what it showed; otherwise escalate.
- linked: only for a zone alert, to an open alert on a neighbouring camera, listed in the task, that
  shows the same event within 5 minutes. Link only when the neighbouring alert's reason describes the
  same kind of vehicle or person (type and colour match) and the timing fits. If the description
  differs or is unclear, escalate instead of linking. Put that alert's id in linked_to and use its
  priority.
- escalate: everything else, and whenever you are unsure. Priority high for a person-down, a fight,
  or a person or vehicle that nothing explains; medium for an unattended object or an unclear case.
- reason: one to three sentences saying what was seen, on which camera, when (site time), and
  which context you checked (access log, roster, neighbouring alerts).
- Never identify people or describe their face. The reason never mentions gender, age or
  ethnicity, even when the perception answer or ask_video's answer does; write "a person". For
  example "a person in a blue jacket", not "a woman in a blue jacket".
"""


class TriageVerdict(BaseModel):
    verdict: Literal["escalate", "dismiss", "linked"]
    priority: Literal["high", "medium", "low"]
    reason: str = Field(min_length=10, description="What was seen, where, when, and which context was checked.")
    linked_to: str | None = Field(None, description="Id of the open alert this one is linked to; only for 'linked'.")


@dataclass
class TriageDeps:
    tools: AgentTools
    second_looks: int = 0
    # Re-entrant: a wrapper may call into code that takes it again in the same thread.
    lock: threading.RLock = field(default_factory=threading.RLock)


def _doc(method: Callable) -> Callable:
    """Give a tool wrapper the docstring of the AgentTools method it wraps (the tool description)."""
    def deco(fn: Callable) -> Callable:
        fn.__doc__ = method.__doc__
        return fn
    return deco


def build_agent(model: str = BRAIN_MODEL, instructions: str = INSTRUCTIONS) -> Agent[TriageDeps, TriageVerdict]:
    # defer_model_check: the model (and its API key) is resolved at the first run, so tests can
    # build the agent and override the model without a key.
    agent = Agent(model, deps_type=TriageDeps, output_type=TriageVerdict, instructions=instructions,
                  retries=2, defer_model_check=True)

    # Every wrapper holds deps.lock and is marked sequential: Pydantic AI runs sync tools in
    # worker threads, and the trace, the recorder and the video checker are not thread-safe.
    tool = agent.tool(sequential=True)

    @tool
    @_doc(AgentTools.now)
    def now(ctx: RunContext[TriageDeps]) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.now()

    @tool
    @_doc(AgentTools.list_cameras)
    def list_cameras(ctx: RunContext[TriageDeps]) -> list[dict]:
        with ctx.deps.lock:
            return ctx.deps.tools.list_cameras()

    @tool
    @_doc(AgentTools.get_clip)
    def get_clip(ctx: RunContext[TriageDeps], camera_id: str, start: str, end: str) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.get_clip(camera_id, start, end)

    @tool
    @_doc(AgentTools.get_frame)
    def get_frame(ctx: RunContext[TriageDeps], camera_id: str, at: str) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.get_frame(camera_id, at)

    @tool
    @_doc(AgentTools.access_log)
    def access_log(ctx: RunContext[TriageDeps], start: str, end: str, door: str | None = None) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.access_log(start, end, door)

    @tool
    @_doc(AgentTools.roster)
    def roster(ctx: RunContext[TriageDeps], at: str) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.roster(at)

    @tool
    @_doc(AgentTools.procedures)
    def procedures(ctx: RunContext[TriageDeps]) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.procedures()

    @tool
    @_doc(AgentTools.ask_video)
    def ask_video(ctx: RunContext[TriageDeps], clip_path: str, question: str) -> dict:
        with ctx.deps.lock:
            return ctx.deps.tools.ask_video(clip_path, question)

    @tool
    @_doc(AgentTools.second_look)
    def second_look(ctx: RunContext[TriageDeps], camera_id: str, around: str, question: str) -> dict:
        deps = ctx.deps
        with deps.lock:
            refusal = None
            if deps.second_looks >= MAX_SECOND_LOOKS:
                refusal = f"Second-look limit ({MAX_SECOND_LOOKS}) reached for this alert."
            elif getattr(deps.tools.video_checker, "ask_escalated", False):
                refusal = ("ask_video already used the stronger model for this alert, so a second look "
                           "is not available. Decide from what you have.")
            if refusal:
                deps.tools.trace.append({
                    "site_time": deps.tools.recorder.clock.now().strftime("%H:%M:%S"), "tool": "second_look",
                    "args": {"camera_id": camera_id, "around": str(around), "question": question},
                    "ok": False, "result": refusal})
                return {"error": refusal}
            result = deps.tools.second_look(camera_id, around, question)
            if "error" not in result:
                deps.second_looks += 1
            return result

    return agent


def _hms(iso: str) -> str:
    return iso[11:19] if len(iso) >= 19 else iso


def _reason_start(reason: str) -> str:
    """The first NEIGHBOUR_REASON_CHARS characters of a reason, on one line."""
    flat = " ".join(str(reason).split())
    cut = flat[:NEIGHBOUR_REASON_CHARS]
    return cut + "..." if len(flat) > NEIGHBOUR_REASON_CHARS else cut


def perception_lines(candidate: dict, zones: list[str] | None = None) -> list[str]:
    """What the perception chain said, for the task. No image path and no box: the agent cannot use them.
    zones: the camera's closed zones from the site profile, [] when it has none, None without a profile."""
    p = candidate["perception"]
    route = ("shown first (already on the guard's screen)" if candidate.get("route") == "shown_first"
             else "agent first (the guard sees it only if you escalate)")
    where = "whole scene" if p.get("whole_scene") else f"zoom {p.get('zoom') or 'none'}"
    lines = [
        f"- Route: {route}",
        f"- Perception: class {p['cls']}, person check {p.get('verification') or 'none'}, "
        f"model verdict {p.get('verdict') or 'none yet'}, {where}",
        f'- Perception sentence: "{p.get("sentence") or "none yet"}"',
        f'- Perception scene summary: "{p.get("summary") or "none"}"',
    ]
    if candidate.get("follow_up_of"):
        lines.append(f"- Follow-up of {candidate['follow_up_of']}: the same perception alert, still active")
    if is_hint(candidate):
        pieces = p.get("pieces") or [[candidate["first_seen"], candidate["detected_at"]]]
        # Centred on the end of the first piece: the moment perception flagged, and the 15 s after it.
        around = _hms(pieces[0][1])
        lines.append(f"- Object hint: perception saw an object that may be left unattended in its piece "
                     f"{_hms(pieces[0][0])}-{_hms(pieces[-1][1])}, outside its object rule. Call second_look on "
                     f"{candidate['camera_id']} around {around} first, and ask who put the object down or carried it "
                     "and whether that person is still with it at the end of the clip. People sitting or standing "
                     "nearby do not make it attended.")
    lines.append("- Perception's image: Z1 to Z3 are zooms on the places it flagged, V is the whole scene, t1 to t3 "
                 "three instants of its piece; none of them is a site zone.")
    if candidate["kind"] in ZONE:
        if zones:
            lines.append(f"- Closed zone on this camera: {'; '.join(zones)}, part of the zone {candidate['zone']}. "
                         'Perception calls it "the forbidden zone".')
        elif zones is not None:
            lines.append("- Closed zone on this camera: none in the site profile.")
        else:
            lines.append("- Closed zone on this camera: not named (no site profile). Perception's \"forbidden zone\" "
                         f"is the camera's closed zone, part of the zone {candidate['zone']}.")
    return lines


def rule_lines(candidate: dict) -> list[str]:
    """What the task gains when a site rule with a video question matched this alert (routes.handle sets
    `site_rule`: the rule's id, name, words, question and the records that matched)."""
    r = candidate["site_rule"]
    return [
        f'- Site rule {r["id"]} ("{r["name"]}") matches this alert so far: {r["words"]} {r["cited"]}',
        f'- The rule asks one question about the video: "{r["look"]}" Cut a clip with get_clip from 20 s before '
        "first seen to now and ask it with ask_video. If the video answers yes, the rule explains the alert: "
        "dismiss, and cite the rule and what the video showed. If it answers no, or is not clear, decide as usual.",
    ]


def task_message(candidate: dict, now: str, camera, open_alerts: list[dict], zones: list[str] | None = None) -> str:
    """The task for one alert, built in code. Never includes labels or ground truth."""
    neighbors = list(camera.neighbors)
    perception = "perception" in candidate
    lines = [
        "The perception chain raised this alert. Check it and give your verdict." if perception
        else "A detector raised this alert. Check it and give your verdict.",
        f"- Alert id: {candidate['candidate_id']}",
        f"- Camera: {candidate['camera_id']}, zone: {candidate['zone']}",
        f"- Event type: {candidate['kind']}",
        f"- First seen: {_hms(candidate['first_seen'])}",
        f"- Detected at: {_hms(candidate['detected_at'])}",
        *(perception_lines(candidate, zones) if perception else []),
        *(rule_lines(candidate) if candidate.get("site_rule") else []),
        f"- Site time now: {now}",
        f"- Doors on this camera: {', '.join(camera.doors) or 'none'}",
        f"- Neighbouring cameras: {', '.join(neighbors) or 'none'}",
        "",
    ]
    near = [a for a in open_alerts if a["candidate"]["camera_id"] in neighbors]
    if near:
        lines.append("Open alerts on neighbouring cameras:")
        lines += [f"- {a['id']}: {a['candidate']['camera_id']}, {a['candidate']['kind']}, "
                  f"first seen {_hms(a['candidate']['first_seen'])}, priority {a['priority']}, "
                  f'reason: "{_reason_start(a.get("reason", ""))}"' for a in near]
    else:
        lines.append("No open alerts on neighbouring cameras.")
    return "\n".join(lines)


def evidence_from_trace(trace: list[dict]) -> list[str]:
    """Clips and frames the tools actually produced, in order, never paths the model typed."""
    out: list[str] = []
    for step in trace:
        if not step.get("ok") or not isinstance(step.get("result"), dict):
            continue
        key = {"get_clip": "path", "get_frame": "path", "second_look": "clip_path"}.get(step["tool"])
        path = step["result"].get(key) if key else None
        if path and path not in out:
            out.append(path)
    return out


def first_video_answer(trace: list[dict], camera_id: str, kind: str) -> str | None:
    """What the first successful ask_video on a clip of `camera_id` said about events of `kind`:
    "real" (any of them real), "look-alike" (only look-alikes), "none" (no event of that kind), or
    None when no ask_video answered on that camera. Clips are matched to cameras through get_clip."""
    camera_of = {step["result"]["path"]: step["args"].get("camera_id") for step in trace
                 if step["tool"] == "get_clip" and step.get("ok") and isinstance(step.get("result"), dict)}
    for step in trace:
        if step["tool"] != "ask_video" or not step.get("ok") or not isinstance(step.get("result"), dict):
            continue
        if camera_of.get(step["args"].get("clip_path")) != camera_id:
            continue
        wanted = ACCEPTED_TYPES.get(kind, (kind,))
        mine = [e for e in step["result"].get("events") or [] if e.get("event_type") in wanted]
        if any(e.get("real") for e in mine):
            return "real"
        return "look-alike" if mine else "none"
    return None


def cited(trace: list[dict]) -> bool:
    """Whether a dismissal can rest on something: access-log or roster rows, or an answer from the video."""
    for step in trace:
        if not step.get("ok") or not isinstance(step.get("result"), dict):
            continue
        if step["tool"] in VIDEO_TOOLS:
            return True
        if step["tool"] in RECORD_TOOLS and (step["result"].get("count") or step["result"].get("rows")):
            return True
    return False


def apply_rules(candidate: dict, out: TriageVerdict | None, failure: str | None, open_alerts: list[dict],
                neighbors: list[str], trace: list[dict]) -> tuple[dict, list[str]]:
    """The agent's verdict after the hard rules. Returns (verdict dict, names of the rules that fired)."""
    overrides: list[str] = []
    if failure or out is None:
        verdict, priority, linked_to = "escalate", "medium", None
        reason = f"Agent could not finish: {failure or 'no verdict'}. Passed to a person."
        overrides.append("failure")
    else:
        verdict, priority, reason, linked_to = out.verdict, out.priority, out.reason, out.linked_to

    if candidate["kind"] in NEVER_DISMISS and not (verdict == "escalate" and priority == "high"):
        verdict, priority = "escalate", "high"
        reason += SAFETY_NOTES.get(candidate["kind"], SAFETY_NOTE)
        overrides.append("safety rule")

    if verdict == "dismiss" and is_hint(candidate) and not any(
            s["tool"] == "second_look" and s.get("ok") and (s.get("args") or {}).get("camera_id",
                                                                                  candidate["camera_id"])
            == candidate["camera_id"] for s in trace):
        verdict, priority = "escalate", "medium"
        reason += HINT_NOTE
        overrides.append("hint without second look")

    if verdict == "dismiss" and "perception" in candidate and not cited(trace):
        verdict, priority = "escalate", "medium"
        reason += UNCITED_NOTE
        overrides.append("uncited dismissal")

    if verdict == "linked" and is_hint(candidate):  # a hint card stays its own card, checked by a second look
        verdict, priority = "escalate", "medium"
        reason += HINT_LINK_NOTE
        overrides.append("hint linked")

    if verdict == "linked":
        valid = {a["id"] for a in open_alerts if a["candidate"]["camera_id"] in neighbors
                 and not is_hint(a["candidate"])}
        if linked_to not in valid:
            verdict = "escalate"
            reason += BAD_LINK_NOTE
            overrides.append("bad link")

    if verdict != "linked":
        linked_to = None
    final = {"verdict": verdict, "priority": priority, "reason": reason,
             "evidence": evidence_from_trace(trace), "linked_to": linked_to}
    return final, overrides


class AgentTriage:
    """triage(candidate, tools, open_alerts) -> verdict dict, with per-alert stats and run files."""

    def __init__(self, model: str = BRAIN_MODEL, *, run_dir: Path | None = None, request_limit: int = 12,
                 checker_factory: Callable[[str, str], object] | None = None, profile: dict | None = None,
                 choice: providers.Choice | None = None, budget_usd: float | None = None):
        self.choice = choice
        if choice is not None:
            self.provider, model = choice.provider, choice.triage
            brain = providers.brain_model(choice.provider, choice.triage)
            # the instructions name the second-look model, so the agent recognises its answers
            instructions = INSTRUCTIONS.replace(STRONG_MODEL, choice.second_look)
            perception_instructions = PERCEPTION_INSTRUCTIONS.replace(STRONG_MODEL, choice.second_look)
            budget_usd = choice.budget_usd if budget_usd is None else budget_usd
        else:
            self.provider = providers.provider_of(model) or "claude"
            brain, instructions, perception_instructions = model, INSTRUCTIONS, PERCEPTION_INSTRUCTIONS
        self.model = model
        self.profile = profile  # the site profile: names each camera's closed zone in perception tasks
        self.model_id = model.split(":", 1)[1] if ":" in model else model
        self.budget_usd = budget_usd  # None: no cap (as before 5 December)
        self.budget_stops: list[str] = []  # candidates passed to a person because the cap was reached
        self.agent = build_agent(brain, instructions)
        self.perception_agent = build_agent(brain, perception_instructions)  # for candidates with `perception`
        self.run_dir = Path(run_dir) if run_dir else None
        self.request_limit = request_limit
        self.checker_factory = checker_factory or self._default_checker
        self._client = None
        self.stats: dict[str, dict] = {}
        self.last_messages: list = []

    def _default_checker(self, kind: str, tag: str) -> VideoChecker:
        if self.choice is None:  # unchanged: Claude, Haiku then Sonnet
            if self._client is None:  # created on first use, so building AgentTriage needs no key
                import anthropic
                self._client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", "").strip() or None)
            return VideoChecker(self._client, kind, tag=tag)
        if self._client is None:
            self._client = providers.video_client(self.choice.provider)
        return VideoChecker(self._client, kind, tag=tag, default_model=self.choice.video,
                            strong_model=self.choice.second_look, provider=self.choice.provider)

    @property
    def spent_usd(self) -> float:
        """What the agent has spent in this run: brain tokens and every video check."""
        return round(sum(s.get("cost_usd") or 0.0 for s in self.stats.values()), 6)

    def _budget_stop(self, candidate: dict, tools: AgentTools, open_alerts: list[dict]) -> dict:
        """The cap is reached: no model call; the alert goes to a person with the rules applied in code."""
        cid = candidate["candidate_id"]
        camera = tools.site.camera(candidate["camera_id"])
        why = (f"agent budget for this run reached ({self.spent_usd:.4f} of {self.budget_usd:.2f} USD); "
               "no model was called")
        final, overrides = apply_rules(candidate, None, why, open_alerts, list(camera.neighbors), tools.trace)
        final = with_clip(candidate, final, tools)  # no agent, but the guard still gets the clip
        self.budget_stops.append(cid)
        self.stats[cid] = {"requests": 0, "tool_calls": 0, "tool_errors": 0, "second_looks": 0, "video_calls": 0,
                           "overrides": overrides + ["budget"], "video": None, "cost_usd": 0.0, "seconds": 0.0,
                           "provider": self.provider, "models_used": [], "budget_stop": True}
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            (self.run_dir / f"{cid}.json").write_text(json.dumps(
                {"candidate": candidate, "task": None, "output": None, "failure": why, "final": final,
                 "overrides": self.stats[cid]["overrides"], "trace": [], "messages": [],
                 "stats": self.stats[cid]}, indent=1, default=str))
        return final

    def __call__(self, candidate: dict, tools: AgentTools, open_alerts: list[dict]) -> dict:
        if self.budget_usd is not None and self.spent_usd >= self.budget_usd:
            return self._budget_stop(candidate, tools, open_alerts)
        t0 = time.perf_counter()
        cid = candidate["candidate_id"]
        checker = self.checker_factory(candidate["kind"], f"triage:{cid}")
        tools.video_checker = checker
        camera = tools.site.camera(candidate["camera_id"])
        now = tools.recorder.clock.now().strftime("%H:%M:%S")
        zones = closed_zones(self.profile, candidate["camera_id"]) if self.profile is not None else None
        task = task_message(candidate, now, camera, open_alerts, zones)
        deps = TriageDeps(tools)

        out, failure = None, None
        with capture_run_messages() as messages:
            try:
                agent = self.perception_agent if "perception" in candidate else self.agent
                result = agent.run_sync(task, deps=deps,
                                             usage_limits=UsageLimits(request_limit=self.request_limit))
                out = result.output
            except Exception as err:  # noqa: BLE001 - any failure sends the alert to a person
                failure = f"{type(err).__name__}: {err}"[:300]
        self.last_messages = list(messages)

        # Count from the messages, not result.usage, so a failed run is counted too.
        responses = [m for m in messages if isinstance(m, ModelResponse)]
        in_tok = sum(m.usage.input_tokens or 0 for m in responses)
        out_tok = sum(m.usage.output_tokens or 0 for m in responses)
        seconds = time.perf_counter() - t0
        row = log_call(provider=providers.log_name(self.provider), model=self.model_id,
                       input_tokens=in_tok, output_tokens=out_tok,
                       seconds=seconds, tag=f"triage:{cid}:agent", extra={"requests": len(responses)})

        final, overrides = apply_rules(candidate, out, failure, open_alerts, list(camera.neighbors), tools.trace)
        # finished or not, the guard gets a clip: the agent's own, else the default one (G509 rehearsal, 5 Dec)
        final = with_clip(candidate, final, tools)
        self.stats[cid] = {
            "requests": len(responses),
            "tool_calls": len(tools.trace),
            "tool_errors": sum(1 for s in tools.trace if not s["ok"]),
            "second_looks": deps.second_looks,
            "video_calls": getattr(checker, "calls", 0),
            "overrides": overrides,
            "video": first_video_answer(tools.trace, candidate["camera_id"], candidate["kind"]),
            "cost_usd": round((row["cost_usd"] or 0.0) + getattr(checker, "cost_usd", 0.0), 6),
            "seconds": round(seconds, 2),
            "provider": self.provider,
            # the models actually called for this alert: the brain if it answered, then each frame check
            "models_used": ([self.model_id] if responses else []) + list(getattr(checker, "models_used", [])),
        }
        if self.run_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)
            record = {
                "candidate": candidate, "task": task,
                "output": out.model_dump() if out else None, "failure": failure,
                "final": final, "overrides": overrides, "trace": tools.trace,
                "messages": ModelMessagesTypeAdapter.dump_python(self.last_messages, mode="json"),
                "stats": self.stats[cid],
            }
            (self.run_dir / f"{cid}.json").write_text(json.dumps(record, indent=1, default=str))
        return final
