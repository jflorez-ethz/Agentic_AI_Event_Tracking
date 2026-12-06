// Everything in the alert panel for one card at replay time t (brief, section 6).
// Pure, like stateAt: it reads the run model and the session lines up to t, and nothing else.
import { cardsAt, SENT, STANDING_WORD, ZONE_KINDS, type CardAt } from "./stateAt";
import { clock, lowerFirst, span, spanTenths, weekday } from "./time";
import type { Alert, FromClip, LifeStep, LogEntry, NearbyLine, PanelState, PartStep, RunModel, SessionEvent } from "./types";

const TOOL_WORDS: Record<string, string> = {
  roster: "the roster", access_log: "the badge log", procedures: "the procedures", ask_video: "the clip",
  second_look: "the clip",
};
const WHAT_WORDS: Record<string, string> = { real: "as a real incident", false_alarm: "as a false alarm", confirm: "" };

function listed(words: string[]): string {
  return words.length ? words.slice(0, -1).join(", ") + (words.length > 1 ? " and " : "") + words[words.length - 1] : "";
}

/** "the roster, the badge log and the clip", in the order the agent read them. */
export function toolWords(tools: string[]): string {
  return listed([...new Set(tools.map((tool) => TOOL_WORDS[tool]).filter(Boolean))]);
}

const lowerWord = (standing: string) => STANDING_WORD[standing as keyof typeof STANDING_WORD].toLowerCase();

// ---- the lifeline: three steps at the top of the panel --------------------------------------------------

export function lifeline(model: RunModel, a: Alert, t: number): LifeStep[] {
  const at = (s: number) => clock(model, s);
  const steps: LifeStep[] = [{ at: at(a.first_seen), text: "Camera first saw it" }];
  const gap = span(a.detected_at - a.first_seen);
  if (a.path === "hint") {
    steps.push({ at: at(a.detected_at), text: `Sent to the agent, ${gap} later` });
    const took = spanTenths(a.agent?.s ?? a.resolved_at - a.detected_at);
    steps.push(a.standing === "not_confirmed"
      ? { at: at(a.resolved_at), text: `Not confirmed by the agent, ${took} later` }
      : { at: at(a.resolved_at), text: `On your screen, ${took} later` });
    return steps;
  }
  if (a.path === "shown" && !ZONE_KINDS.includes(a.kind)) {
    steps.push({ at: at(a.detected_at), text: `On your screen, ${gap} later, before any check` });
    if (a.agent && a.agent.context_at !== null) {
      if (t < a.agent.context_at) steps.push({ at: "Now", text: "The agent is adding context" });
      else if (a.agent.failed) steps.push({ at: at(a.agent.context_at), text: "The agent did not answer" });
      else steps.push({ at: at(a.agent.context_at), text: `Agent added context, ${spanTenths(a.agent.s)} later` });
    }
    return steps;
  }
  steps.push({ at: at(a.detected_at), text: `Shown to you as a pre-alert, ${gap} later` });
  if (a.marks.always_alert) steps.push({ at: at(a.detected_at), text: `High at once, by rule ${a.marks.always_alert.id}` });
  else if (a.rule) steps.push({ at: at(a.resolved_at), text: `Explained by rule ${a.rule.id} at once, no agent call` });
  else if (t < a.resolved_at) steps.push({ at: "Now", text: "Being checked by the agent" });
  else if (a.standing === "explained") steps.push({ at: at(a.resolved_at), text: `Explained by the agent, ${spanTenths(a.agent?.s ?? 0)} later` });
  else steps.push({ at: at(a.resolved_at), text: `${STANDING_WORD[a.standing]} after the agent's check, ${spanTenths(a.agent?.s ?? 0)} later` });
  return steps;
}

// ---- the log of this alert: one entry per event, each led by its kind -------------------------------------

interface Row { s: number; n: number; entry: LogEntry }

