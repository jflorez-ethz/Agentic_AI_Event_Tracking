// The state function: what is on screen at replay time t.
//
//   stateAt(model, events, t, open?)
//
// `model` is the run model from the server, `events` are the lines of session.jsonl, `t` is a whole number of
// seconds since the run start. It is used with t = the front, and with an earlier t when looking back: lines
// later than t are not read, so looking back shows the screen exactly as it was. It is pure: the same three
// values always give the same screen. Nothing here knows about React, the clock or the server.
import { panelFor } from "./panel";
import { clock, span, toS } from "./time";
import type {
  Alert, CameraNote, Card, CardNow, Group, GroupKey, Lane, NewHigh, RunModel, ScreenState, SecondPart,
  SessionEvent, Standing, StandingNow, Strip, TimelineMark,
} from "./types";

export const RANK: Record<Standing, number> = { high: 3, medium: 2, low: 1, explained: 0, not_confirmed: 0 };
export const STANDING_WORD: Record<StandingNow, string> = {
  high: "High", medium: "Medium", low: "Low", explained: "Explained by records",
  not_confirmed: "Not confirmed by the agent", checking: "Being checked",
};
export const GROUP_NAME: Record<GroupKey, string> = {
  risk: "People at risk", zone: "Closed zones", object: "Objects", explained: "Explained by records",
  not_confirmed: "Not confirmed by the agent",
};
const GROUP_ORDER: GroupKey[] = ["risk", "zone", "object", "explained", "not_confirmed"];
const SUMMARY_ORDER: StandingNow[] = ["high", "medium", "low", "checking", "explained", "not_confirmed"];
const SUMMARY_WORD: Record<StandingNow, string> = {
  high: "high", medium: "medium", low: "low", checking: "being checked", explained: "explained by records",
  not_confirmed: "not confirmed by the agent",
};
export const ZONE_KINDS = ["after_hours_person", "after_hours_activity"];
const CONTEXT_TOOLS = ["access_log", "roster", "procedures", "ask_video", "second_look"];
const GUARD_EVENTS = ["opened", "acknowledged", "closed", "reopened"];
export const NOT_CONFIRMED_SENTENCE = "Movement in the zone. The camera's person check did not confirm a person.";
export const SENT: StandingNow[] = ["high", "medium", "low"];

export interface Timed extends SessionEvent { t: number; n: number }

/** The session lines up to t, each with its time in seconds and its place in the log. */
export function timed(model: RunModel, events: SessionEvent[], t: number): Timed[] {
  return events.map((e, n) => ({ ...e, t: toS(model, e.replay_time), n })).filter((e) => e.t <= t);
}

/** When an alert is first on screen: an object hint only once the agent has looked, any other at the camera's time. */
export const arrivesAt = (a: Alert) => (a.path === "hint" ? a.resolved_at : a.detected_at);

/** The priority of an alert's kind, for an alert a person said was not explained: closed zone high, object medium. */
export const kindPriority = (a: Alert): Standing => (a.kind === "unattended_object" ? "medium" : "high");

/** An open alert that has its standing: from the run, or from "Not right, treat as an alert". */
export interface Resolved { alert: Alert; standing: Standing; at: number; reopened: boolean }

/** One card at t, with its alerts as objects. panel.ts reads this too. */
export interface CardAt {
  card: Card; now: CardNow;
  arrived: Alert[]; open: Alert[]; resolved: Resolved[]; lead: Alert; latest: Alert;
  events: Timed[];
}

