// The shift log: the rows of Shift-Log.html, made from the run model and the session lines. Pure.
import { describe, expect, test } from "vitest";
import baseJson from "./fixtures/base-starter.json";
import noR001Json from "./fixtures/base-r001-off.json";
import neverSeenJson from "./fixtures/never-seen.json";
import { filterLog, shiftLog, type LogRow } from "./shiftLog";
import { toS } from "./time";
import type { RunModel, SessionEvent } from "./types";

const base = baseJson as unknown as RunModel;
const noR001 = noR001Json as unknown as RunModel;
const neverSeen = neverSeenJson as unknown as RunModel;

const at = (hms: string) => toS(base, `2018-03-11T${hms}`);
const GUARD = "Guard on duty";
const ev = (type: string, hms: string, more: Partial<SessionEvent> = {}): SessionEvent =>
  ({ type, replay_time: `2018-03-11T${hms}`, by: GUARD, ...more });
const STARTER = [
  { id: "R-001", name: "Hall: people during a booked event" },
  { id: "R-002", name: "Lobby and waiting area: open to visitors on Sunday afternoon" },
  { id: "R-003", name: "Drop-off loop: the guard arriving by car" },
];
const SESSION: SessionEvent[] = [
  ev("session_start", "13:50:00", { run: "20261204-121359-r1", rules: STARTER }),
  ev("opened", "14:00:00", { card: "A-009" }),
  ev("acknowledged", "14:00:10", { card: "A-009" }),
  ev("closed", "14:00:30", { card: "A-009", what: "real", reason: "Guard sent, handled on site", note: "" }),
  ev("rule_created", "14:01:00", { rule_id: "R-004", name: "Car park: open on Sunday afternoon", from_alert: "A-003" }),
  ev("rule_switched_on", "14:01:30", { rule_id: "R-004", name: "Car park: open on Sunday afternoon" }),
];
const words = (r: LogRow) => [r.lead, r.text].filter(Boolean).join(" ");
const triple = (r: LogRow) => [r.at, r.kind, r.who];