function alertRows(a: Alert, t: number, first: boolean, add: (s: number, lead: string, text: string) => void) {
  const title = lowerFirst(a.title);
  const read = toolWords(a.agent?.tools ?? []);
  const took = spanTenths(a.agent?.s ?? 0);
  if (a.path === "hint") {
    if (a.resolved_at > t) return; // a hint is not a pre-alert: nothing is shown before the agent's result
    add(a.first_seen, "Camera hint.", a.piece_s ? `A ${a.piece_s}-second piece is flagged as an object hint.` : "A piece is flagged as an object hint.");
    const waited = a.piece_s ? a.detected_at - a.first_seen - a.piece_s : 0;
    add(a.detected_at, "Sent to the agent,", waited > 0 ? `after a ${span(waited)} wait to see what followed.` : `${span(a.detected_at - a.first_seen)} later.`);
    if (a.standing === "not_confirmed") add(a.resolved_at, "Not confirmed by the agent", `and shown on your screen, marked. ${a.video ? a.video.text : ""}`.trim());
    else add(a.resolved_at, first ? "Alert shown" : "Follow-up shown", `on your screen: ${lowerWord(a.standing)}, ${title}.`);
    return;
  }
  if (a.first_seen <= t) add(a.first_seen, first ? "Camera first saw it." : "Camera first saw it again.", "");
  if (a.detected_at > t) return;
  add(a.detected_at, first ? "Pre-alert" : "Follow-up pre-alert", `from the camera: ${title}.`);
  if (a.person_check) add(a.detected_at, "Label:", `person check ${a.person_check.replace("_", " ")}.`);
  if (a.path === "shown") {
    if (a.marks.always_alert) add(a.detected_at, "Alert shown at once", `by rule ${a.marks.always_alert.id}: ${lowerWord(a.standing)}.`);
    else add(a.detected_at, "Alert shown at once:", `${lowerWord(a.standing)}. Nothing was checked first.`);
    if (a.agent && a.agent.context_at !== null && a.agent.context_at <= t) {
      if (a.agent.failed) add(a.agent.context_at, "The agent did not answer.", "The alert stays with you.");
      else add(a.agent.context_at, "Agent added context,", `${took} later. ${read ? `It read ${read}.` : "It read no record."}`);
    }
    return;
  }
  if (a.resolved_at > t) return;
  const as = first ? "" : ` on this card, as ${a.id}`;
  if (a.rule) {
    add(a.resolved_at, first ? `Explained by rule ${a.rule.id}` : "Follow-up explained", first
      ? `and shown on your screen, marked. ${a.rule.cited}` : `on this card, as ${a.id}, by rule ${a.rule.id}.`);
  } else if (a.standing === "explained") {
    const found = a.checks.filter((c) => c.mark === "found").map((c) => `${c.label}: ${c.note}`).join(" ");
    add(a.resolved_at, first ? "Explained by the agent" : "Follow-up explained", first
      ? `and shown on your screen, marked. ${found}`.trim() : `on this card, as ${a.id}, by the agent.`);
  } else {
    const how = a.agent?.failed ? "The agent did not answer." : read ? `The agent read ${read} ${first ? "first" : "again"}, ${took}.` : `The agent read no record, ${took}.`;
    add(a.resolved_at, first ? "Alert shown:" : "Follow-up shown", first ? `${lowerWord(a.standing)}. ${how}` : `${as.trim()}. ${how}`);
  }
}