export function cardAt(card: Card, all: Timed[], t: number): CardAt | null {
  const arrived = card.alerts.filter((a) => arrivesAt(a) <= t);
  if (!arrived.length) return null;
  const events = all.filter((e) => e.card === card.id);

  const closedIds = new Set<string>();
  const reopenedAt = new Map<string, number>();
  let lastClose: Timed | null = null, lastTurn = -1;
  for (const e of events) {
    if (e.type === "closed") {
      const ids = e.alerts ?? card.alerts.filter((a) => arrivesAt(a) <= e.t).map((a) => a.id);
      ids.forEach((id) => closedIds.add(id));
      lastClose = e; lastTurn = e.n;
    } else if (e.type === "reopened") {
      (e.alerts ?? []).forEach((id) => reopenedAt.set(id, e.t));
      lastTurn = e.n;
    }
  }

  const open = arrived.filter((a) => !closedIds.has(a.id));
  const resolved: Resolved[] = [];
  const pending: Alert[] = [];
  for (const a of open) {
    const again = reopenedAt.get(a.id);
    if (again !== undefined && RANK[a.standing] === 0) resolved.push({ alert: a, standing: kindPriority(a), at: again, reopened: true });
    else if (a.resolved_at <= t) resolved.push({ alert: a, standing: a.standing, at: a.resolved_at, reopened: false });
    else pending.push(a);
  }

  let standing: StandingNow, since: number, lead: Alert;
  if (!open.length) { // closed: what it was when it was closed
    const last = arrived[arrived.length - 1];
    standing = last.standing; since = lastClose ? lastClose.t : last.resolved_at; lead = arrived[0];
  } else if (!resolved.length) {
    standing = "checking"; lead = open[0]; since = Math.min(...open.map((a) => a.detected_at));
  } else {
    const top = Math.max(...resolved.map((r) => RANK[r.standing]));
    const first = resolved.filter((r) => RANK[r.standing] === top).reduce((a, b) => (b.at < a.at ? b : a));
    standing = first.standing; since = first.at; lead = first.alert;
  }
  const latest = resolved.length
    ? resolved.reduce((a, b) => (b.alert.resolved_at >= a.alert.resolved_at ? b : a)).alert
    : (open.length ? open[open.length - 1] : arrived[arrived.length - 1]);

  // An acknowledge is for a sent alert or a pre-alert being checked. A card that is explained, or not confirmed,
  // is never "acknowledged": it waits in the first bay until a person answers it.
  const canAck = standing === "checking" || SENT.includes(standing);
  const acks = events.filter((e) => e.type === "acknowledged" && e.n > lastTurn);
  const ack = open.length && canAck && acks.length ? acks[acks.length - 1] : null;
  const bay = !open.length ? "closed" : ack ? "ack" : "open";
  const waiting = open.length && standing !== "checking" ? t - since : null;
  const overdue = bay === "open" && SENT.includes(standing) && card.target_s !== null && waiting !== null && waiting > card.target_s;
  const group: GroupKey = standing === "explained" || standing === "not_confirmed" ? standing : card.group;

  const now: CardNow = {
    card: card.id, bay, standing, since, waiting, overdue, lead: lead.id,
    arrived: arrived.map((a) => a.id), open: open.map((a) => a.id), pending: pending.map((a) => a.id),
    reopened: resolved.some((r) => r.reopened),
    acknowledged: ack ? { at: ack.t, by: ack.by ?? null } : null,
    closed: !open.length && lastClose
      ? { at: lastClose.t, by: lastClose.by ?? null, what: lastClose.what ?? "", reason: lastClose.reason ?? "", note: lastClose.note ?? "" }
      : null,
    group,
  };
  return { card, now, arrived, open, resolved, lead, latest, events };
}

/** Every card that is on screen at t, by id. */
export function cardsAt(model: RunModel, events: SessionEvent[], t: number): Map<string, CardAt> {
  const all = timed(model, events, t);
  const out = new Map<string, CardAt>();
  for (const card of model.cards) {
    const at = cardAt(card, all, t);
    if (at) out.set(card.id, at);
  }
  return out;
}

// ---- the strip ------------------------------------------------------------------------------------------

/** The source of an explanation, as the strip and the panel say it. */
export function sourceOf(a: Alert, standing: StandingNow): { text: string; rule?: string } | null {
  if (standing === "explained") return a.rule ? { text: `By rule ${a.rule.id}.`, rule: a.rule.id } : { text: "By the agent's check." };
  if (standing === "not_confirmed") return { text: "By the agent's second look." };
  return null;
}

