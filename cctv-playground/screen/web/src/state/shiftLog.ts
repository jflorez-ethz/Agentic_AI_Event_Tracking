// The shift log (brief, section 7 "Shift log"): one row for each thing that happened up to t, newest first.
// Pure. Every sentence about an alert is made here from the run model; the screen only draws the rows.
import { closeReason, toolWords } from "./panel";
import { arrivesAt, STANDING_WORD } from "./stateAt";
import { clock, lowerFirst, spanTenths, toS } from "./time";
import type { Alert, Card, RunModel, SessionEvent, Standing } from "./types";

export type LogGroup = "alerts" | "actions" | "rules" | "cameras" | "session";
export type LogFilter = "all" | "alerts" | "actions" | "rules" | "cameras";
export interface LogRow {
  t: number;              // seconds since the run start
  at: string;             // "14:02:37"
  kind: string;           // the word in the column "What kind"
  icon: "high" | "medium" | "low" | "explained" | "not_confirmed" | "checking" | null;
  lead: string;           // bold start of "What happened", or ""
  text: string;           // the rest; card ids in it (A-011) are drawn as links by the component
  who: string;            // "Camera", "Agent", "Rule R-001", or the name on shift
  group: LogGroup;
}
type Made = Omit<LogRow, "t" | "at">;

const SENT: Standing[] = ["high", "medium", "low"];

/** "R-001 Hall: people during a booked event. R-002 Lobby: open." */
const rulesList = (rules: { id: string; name: string }[]) => rules.map((r) => `${r.id} ${r.name}.`).join(" ");

/** The rows of one alert of a card, each with the second it belongs to (only those up to t). */
function alertRows(card: Card, a: Alert, t: number): [number, Made][] {
  const out: [number, Made][] = [];
  const where = `${lowerFirst(a.title)}, ${card.camera} ${card.area}`;
  const make = (kind: string, icon: Made["icon"], text: string, who: string): Made => ({ kind, icon, lead: "", text, who, group: "alerts" });
  const word = STANDING_WORD[a.standing];

  // the row of an alert at the moment it got its standing from the agent
  const resolved = (): Made => {
    if (a.standing === "explained") return make("Explained", "explained", `${a.id} shown, explained by the agent: ${where}.`, "Agent");
    if (a.standing === "not_confirmed") return make("Not confirmed", "not_confirmed", `${a.id} shown, not confirmed by the agent: ${where}.`, "Agent");
    let how: string;
    if (a.path === "hint") how = a.agent ? ` The agent took a second look at the clip first, ${spanTenths(a.agent.s)}.` : "";
    else if (!a.agent || a.agent.failed) how = " The agent did not answer.";
    else {
      const read = toolWords(a.agent.tools);
      how = read ? ` The agent read ${read} first, ${spanTenths(a.agent.s)}.` : ` The agent read no record, ${spanTenths(a.agent.s)}.`;
    }
    return make("Alert", a.standing, `${a.id} shown: ${where}. ${word}.${how}`, "Agent");
  };

  if (a.follow_up) {
    const joined = `${a.id} joined ${card.id}`;
    if (a.path === "rule" && a.rule) {
      out.push([a.detected_at, make("Explained", "explained", `${joined}, explained by rule ${a.rule.id}.`, `Rule ${a.rule.id}`)]);
    } else if (a.standing === "explained") {
      out.push([a.resolved_at, make("Explained", "explained", `${joined}, explained by the agent.`, "Agent")]);
    } else if (a.standing === "not_confirmed") {
      out.push([a.resolved_at, make("Not confirmed", "not_confirmed", `${joined}, not confirmed by the agent.`, "Agent")]);
    } else {
      out.push([a.resolved_at, make("Follow-up", null, `${joined}: ${where}.`, a.path === "shown" ? "Camera" : "Agent")]);
    }
  } else if (a.path === "rule" && a.rule) {
    out.push([a.detected_at, make("Explained", "explained", `${a.id} shown, explained by rule ${a.rule.id}: ${where}. ${a.rule.cited}`, `Rule ${a.rule.id}`)]);
  } else if (a.path === "shown" && SENT.includes(a.standing)) {
    const who = a.marks.always_alert ? `Rule ${a.marks.always_alert.id}` : "Camera";
    out.push([a.detected_at, make("Alert", a.standing, `${a.id} shown at once: ${where}. ${word}.`, who)]);
  } else if (a.path === "hint") {
    out.push([a.resolved_at, resolved()]);
  } else {
    out.push([a.detected_at, make("Pre-alert", "checking", `${a.id} shown as a pre-alert: ${where}. The agent is checking the records.`, "Camera")]);
    out.push([a.resolved_at, resolved()]);
  }
  return out.filter(([s]) => s <= t);
}