export function alertLog(model: RunModel, c: CardAt, t: number, front: number): LogEntry[] {
  const rows: Row[] = [];
  const add = (s: number, lead: string, text: string) => rows.push({ s, n: rows.length, entry: { at: clock(model, s), lead, text } });
  c.card.alerts.forEach((a, i) => alertRows(a, t, i === 0, add));

  const ordinal = ["Second", "Third", "Fourth", "Fifth"];
  c.card.attached.filter((x) => x.at <= t).forEach((x, i) =>
    add(x.at, `${ordinal[i] ?? "Another"} camera alert`, `joined this card${x.sentence ? `: ${lowerFirst(x.sentence)}` : "."}`));

  // Camera updates: one entry per second with an update, up to five; more are one entry with the last sentence.
  const updates = c.card.updates.filter((u) => u.at <= t);
  const seconds = [...new Set(updates.map((u) => u.at))];
  if (seconds.length > 5) {
    const said = [...updates].reverse().find((u) => u.sentence);
    const last = updates[updates.length - 1];
    add(updates[0].at, `${updates.length} camera updates`, `until ${clock(model, last.at)}.${said ? ` The last with a sentence, ${clock(model, said.at)}: ${lowerFirst(said.sentence!)}` : ""}`);
  } else {
    for (const s of seconds) {
      const said = [...updates].reverse().find((u) => u.at === s && u.sentence);
      add(s, "Camera update.", said?.sentence ?? "");
    }
  }

  for (const e of c.events) {
    const by = e.by ? ` by ${e.by}` : "";
    if (e.type === "opened") add(e.t, "Opened", `${by.trim()}.`.replace(/^\.$/, ""));
    else if (e.type === "acknowledged") add(e.t, "Acknowledged", `${by.trim()}.`.replace(/^\.$/, ""));
    else if (e.type === "closed") add(e.t, "Closed", `${[WHAT_WORDS[e.what ?? ""], by.trim()].filter(Boolean).join(" ")}: ${closeReason(e)}.`.replace(/^: /, ""));
    else if (e.type === "reopened") add(e.t, "Not right:", `treated as an alert${by}. Reason: ${e.reason ?? ""}.`);
  }
  const out = rows.sort((a, b) => a.s - b.s || a.n - b.n).map((r) => r.entry);

  if (t < front) out.push({ at: "Later", lead: "", text: `Not shown while you are looking back at ${clock(model, t)}.`, todo: true });
  else if (c.now.bay === "closed") { /* nothing is left to do */ }
  else if (c.now.standing === "checking") out.push({ at: "Next", lead: "", text: "The agent's result is not in yet.", todo: true });
  else if (!SENT.includes(c.now.standing)) out.push({ at: "Next", lead: "", text: "Waiting for a person: confirm and close, or treat as an alert.", todo: true });
  else if (c.now.bay === "ack") out.push({ at: "Next", lead: "", text: "Not closed yet.", todo: true });
  else out.push({ at: "Next", lead: "", text: "Not acknowledged yet. Not closed.", todo: true });
  return out;
}

export function closeReason(e: SessionEvent): string {
  const reason = (e.reason ?? "").replace(/\.$/, "");
  return e.note ? `${reason} (${e.note.replace(/\.$/, "")})` : reason;
}

// ---- nearby: the gap and the place, never a verdict -------------------------------------------------------

function standingWords(o: CardAt, sameCamera: boolean): string {
  const { now } = o;
  if (now.bay === "closed") return "closed";
  if (now.bay === "ack") return "acknowledged";
  if (now.standing === "checking") return "being checked";
  if (now.standing === "explained") return o.lead.rule ? `explained by rule ${o.lead.rule.id}` : "explained by the agent";
  if (now.standing === "not_confirmed") return "not confirmed by the agent";
  return sameCamera && now.waiting !== null ? `not acknowledged, waiting ${span(now.waiting)}` : "not acknowledged";
}