/** "2 camera alerts, the last at 13:53:09." or nothing when the card holds one alert. */
export function countLine(model: RunModel, c: CardAt, t: number): string | null {
  const times = [...c.resolved.map((r) => r.alert.resolved_at), ...c.card.attached.filter((x) => x.at <= t).map((x) => x.at)];
  if (times.length < 2) return null;
  const first = Math.min(...times), last = Math.max(...times);
  return last > first ? `${times.length} camera alerts, the last at ${clock(model, last)}.` : `${times.length} camera alerts.`;
}

/** The camera's own sentence for the card's latest alert. */
export function cameraSentence(a: Alert): string | null {
  return a.person_check === "not_confirmed" ? NOT_CONFIRMED_SENTENCE : a.sentence;
}

/** The one wide cell that stands in for the three checks, or null when the checks are shown. */
export function wideCell(c: CardAt, t: number): { text: string; busy: boolean } | null {
  const a = c.lead;
  if (c.now.standing === "checking") return { text: "Shown as a pre-alert. The agent is checking the records.", busy: true };
  if (c.now.reopened) return null;
  if (a.path === "shown") {
    if (a.marks.always_alert) return { text: `Shown at once. Rule ${a.marks.always_alert.id} always sends this alert to the guard.`, busy: false };
    if (a.agent && a.agent.context_at !== null && t < a.agent.context_at) return { text: "Shown at once. The agent is adding context.", busy: true };
    if (!a.agent || a.agent.failed) return { text: "The agent did not answer. Shown without a check.", busy: false };
    if (!a.agent.tools.some((tool) => CONTEXT_TOOLS.includes(tool))) return { text: "Shown at once. No records were checked.", busy: false };
    return null;
  }
  if (a.agent?.failed) return { text: "The agent did not answer. Shown without a check.", busy: false };
  return null;
}

function strip(model: RunModel, c: CardAt, t: number, open: string | undefined, again: string | null): Strip {
  const { card, now } = c;
  const second: SecondPart[] = [];
  if (again) second.push({ kind: "again", text: again });
  const source = sourceOf(c.lead, now.standing);
  if (source) second.push({ kind: "source", ...source });
  const count = countLine(model, c, t);
  if (count) second.push({ kind: "count", text: count });
  const sentence = cameraSentence(c.latest);
  if (sentence) second.push({ kind: "sentence", text: sentence });

  const cell = wideCell(c, t);
  const title = card.alerts[0].title;
  let strong: string, fact: string;
  if (now.bay === "ack" && now.acknowledged) {
    strong = "Acknowledged"; fact = [clock(model, now.acknowledged.at), now.acknowledged.by].filter(Boolean).join(", ");
  } else if (now.standing === "checking") {
    strong = "Pre-alert"; fact = `since ${clock(model, now.since)}`;
  } else {
    strong = span(now.waiting ?? 0); fact = `since ${clock(model, now.since)}`;
  }
  return {
    card: card.id, title, camera: card.camera, area: card.area,
    label: `Open ${card.id}: ${title}, ${card.camera} ${card.area}`,
    standing: now.standing, word: STANDING_WORD[now.standing], strong, fact, overdue: now.overdue,
    second: second.slice(0, 2), cell, checks: cell ? null : c.lead.checks,
    again: again !== null, dashed: now.standing === "explained" || now.standing === "not_confirmed",
    selected: card.id === open,
  };
}

const byWaiting = (a: CardAt, b: CardAt) =>
  Number(a.now.standing === "checking") - Number(b.now.standing === "checking") || a.now.since - b.now.since || a.card.id.localeCompare(b.card.id);