describe("the shift log of the base run at 14:02:40", () => {
  const rows = shiftLog(base, SESSION, at("14:02:40"));

  test("the first row is the newest alert, with what the agent read", () => {
    expect([rows[0].at, rows[0].kind, rows[0].icon, words(rows[0]), rows[0].who]).toEqual([
      "14:02:37", "Alert", "high",
      "A-011 shown: person in a closed zone, CAM-07 Stairwell door. High. The agent read the badge log and the roster first, 4.4 s.", "Agent"]);
    expect(rows[1].at).toBe("14:02:33");
    expect(words(rows[1])).toBe("A-011 shown as a pre-alert: person in a closed zone, CAM-07 Stairwell door. The agent is checking the records.");
    expect([rows[1].kind, rows[1].icon, rows[1].who]).toEqual(["Pre-alert", "checking", "Camera"]);
  });

  test("every row, newest first, with its kind and who", () => {
    expect(rows.map(triple)).toEqual([
      ["14:02:37", "Alert", "Agent"],
      ["14:02:33", "Pre-alert", "Camera"],
      ["14:01:30", "Rule", GUARD],
      ["14:01:00", "Rule", GUARD],
      ["14:00:30", "Closed", GUARD],
      ["14:00:10", "Acknowledged", GUARD],
      ["14:00:00", "Opened", GUARD],
      ["13:59:53", "Follow-up", "Camera"],   // the same second: the later cause is on top
      ["13:59:53", "Alert", "Camera"],
      ["13:59:42", "Alert", "Agent"],
      ["13:56:45", "Follow-up", "Camera"],
      ["13:56:45", "Alert", "Camera"],
      ["13:54:50", "Alert", "Agent"],
      ["13:54:43", "Pre-alert", "Camera"],
      ["13:54:31", "Explained", "Rule R-001"],
      ["13:53:09", "Follow-up", "Agent"],
      ["13:52:24", "Explained", "Rule R-001"],
      ["13:51:43", "Alert", "Agent"],
      ["13:51:40", "Alert", "Agent"],
      ["13:51:32", "Pre-alert", "Camera"],
      ["13:51:23", "Pre-alert", "Camera"],
      ["13:50:11", "Explained", "Rule R-001"],
      ["13:50:00", "Session", GUARD],
    ]);
  });

  test("the words of the alert rows", () => {
    const row = (hms: string, kind: string, who?: string) => rows.find((r) => r.at === hms && r.kind === kind && (!who || r.who === who))!;
    expect(words(row("13:59:53", "Alert", "Camera"))).toBe("A-010 shown at once: person on the floor, CAM-04 Staff room. High.");
    expect(row("13:59:53", "Alert").icon).toBe("high");
    expect(words(row("13:59:42", "Alert"))).toBe("A-009 shown: unattended object, CAM-05 Waiting area. Medium. The agent took a second look at the clip first, 12.7 s.");
    expect(row("13:59:42", "Alert").icon).toBe("medium");
    expect(words(row("13:54:31", "Explained"))).toBe("A-006 joined A-001, explained by rule R-001.");
    expect(row("13:54:31", "Explained").icon).toBe("explained");
    expect(words(row("13:53:09", "Follow-up"))).toBe("A-005 joined A-002: person in a closed zone, CAM-01 Drop-off loop.");
    expect(row("13:53:09", "Follow-up").icon).toBeNull();
    expect(words(row("13:50:11", "Explained"))).toBe(
      "A-001 shown, explained by rule R-001: person in a closed zone, CAM-03 Hall. Roster: Hall booking (event of about 20 people), Event booking, 13:00 to 15:00, for Hall.");
    expect(words(row("13:51:40", "Alert"))).toBe(
      "A-002 shown: movement in a closed zone, CAM-01 Drop-off loop. High. The agent read the badge log, the roster and the clip first, 17.3 s.");
    expect(words(row("13:54:50", "Alert"))).toBe(
      "A-007 shown: person in a closed zone, CAM-02 Car park. High. The agent read the roster, the badge log and the procedures first, 7.2 s.");
  });

  test("a camera alert that joined a card says what the camera saw", () => {
    const joined = rows.filter((r) => r.text.startsWith("A camera alert joined"));
    expect(joined.map((r) => [r.at, words(r), r.who, r.icon])).toEqual([
      ["13:59:53", "A camera alert joined A-010: a person falls onto the floor next to a white chair.", "Camera", null],
      ["13:56:45", "A camera alert joined A-008: a person collapses and lies flat on the floor.", "Camera", null],
    ]);
  });

  test("the session lines and the rule changes carry the name on shift and the rule's name", () => {
    expect(words(rows[rows.length - 1])).toBe(
      "Session started on run 20261204-121359-r1. Active rules: R-001 Hall: people during a booked event. R-002 Lobby and waiting area: open to visitors on Sunday afternoon. R-003 Drop-off loop: the guard arriving by car.");
    expect(rows[rows.length - 1].lead).toBe("Session started");
    expect(rows.slice(2, 7).map((r) => [r.group, r.lead, r.text, r.who])).toEqual([
      ["rules", "R-004 switched on:", "Car park: open on Sunday afternoon. It applies to alerts that arrive from now on.", GUARD],
      ["rules", "R-004 created", "as a draft, from alert A-003.", GUARD],
      ["actions", "", "A-009 closed as a real incident. Reason: Guard sent, handled on site.", GUARD],
      ["actions", "", "A-009 acknowledged.", GUARD],
      ["actions", "", "A-009 opened.", GUARD],
    ]);
    expect(rows[rows.length - 1].group).toBe("session");
  });

  test("nothing later than t is listed", () => {
    const early = shiftLog(base, SESSION, at("13:51:30"));
    expect(early.map(triple)).toEqual([["13:51:23", "Pre-alert", "Camera"], ["13:50:11", "Explained", "Rule R-001"], ["13:50:00", "Session", GUARD]]);
    expect(shiftLog(base, SESSION, at("13:49:00"))).toEqual([]);
  });

  test("each filter keeps its group, and the session rows show only under All", () => {
    expect(filterLog(rows, "all")).toHaveLength(rows.length);
    expect(filterLog(rows, "alerts").every((r) => r.group === "alerts")).toBe(true);
    expect(filterLog(rows, "alerts")).toHaveLength(rows.length - 6);
    const actions = filterLog(rows, "actions");
    expect(actions.map((r) => [r.kind, r.who])).toEqual([["Closed", GUARD], ["Acknowledged", GUARD], ["Opened", GUARD]]);
    const rules = filterLog(rows, "rules");
    expect(rules.map((r) => [r.at, r.lead, r.who])).toEqual([["14:01:30", "R-004 switched on:", GUARD], ["14:01:00", "R-004 created", GUARD]]);
    expect(filterLog(rows, "cameras")).toEqual([]);
  });
});