export function nearby(model: RunModel, byId: Map<string, CardAt>, c: CardAt, t: number): PanelState["nearby"] {
  const camera = model.cameras.find((cam) => cam.id === c.card.camera);
  const next = camera?.neighbors ?? [];
  const mine = c.card.alerts[0].detected_at;
  const lines: (NearbyLine & { gap: number })[] = [];
  for (const o of byId.values()) {
    if (o.card.id === c.card.id) continue;
    const same = o.card.camera === c.card.camera;
    if (!same && !next.includes(o.card.camera)) continue;
    const gap = o.card.alerts[0].detected_at - mine;
    if (Math.abs(gap) > model.nearby_window_s) continue;
    const title = o.card.alerts[0].title;
    lines.push({
      card: o.card.id, gap: Math.abs(gap),
      lead: `${span(Math.abs(gap))} ${gap < 0 ? "earlier" : "later"}, ${same ? "this camera" : "next camera"}.`,
      text: same ? `${o.card.id} ${title}, ${standingWords(o, true)}.`
        : `${o.card.id} ${o.card.camera} ${o.card.area}, ${lowerFirst(title)}, ${standingWords(o, false)}.`,
    });
  }
  lines.sort((a, b) => a.gap - b.gap || a.card.localeCompare(b.card));
  const reports = model.cards.filter((k) => k.camera === c.card.camera)
    .flatMap((k) => [...k.updates.filter((u) => u.report).map((u) => u.at), ...k.attached.map((x) => x.at), ...k.alerts.map((a) => a.detected_at)])
    .filter((s) => s <= t);
  const minutes = Math.round(model.nearby_window_s / 60);
  return {
    lines: lines.map(({ card, lead, text }) => ({ card, lead, text })),
    last: lines.length && reports.length ? `This camera's last report: ${clock(model, Math.max(...reports))}.` : null,
    none: lines.length ? null : `Nothing else on this camera in the last ${minutes} minutes.${next.length ? "" : " No camera is next to this one."}`,
  };
}

// ---- the panel ------------------------------------------------------------------------------------------

/** The reasons for no still that a frame of the clip may stand in for: not a source that is off, not hidden. */
const FILLED = ["missing", "unplayable"];

/** The line under a frame taken from the clip. `used`: the seconds into the clip it was taken at. */
export function frameNote(from: FromClip, used: number): string {
  const clip = from.own ? "the camera's own recording" : "the clip";
  if (from.seek !== null && used === from.seek) return `A frame from ${clip} at ${from.moment}.`;
  if (from.first !== null) return `A frame from ${clip} at ${from.first}, its first picture.`;
  return `A frame from the start of ${clip}.`;
}

/** How far into a clip a moment of the run is: null when the clip's start is not known or is after the moment. */
export function momentIn(clip: { start?: number | null }, at: number): number | null {
  if (clip.start === null || clip.start === undefined || at < clip.start) return null;
  return at - clip.start;
}

function figures(model: RunModel, c: CardAt, t: number): PanelState["figures"] {
  const { card } = c, first = card.alerts[0], m = card.media;
  let stillLead = first.hint ? "The camera saw (object hint)." : "The camera saw.", said = first.saw ?? "";
  if (first.person_check === "not_confirmed") { stillLead = "The camera saw"; said = "movement in the closed zone. Its person check did not confirm a person."; }
  else if (first.person_check === "confirmed") said = `${said} Its person check confirmed a person.`.trim();
  const video = c.lead.video ?? first.video;
  const lastUpdate = [...card.updates].reverse().find((u) => u.at <= t && u.sentence);
  let clipLabel: string, clipLead: string, clipText: string;
  if (video && (video.from !== null)) {
    clipLabel = `${card.camera}, ${clock(model, video.from)}${video.to !== null ? ` to ${clock(model, video.to)}` : ""}`;
    clipLead = video.tool === "second_look" ? "Second look at the clip." : "The agent asked the clip.";
    clipText = video.text;
  } else {
    clipLabel = `${card.camera}, from ${clock(model, m.clip.from)}`;
    clipLead = lastUpdate ? `Latest camera report, ${clock(model, lastUpdate.at)}.` : "The camera's own recording.";
    clipText = lastUpdate?.sentence ?? "";
  }
  return {
    still: {
      label: `${card.camera} at ${clock(model, m.still.at)}, the place the camera flagged`, lead: stillLead, text: said, ok: m.still.ok, reason: m.still.reason,
      // no still but a clip that plays: a frame of the clip, at the time the camera flagged, takes its place
      fromClip: !m.still.ok && FILLED.includes(m.still.reason ?? "missing") && m.clip.ok
        ? { seek: momentIn(m.clip, m.still.at), moment: clock(model, m.still.at), first: m.clip.start === null || m.clip.start === undefined ? null : clock(model, m.clip.start), own: m.clip.own ?? false }
        : null,
    },
    clip: { label: clipLabel, lead: clipLead, text: clipText, ok: m.clip.ok, reason: m.clip.reason, seek: momentIn(m.clip, m.still.at) },
    credit: m.credit,
  };
}