/** The first bay in its groups. An object strip hangs under an earlier open object strip of the same camera. */
function groupsOf(model: RunModel, cards: CardAt[], t: number, open: string | undefined): Group[] {
  const out: Group[] = [];
  for (const key of GROUP_ORDER) {
    const members = cards.filter((c) => c.now.bay === "open" && c.now.group === key).sort(byWaiting);
    if (!members.length) continue;
    const strips: Strip[] = [];
    if (key !== "object") {
      members.forEach((c) => strips.push(strip(model, c, t, open, null)));
    } else {
      const camTime = (c: CardAt) => c.card.alerts[0].detected_at;
      const parentOf = (c: CardAt) => members
        .filter((o) => o !== c && o.card.camera === c.card.camera && camTime(o) < camTime(c))
        .sort((a, b) => camTime(a) - camTime(b))[0];
      for (const c of members.filter((m) => !parentOf(m))) {
        strips.push(strip(model, c, t, open, null));
        for (const child of members.filter((m) => parentOf(m) === c)) {
          strips.push(strip(model, child, t, open, `Again on this camera, ${span(camTime(child) - camTime(c))} later.`));
        }
      }
    }
    out.push({ key, name: GROUP_NAME[key], strips });
  }
  return out;
}

function summaryOf(cards: CardAt[]): string {
  const first = cards.filter((c) => c.now.bay === "open");
  return SUMMARY_ORDER
    .map((s) => [first.filter((c) => c.now.standing === s).length, SUMMARY_WORD[s]] as const)
    .filter(([n]) => n > 0).map(([n, word]) => `${n} ${word}`).join(", ");
}

// ---- the timeline ---------------------------------------------------------------------------------------

const SHAPE: Record<Standing, TimelineMark["shape"]> = { high: "triangle", medium: "diamond", low: "diamond", explained: "ring", not_confirmed: "ring" };

/** One mark per card at the time it got its priority or its explanation; the next card ahead is dashed. */
export function marksAt(model: RunModel, t: number): TimelineMark[] {
  const marks: TimelineMark[] = [];
  let ahead: Card | null = null;
  for (const card of model.cards) {
    if (card.appears_at > t) {
      if (!ahead || card.appears_at < ahead.appears_at) ahead = card;
      continue;
    }
    const got = card.alerts.filter((a) => arrivesAt(a) <= t && a.resolved_at <= t).sort((a, b) => a.resolved_at - b.resolved_at)[0];
    marks.push(got ? { card: card.id, at: got.resolved_at, shape: SHAPE[got.standing] } : { card: card.id, at: card.appears_at, shape: "hollow" });
  }
  if (ahead) marks.push({ card: ahead.id, at: ahead.alerts[0].resolved_at, shape: "dashed" });
  return marks.sort((a, b) => a.at - b.at || a.card.localeCompare(b.card));
}

function notesAt(model: RunModel, t: number): CameraNote[] {
  const out: CameraNote[] = [];
  for (const cam of model.cameras) {
    const inside = (spans: [number, number][]) => spans.find(([from, to]) => from <= t && t < to);
    const degraded = inside(cam.degraded), blind = inside(cam.not_judged);
    if (degraded) out.push({ camera: cam.id, area: cam.area, state: "degraded", since: degraded[0] });
    else if (blind) out.push({ camera: cam.id, area: cam.area, state: "not judged", since: blind[0] });
  }
  return out;
}

function lanesAt(model: RunModel, marks: TimelineMark[], notes: CameraNote[], t: number, open: string | undefined): Lane[] {
  const openCamera = model.cards.find((c) => c.id === open)?.camera;
  return model.cameras.map((cam) => {
    const cards = model.cards.filter((c) => c.camera === cam.id);
    const mine = marks.filter((m) => cards.some((c) => c.id === m.card));
    const bars: Lane["bars"] = [], leads: Lane["leads"] = [], ticks: number[] = [];
    for (const card of cards) {
      if (card.appears_at > t) continue;
      const mark = mine.find((m) => m.card === card.id);
      const later = [...card.updates.map((u) => u.at), ...card.attached.map((a) => a.at), ...card.alerts.map((a) => a.resolved_at)].filter((x) => x <= t);
      const from = mark ? mark.at : card.appears_at, to = Math.max(from, ...later);
      if (to > from) bars.push({ from, to, dashed: mark?.shape === "ring" });
      const first = card.alerts[0];
      if (first.path === "hint" && first.first_seen < card.appears_at) leads.push({ from: first.first_seen, to: card.appears_at });
      card.alerts.filter((a) => a.follow_up && a.resolved_at <= t).forEach((a) => ticks.push(a.resolved_at));
    }
    const note = notes.find((n) => n.camera === cam.id);
    const gaps = [...cam.degraded, ...cam.not_judged].filter(([from]) => from <= t).map(([from, to]) => ({ from, to: Math.min(to, t) }));
    return {
      camera: cam.id, area: cam.area, current: cam.id === openCamera,
      analysis: note ? (note.state === "degraded" ? "Degraded" : "Not judged") : "On",
      bars, leads, marks: mine, ticks, gaps,
    } as Lane;
  });
}