describe("the other lines of the session", () => {
  const rule = { id: "R-004", name: "Car park: open on Sunday afternoon" };
  const events: SessionEvent[] = [
    ev("session_start", "13:50:00", { run: "r", rules: [] }),
    ev("on_shift_changed", "13:50:10", { name: "Second guard", was: GUARD }),
    ev("on_shift_changed", "13:50:20", { name: "Third guard" }),
    ev("displayed", "13:50:30", { card: "A-001" }),
    ev("closed", "13:50:40", { card: "A-001", what: "confirm", reason: "", note: "" }),
    ev("closed", "13:50:50", { card: "A-002", what: "false_alarm", reason: "Known visitor", note: "Seen on the door." }),
    ev("reopened", "13:51:00", { card: "A-001", reason: "Nobody booked the hall today." }),
    ev("report_drafted", "13:51:10", { card: "A-009", flags: 0 }),
    ev("report_drafted", "13:51:20", { card: "A-009", flags: 1 }),
    ev("report_drafted", "13:51:25", { card: "A-009", flags: 3 }),
    ev("rule_created", "13:51:26", { rule_id: "R-004", name: rule.name }),
    ev("rule_edited", "13:51:27", { rule_id: "R-004", name: rule.name }),
    ev("rule_switched_off", "13:51:28", { rule_id: "R-004", name: rule.name }),
    ev("rule_dropped", "13:51:29", { rule_id: "R-004", name: rule.name }),
    ev("rules_reset", "13:51:30", { rules: STARTER.slice(0, 1) }),
    ev("rules_reset", "13:51:31", { rules: [] }),
  ];
  const rows = shiftLog(base, events, at("13:51:31"));
  const mine = rows.filter((r) => r.group !== "alerts");
  const row = (kind: string, n = 0) => mine.filter((r) => r.kind === kind)[n];

  test("the session start with no rule", () => {
    expect(words(row("Session", 2))).toBe("Session started on run r. No rule is active.");
  });

  test("the name on shift changed", () => {
    expect(words(row("Session", 1))).toBe("Name on shift changed from Guard on duty to Second guard.");
    expect(words(row("Session", 0))).toBe("Name on shift set to Third guard.");
    expect(row("Session", 0).group).toBe("session");
  });

  test("displayed is not listed", () => {
    expect(mine.map((r) => r.kind)).not.toContain("Displayed");
    expect(mine.filter((r) => r.text.includes("A-001") && r.kind !== "Closed" && r.kind !== "Not right")).toEqual([]);
  });

  test("the three kinds of close, and not right", () => {
    expect(words(row("Closed", 1))).toBe("A-001 closed. Explanation confirmed.");
    expect(words(row("Closed", 0))).toBe("A-002 closed as a false alarm. Reason: Known visitor (Seen on the door).");
    expect(words(row("Not right"))).toBe("A-001 treated as an alert. Reason: Nobody booked the hall today.");
    expect(row("Not right").group).toBe("actions");
  });

  test("the report", () => {
    expect(mine.filter((r) => r.kind === "Report").map((r) => words(r))).toEqual([
      "Report text drafted for A-009. The checker flagged 3 points.",
      "Report text drafted for A-009. The checker flagged 1 point.",
      "Report text drafted for A-009. The checker found nothing to correct."]);
  });

  test("the rule lines each have a lead and the name", () => {
    expect(mine.filter((r) => r.kind === "Rule").map((r) => [r.lead, r.text, r.group])).toEqual([
      ["Starter rules put back:", "no rule is active.", "rules"],
      ["Starter rules put back:", "R-001 Hall: people during a booked event.", "rules"],
      ["R-004 dropped:", "Car park: open on Sunday afternoon.", "rules"],
      ["R-004 switched off:", "Car park: open on Sunday afternoon. Alerts it already explained stay as they are.", "rules"],
      ["R-004 edited:", "Car park: open on Sunday afternoon.", "rules"],
      ["R-004 created", "as a draft.", "rules"],
    ]);
  });
});