/** The row of one session line, or null for a line that is not listed (`displayed`: the alert rows say when a card was shown). */
function sessionRow(model: RunModel, e: SessionEvent): Made | null {
  const who = e.by ?? "";
  const card = e.card ?? "";
  const name = e.name ?? "";
  const row = (kind: string, group: LogGroup, lead: string, text: string): Made => ({ kind, icon: null, lead, text, who, group });
  switch (e.type) {
    case "session_start": {
      const rules = e.rules ?? [];
      return row("Session", "session", "Session started",
        `on run ${e.run ?? model.run.id}. ${rules.length ? `Active rules: ${rulesList(rules)}` : "No rule is active."}`);
    }
    case "on_shift_changed":
      return row("Session", "session", "", e.was ? `Name on shift changed from ${e.was} to ${name}.` : `Name on shift set to ${name}.`);
    case "opened": return row("Opened", "actions", "", `${card} opened.`);
    case "acknowledged": return row("Acknowledged", "actions", "", `${card} acknowledged.`);
    case "closed": {
      if (e.what === "confirm") return row("Closed", "actions", "", `${card} closed. Explanation confirmed.`);
      const how = e.what === "real" ? " as a real incident" : e.what === "false_alarm" ? " as a false alarm" : "";
      return row("Closed", "actions", "", `${card} closed${how}. Reason: ${closeReason(e)}.`);
    }
    case "reopened": return row("Not right", "actions", "", `${card} treated as an alert. Reason: ${(e.reason ?? "").replace(/\.$/, "")}.`);
    case "report_drafted": {
      const n = e.flags ?? 0;
      const checker = n > 0 ? `The checker flagged ${n} ${n === 1 ? "point" : "points"}.` : "The checker found nothing to correct.";
      return row("Report", "actions", "", `Report text drafted for ${card}. ${checker}`);
    }
    case "rule_created": return row("Rule", "rules", `${e.rule_id} created`, e.from_alert ? `as a draft, from alert ${e.from_alert}.` : "as a draft.");
    case "rule_edited": return row("Rule", "rules", `${e.rule_id} edited:`, `${name}.`);
    case "rule_switched_on": return row("Rule", "rules", `${e.rule_id} switched on:`, `${name}. It applies to alerts that arrive from now on.`);
    case "rule_switched_off": return row("Rule", "rules", `${e.rule_id} switched off:`, `${name}. Alerts it already explained stay as they are.`);
    case "rule_dropped": return row("Rule", "rules", `${e.rule_id} dropped:`, `${name}.`);
    case "rules_reset": {
      const rules = e.rules ?? [];
      return row("Rule", "rules", "Starter rules put back:", rules.length ? rulesList(rules) : "no rule is active.");
    }
    default: return null;
  }
}

/** The log at t, newest first. Rows of one second keep the reverse of the order they were made in, so the later cause is on top. */
export function shiftLog(model: RunModel, events: SessionEvent[], t: number): LogRow[] {
  const made: { s: number; row: Made }[] = [];

  for (const card of model.cards) {
    for (const a of card.alerts) {
      if (arrivesAt(a) > t) continue;
      for (const [s, row] of alertRows(card, a, t)) made.push({ s, row });
    }
    for (const x of card.attached) {
      if (x.at > t) continue;
      const text = x.sentence ? `A camera alert joined ${card.id}: ${lowerFirst(x.sentence)}` : `A camera alert joined ${card.id}.`;
      made.push({ s: x.at, row: { kind: "Follow-up", icon: null, lead: "", text, who: "Camera", group: "alerts" } });
    }
  }

  for (const e of events) {
    const s = toS(model, e.replay_time);
    if (s > t) continue;
    const row = sessionRow(model, e);
    if (row) made.push({ s, row });
  }

  for (const cam of model.cameras) {
    const periods: [[number, number][], string][] = [
      [cam.degraded, "is degraded: its picture cannot be judged, so an alert there may be missed."],
      [cam.not_judged, "is not judged: an alert there may be missed."],
    ];
    for (const [spans, begins] of periods) {
      for (const [from, to] of spans) {
        const row = (text: string): Made => ({ kind: "Camera", icon: null, lead: "", text: `${cam.id} ${cam.area} ${text}`, who: "Camera", group: "cameras" });
        if (from <= t) made.push({ s: from, row: row(begins) });
        if (to <= t && to < model.run.duration_s) made.push({ s: to, row: row("is judged again.") });
      }
    }
  }

  return made
    .map((m, i) => ({ ...m, i }))
    .sort((a, b) => b.s - a.s || b.i - a.i)
    .map(({ s, row }) => ({ t: s, at: clock(model, s), ...row }));
}

const GROUP_OF: Record<Exclude<LogFilter, "all">, LogGroup> = { alerts: "alerts", actions: "actions", rules: "rules", cameras: "cameras" };

/** `all` keeps everything; the others keep their group (session rows show only under `all`). */
export function filterLog(rows: LogRow[], filter: LogFilter): LogRow[] {
  return filter === "all" ? rows : rows.filter((r) => r.group === GROUP_OF[filter]);
}