/** Alerts that became High since the guard's last action, newest first. */
function newHighAt(cards: CardAt[], all: Timed[]): NewHigh[] {
  const seen = Math.max(-Infinity, ...all.filter((e) => GUARD_EVENTS.includes(e.type)).map((e) => e.t));
  const out: NewHigh[] = [];
  for (const c of cards) {
    if (c.now.bay !== "open") continue;
    const highs = c.resolved.filter((r) => r.standing === "high" && !r.reopened).map((r) => r.at);
    if (!highs.length) continue;
    const at = Math.min(...highs);
    if (at < seen || c.events.some((e) => e.type === "opened" && e.t >= at)) continue;
    out.push({ card: c.card.id, at, title: c.card.alerts[0].title, camera: c.card.camera, area: c.card.area });
  }
  return out.sort((a, b) => b.at - a.at || b.card.localeCompare(a.card));
}

// ---- the whole screen -----------------------------------------------------------------------------------

export function stateAt(model: RunModel, events: SessionEvent[], t: number, open?: string, front: number = t): ScreenState {
  const all = timed(model, events, t);
  const byId = cardsAt(model, events, t);
  const cards = [...byId.values()];
  const groups = groupsOf(model, cards, t, open);
  const acknowledged = cards
    .filter((c) => c.now.bay === "ack")
    .sort((a, b) => (a.now.acknowledged?.at ?? 0) - (b.now.acknowledged?.at ?? 0) || a.card.id.localeCompare(b.card.id))
    .map((c) => strip(model, c, t, open, null));
  const marks = marksAt(model, t);
  const cameraNotes = notesAt(model, t);
  const later = model.cards.filter((c) => c.appears_at > t).map((c) => c.appears_at);
  const earlier = model.cards.filter((c) => c.appears_at < t).map((c) => c.appears_at);
  const now: Record<string, CardNow> = {};
  byId.forEach((c, id) => { now[id] = c.now; });
  return {
    t,
    count: groups.reduce((n, g) => n + g.strips.length, 0),
    summary: summaryOf(cards),
    groups, acknowledged,
    closed: cards.filter((c) => c.now.bay === "closed").map((c) => c.card.id),
    cards: now,
    marks, lanes: lanesAt(model, marks, cameraNotes, t, open),
    newHigh: newHighAt(cards, all), cameraNotes,
    soFar: cards.length, ahead: model.cards.length - cards.length,
    nextAt: later.length ? Math.min(...later) : null,
    previousAt: earlier.length ? Math.max(...earlier) : null,
    panel: open && byId.has(open) ? panelFor(model, byId, byId.get(open)!, t, front) : null,
  };
}

/** The sentence a screen reader gets for the tape. */
export function tapeSentence(model: RunModel, state: ScreenState, folded: boolean, front: number): string {
  const from = clock(model, 0).slice(0, 5), to = clock(model, model.run.duration_s).slice(0, 5);
  const cards = state.soFar === 0 ? "No alert so far." : `${state.soFar} ${state.soFar === 1 ? "card" : "cards"} so far${
    state.ahead === 0 ? "" : state.ahead === 1 ? ", one still ahead" : `, ${state.ahead} still ahead`}.`;
  const where = state.t < front
    ? `You are looking back at ${clock(model, state.t)}. The replay front is at ${clock(model, front)}.`
    : `The replay is at ${clock(model, state.t)}.`;
  return `Run timeline${folded ? "" : " by camera"}, ${from} to ${to}${folded ? ", folded to one line" : ""}. ${cards} ${where}`;
}