export function panelFor(model: RunModel, byId: Map<string, CardAt>, c: CardAt, t: number, front: number = t): PanelState {
  const { card, now, lead } = c;
  const at = (s: number) => clock(model, s);
  const back = t < front;
  const first = card.alerts[0];
  const sent = SENT.includes(now.standing);
  const mode: PanelState["mode"] = now.bay === "closed" ? "closed" : now.standing === "checking" ? "checking" : sent ? "alert" : "explained";
  const noTarget = card.group === "zone" ? "No target for a closed-zone alert" : "No target for this alert";
  const target = card.target_s !== null ? `Target: acknowledge within ${card.target_s} s` : noTarget;

  let pill: PanelState["pill"], pillNote: string;
  if (now.bay === "closed" && now.closed) {
    pill = { text: `Closed${now.closed.by ? ` by ${now.closed.by}` : ""} at ${at(now.closed.at)}`, inverse: true }; pillNote = now.closed.reason;
  } else if (now.bay === "ack" && now.acknowledged) {
    pill = { text: `Acknowledged${now.acknowledged.by ? ` by ${now.acknowledged.by}` : ""} at ${at(now.acknowledged.at)}`, inverse: true }; pillNote = "Not closed";
  } else if (mode === "checking") {
    pill = { text: `Pre-alert, being checked since ${at(now.since)}`, inverse: false }; pillNote = noTarget;
  } else if (mode === "explained") {
    pill = { text: `Waiting for a person to close it, ${span(now.waiting ?? 0)}${back ? " at that time" : ""}`, inverse: false }; pillNote = noTarget;
  } else {
    pill = { text: `Not acknowledged, waiting ${span(now.waiting ?? 0)}${back ? " at that time" : ""}`, inverse: false }; pillNote = target;
  }

  // Your part
  const instructions = c.open.filter((a) => a.marks.instruction).map((a) => `Instruction from rule ${a.marks.instruction!.id}: ${a.marks.instruction!.text}`);
  const notes = c.open.filter((a) => a.marks.look).map((a) =>
    `Rule ${a.marks.look!.id} asks the video a question about this alert. What you see is the recorded result. The rule's effect needs a new agent run, which is a paid run of about $0.05 started from the terminal.`);
  const acting = !back && now.bay !== "closed";
  const blocked = now.pending.length ? "Close is off until the agent's result is in." : null;
  const can = {
    acknowledge: acting && now.bay === "open" && mode !== "explained",
    close: acting && mode === "alert" && !blocked,
    confirm: acting && mode === "explained" && !blocked,
    notRight: acting && mode === "explained" && !blocked,
  };
  let partLead = card.procedure.lead, partText = card.procedure.text, fine: string | null = null;
  const steps: PartStep[] = [];
  if (mode === "explained") {
    if (lead.rule) { partLead = `Rule ${lead.rule.id} says:`; partText = lead.rule.words; }
    else if (now.standing === "not_confirmed") { partLead = "The agent did not confirm it"; partText = "after a second look at the clip."; }
    else { partLead = "The agent explained it"; partText = `from ${toolWords(lead.agent?.tools ?? []) || "the records"}.`; }
    steps.push(lead.rule
      ? { done: true, lead: "Explained", text: `by rule ${lead.rule.id} at ${at(now.since)}`, rule: lead.rule.id, buttons: [] }
      : { done: true, lead: now.standing === "not_confirmed" ? "Not confirmed" : "Explained", text: `by the agent at ${at(now.since)}`, buttons: [] });
    steps.push({ done: false, lead: "Check the explanation,", text: "then answer", buttons: ["confirm", "not_right"] });
    fine = "Confirm and close records your name and the reason “Explanation confirmed”. Not right asks you for a reason and moves this card up as an alert.";
  } else {
    steps.push({ done: true, lead: "Shown to you", text: mode === "checking" ? `as a pre-alert at ${at(now.since)}` : `at ${at(now.since)}`, buttons: [] });
    steps.push(now.acknowledged
      ? { done: true, lead: "Acknowledged", text: `${now.acknowledged.by ? `by ${now.acknowledged.by} ` : ""}at ${at(now.acknowledged.at)}`, buttons: [] }
      : { done: false, lead: "Acknowledge,", text: "to say you are on it", buttons: ["acknowledge"] });
    steps.push(now.closed
      ? { done: true, lead: "Closed", text: `${now.closed.by ? `by ${now.closed.by} ` : ""}at ${at(now.closed.at)}: ${now.closed.reason}`, buttons: [] }
      : { done: false, lead: "Close,", text: "with your name and a reason", buttons: ["close"] });
  }

  const zoneCard = ZONE_KINDS.includes(first.kind);
  const byRule = c.arrived.some((a) => a.rule);
  const suggest = zoneCard && !byRule && !back && model.run.rules_on && now.bay !== "closed" ? {
    camera: card.camera, area: card.area, kind: first.kind, title: first.title, at: first.first_seen,
    fine: `Opens New rule with ${card.camera}, ${lowerFirst(first.title)} and ${weekday(model, first.first_seen)} ${at(first.first_seen).slice(0, 5)} filled in, and saves it as a draft.`,
  } : null;

  // an open object card on this camera that was raised again: offer to close it with the same reason
  const twin = card.group === "object" ? [...byId.values()].find((o) =>
    o.card.id !== card.id && o.card.camera === card.camera && o.card.group === "object" && o.now.bay !== "closed" && SENT.includes(o.now.standing)) : undefined;

  return {
    card: card.id, title: first.title, camera: card.camera, area: card.area,
    standing: now.standing, word: STANDING_WORD[now.standing], mode, pill, pillNote,
    lifeline: lifeline(model, first, t),
    part: { lead: partLead, text: partText, instructions, notes, steps, fine, off: back ? "Off while looking back. Return to the front to act." : null },
    can, closeBlocked: blocked,
    closedLine: now.bay === "closed" && now.closed
      ? `Closed ${now.closed.by ? `by ${now.closed.by} ` : ""}at ${at(now.closed.at)}: ${closeReason({ ...now.closed, type: "closed", replay_time: "" })}.`
      : null,
    checkedIntro: now.reopened ? null : lead.checked_intro,
    checks: [...lead.extra_checks, ...lead.checks],
    nearby: nearby(model, byId, c, t),
    figures: figures(model, c, t),
    rule: lead.rule && mode === "explained" ? { id: lead.rule.id, name: lead.rule.name, words: lead.rule.words } : null,
    log: alertLog(model, c, t, front),
    suggest, sameCamera: twin ? twin.card.id : null,
  };
}

/** The panel of one card at t, or null when the card is not on screen then. */
export function panelAt(model: RunModel, events: SessionEvent[], t: number, cardId: string, front: number = t): PanelState | null {
  const byId = cardsAt(model, events, t);
  const c = byId.get(cardId);
  return c ? panelFor(model, byId, c, t, front) : null;
}