describe("the camera rows", () => {
  const model = structuredClone(base);
  model.cameras[5].degraded = [[100, 300]];
  model.cameras[6].not_judged = [[500, 840]];
  const rows = (t: number) => shiftLog(model, [], t).filter((r) => r.group === "cameras");

  test("a period starts, then ends", () => {
    expect(rows(150).map((r) => [r.at, r.kind, r.who, r.icon, r.text])).toEqual([
      ["13:51:40", "Camera", "Camera", null, "CAM-06 Lobby is degraded: its picture cannot be judged, so an alert there may be missed."]]);
    expect(rows(400).map((r) => [r.at, r.text])).toEqual([
      ["13:55:00", "CAM-06 Lobby is judged again."],
      ["13:51:40", "CAM-06 Lobby is degraded: its picture cannot be judged, so an alert there may be missed."]]);
  });

  test("a period that ends with the run has no end row", () => {
    expect(rows(840).map((r) => r.text)).toEqual([
      "CAM-07 Stairwell door is not judged: an alert there may be missed.",
      "CAM-06 Lobby is judged again.",
      "CAM-06 Lobby is degraded: its picture cannot be judged, so an alert there may be missed."]);
  });

  test("the filter Cameras keeps them", () => {
    const all = shiftLog(model, [], 840);
    expect(filterLog(all, "cameras")).toHaveLength(3);
    expect(filterLog(all, "alerts").every((r) => r.group === "alerts")).toBe(true);
  });
});

describe("the same run with rule R-001 off", () => {
  test("A-001 is first a pre-alert, then explained by the agent", () => {
    const rows = shiftLog(noR001, [], toS(noR001, "2018-03-11T13:50:30"));
    expect(rows.map(triple)).toEqual([["13:50:16", "Explained", "Agent"], ["13:50:11", "Pre-alert", "Camera"]]);
    expect(words(rows[0])).toBe("A-001 shown, explained by the agent: person in a closed zone, CAM-03 Hall.");
    expect(rows[0].icon).toBe("explained");
  });

  test("a follow-up explained by the agent", () => {
    const rows = shiftLog(noR001, [], toS(noR001, "2018-03-11T13:52:30"));
    expect(words(rows[0])).toBe("A-004 joined A-001, explained by the agent.");
    expect([rows[0].at, rows[0].kind, rows[0].who]).toEqual(["13:52:28", "Explained", "Agent"]);
  });
});

describe("the never-seen run", () => {
  const rows = shiftLog(neverSeen, [], toS(neverSeen, "2026-01-01T12:03:30"));

  test("a not-confirmed object hint", () => {
    const row = rows.find((r) => r.text.startsWith("A-011"))!;
    expect([row.at, row.kind, row.icon, row.who]).toEqual(["12:01:54", "Not confirmed", "not_confirmed", "Agent"]);
    expect(words(row)).toBe("A-011 shown, not confirmed by the agent: unattended object, NS-126 Public area.");
  });

  test("the fight is shown at once by the camera", () => {
    const row = rows.find((r) => r.text.startsWith("A-001"))!;
    expect(words(row)).toBe("A-001 shown at once: fight, NS-125 Public area. High.");
    expect([row.at, row.who]).toEqual(["12:00:34", "Camera"]);
  });
});
