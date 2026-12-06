// The four moments of section 6 of the brief, and the edges of section 11.
// The models are fixtures the server built from the sample runs (screen/tools/make_fixtures.py).
import { describe, expect, test } from "vitest";
import baseJson from "./fixtures/base-starter.json";
import midrunJson from "./fixtures/base-r004-midrun.json";
import r004Json from "./fixtures/base-r004-start.json";
import noR001Json from "./fixtures/base-r001-off.json";
import neverSeenJson from "./fixtures/never-seen.json";
import { panelAt } from "./panel";
import { stateAt, tapeSentence } from "./stateAt";
import { clock, span, spanTenths, toIso, toS } from "./time";
import type { RunModel, SessionEvent, Strip } from "./types";

const base = baseJson as unknown as RunModel;
const midrun = midrunJson as unknown as RunModel;
const r004 = r004Json as unknown as RunModel;
const noR001 = noR001Json as unknown as RunModel;
const neverSeen = neverSeenJson as unknown as RunModel;

const at = (hms: string) => toS(base, `2018-03-11T${hms}`);
const atNs = (hms: string) => toS(neverSeen, `2026-01-01T${hms}`);
const ev = (type: string, hms: string, more: Partial<SessionEvent> = {}): SessionEvent =>
  ({ type, replay_time: `2018-03-11T${hms}`, by: "Guard", ...more });
const strips = (s: { groups: { strips: Strip[] }[] }) => s.groups.flatMap((g) => g.strips);
const find = (s: { groups: { strips: Strip[] }[]; acknowledged: Strip[] }, id: string) =>
  [...strips(s), ...s.acknowledged].find((x) => x.card === id);
const text = (x: Strip) => x.second.map((p) => p.text).join(" ");

describe("time", () => {
  test("clock, spans and seconds", () => {
    expect(clock(base, 595)).toBe("13:59:55");
    expect(at("13:59:55")).toBe(595);
    expect(toIso(base, 595)).toBe("2018-03-11T13:59:55");
    expect([span(190), span(540), span(2), span(0), span(3723)]).toEqual(["3 min 10 s", "9 min", "2 s", "0 s", "1 h 2 min 3 s"]);
    expect([17.34, 5.04, 2.82, 12.69, 6.55, 4.38].map(spanTenths)).toEqual(["17.3 s", "5 s", "2.8 s", "12.7 s", "6.5 s", "4.4 s"]);
  });
});

describe("the four moments", () => {
  test("starter rules at 13:59:55: seven strips, their order, waiting times and Overdue", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(strips(s).map((x) => [x.card, x.strong, x.overdue])).toEqual([
      ["A-008", "3 min 10 s", true], ["A-010", "2 s", false], ["A-002", "8 min 15 s", false],
      ["A-003", "8 min 12 s", false], ["A-007", "5 min 5 s", false], ["A-009", "13 s", false],
      ["A-001", "9 min 44 s", false]]);
    expect(s.count).toBe(7);
    expect(s.summary).toBe("5 high, 1 medium, 1 explained by records");
    expect(s.groups.map((g) => [g.name, g.strips.length])).toEqual(
      [["People at risk", 2], ["Closed zones", 3], ["Objects", 1], ["Explained by records", 1]]);
    expect(strips(s).map((x) => x.fact)).toEqual(["since 13:56:45", "since 13:59:53", "since 13:51:40",
      "since 13:51:43", "since 13:54:50", "since 13:59:42", "since 13:50:11"]);
    expect(strips(s).map((x) => x.word)).toEqual(["High", "High", "High", "High", "High", "Medium", "Explained by records"]);
    expect(s.acknowledged).toEqual([]);
  });

  test("the words of each strip at 13:59:55", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(text(find(s, "A-008")!)).toBe("2 camera alerts. A person enters the room, bends down, and collapses prone onto the tiled floor.");
    expect(text(find(s, "A-010")!)).toBe("2 camera alerts. A person sitting on a chair collapses onto the floor.");
    expect(text(find(s, "A-002")!)).toBe("2 camera alerts, the last at 13:53:09. Intrusion detected in the closed zone where individuals are present near parked cars.");
    expect(text(find(s, "A-003")!)).toBe("Movement in the zone. The camera's person check did not confirm a person.");
    expect(text(find(s, "A-007")!)).toBe("A person is detected walking in the restricted area of the parking lot.");
    expect(text(find(s, "A-001")!)).toBe("By rule R-001. 3 camera alerts, the last at 13:54:31.");
    expect(find(s, "A-001")!.second[0]).toEqual({ kind: "source", text: "By rule R-001.", rule: "R-001" });
    expect(find(s, "A-001")!.dashed).toBe(true);
    expect(find(s, "A-008")!.cell).toEqual({ text: "Shown at once. No records were checked.", busy: false });
    expect(find(s, "A-010")!.cell).toEqual({ text: "Shown at once. The agent is adding context.", busy: true });
    expect(find(s, "A-002")!.checks!.map((c) => c.word)).toEqual(["No entry", "No badge", "Vehicle"]);
    expect(find(s, "A-009")!.checks!.map((c) => [c.mark, c.word])).toEqual([["not_checked", "Not checked"], ["none", "No door"], ["found", "Object there"]]);
    expect(find(s, "A-001")!.checks!.map((c) => c.word)).toEqual(["Listed", "Not checked", "Not checked"]);
    expect(find(s, "A-002")!.label).toBe("Open A-002: Movement in a closed zone, CAM-01 Drop-off loop");
  });

  test("at 13:51:30 A-002 is being checked; at 13:51:40 it is High in place", () => {
    const s = stateAt(base, [], at("13:51:30"));
    const a2 = find(s, "A-002")!;
    expect([a2.standing, a2.word, a2.strong, a2.fact, a2.overdue]).toEqual(["checking", "Being checked", "Pre-alert", "since 13:51:23", false]);
    expect(a2.cell).toEqual({ text: "Shown as a pre-alert. The agent is checking the records.", busy: true });
    expect(text(a2)).toBe("Movement in the zone. The camera's person check did not confirm a person.");
    expect(s.summary).toBe("1 being checked, 1 explained by records");
    expect(s.count).toBe(2);
    expect(stateAt(base, [], at("13:51:39")).cards["A-002"].standing).toBe("checking");
    const high = find(stateAt(base, [], at("13:51:40")), "A-002")!;
    expect([high.standing, high.strong, high.fact]).toEqual(["high", "0 s", "since 13:51:40"]);
  });

  test("a card being checked sorts last in its group", () => {
    const s = stateAt(base, [], at("13:54:45")); // A-007 arrived at 13:54:43, High at 13:54:50
    expect(s.groups.find((g) => g.key === "zone")!.strips.map((x) => [x.card, x.standing])).toEqual(
      [["A-002", "high"], ["A-003", "high"], ["A-007", "checking"]]);
  });

  test("a card being checked sorts after a card that has its priority, even when it arrived earlier", () => {
    const s = stateAt(base, [], at("13:51:41")); // A-003 arrived at 13:51:32 and is still checked; A-002 is High since 13:51:40
    expect(s.groups.find((g) => g.key === "zone")!.strips.map((x) => [x.card, x.standing])).toEqual([["A-002", "high"], ["A-003", "checking"]]);
  });

  test("with R-004 on from the start, A-003 and A-007 are explained by the rule at the camera's time", () => {
    const s = stateAt(r004, [], at("13:59:55"));
    expect(s.summary).toBe("3 high, 1 medium, 3 explained by records");
    expect(s.count).toBe(7);
    expect(s.groups.find((g) => g.key === "explained")!.strips.map((x) => [x.card, x.strong, x.fact])).toEqual([
      ["A-001", "9 min 44 s", "since 13:50:11"], ["A-003", "8 min 23 s", "since 13:51:32"], ["A-007", "5 min 12 s", "since 13:54:43"]]);
    expect(text(find(s, "A-003")!)).toBe("By rule R-004. Movement in the zone. The camera's person check did not confirm a person.");
    expect(text(find(s, "A-007")!)).toBe("By rule R-004. A person is detected walking in the restricted area of the parking lot.");
    expect(stateAt(r004, [], at("13:51:32")).cards["A-003"].standing).toBe("explained"); // never "Being checked"
  });

  test("the never-seen run at 12:03:30: 17 strips", () => {
    const s = stateAt(neverSeen, [], atNs("12:03:30"));
    expect(s.count).toBe(17);
    expect(s.summary).toBe("1 high, 15 medium, 1 not confirmed by the agent");
    expect(s.groups.map((g) => [g.name, g.strips.length])).toEqual([["People at risk", 1], ["Objects", 15], ["Not confirmed by the agent", 1]]);
    expect(s.groups[1].strips.map((x) => [x.card, x.strong, x.overdue, x.again])).toEqual([
      ["A-002", "2 min 32 s", true, false], ["A-003", "2 min 24 s", true, false], ["A-016", "6 s", false, true],
      ["A-005", "2 min 13 s", true, false], ["A-004", "2 min 9 s", true, false], ["A-007", "2 min 4 s", true, false],
      ["A-006", "2 min 2 s", true, false], ["A-008", "2 min", true, false], ["A-015", "16 s", false, true],
      ["A-009", "1 min 53 s", true, false], ["A-010", "1 min 51 s", true, false], ["A-012", "1 min 42 s", true, false],
      ["A-013", "1 min 30 s", true, false], ["A-017", "3 s", false, true], ["A-014", "28 s", false, false]]);
    expect(text(find(s, "A-016")!)).toBe("Again on this camera, 2 min 20 s later. A person leaves a black backpack unattended on the floor in a waiting area before walking away.");
    expect(find(s, "A-015")!.second[0].text).toBe("Again on this camera, 1 min 40 s later.");
    expect(find(s, "A-017")!.second[0].text).toBe("Again on this camera, 1 min 20 s later.");
    const fight = find(s, "A-001")!;
    expect([fight.strong, fight.overdue, fight.fact]).toEqual(["2 min 56 s", true, "since 12:00:34"]);
    const notConfirmed = find(s, "A-011")!;
    expect([notConfirmed.word, notConfirmed.strong, notConfirmed.fact, notConfirmed.dashed]).toEqual(["Not confirmed by the agent", "1 min 36 s", "since 12:01:54", true]);
    expect(notConfirmed.second[0].text).toBe("By the agent's second look.");
    expect(notConfirmed.checks!.map((c) => c.word)).toEqual(["No roster", "No door", "Object gone"]);
  });
});

describe("edges", () => {
  test("a card is on screen from its first second", () => {
    expect(stateAt(base, [], at("13:56:44")).cards["A-008"]).toBeUndefined();
    const first = find(stateAt(base, [], at("13:56:45")), "A-008")!;
    expect([first.standing, first.strong]).toEqual(["high", "0 s"]);
    expect(stateAt(base, [], at("13:59:41")).cards["A-009"]).toBeUndefined(); // an object hint is not a pre-alert
    expect(stateAt(base, [], at("13:59:42")).cards["A-009"].standing).toBe("medium");
    expect(stateAt(base, [], at("13:50:05")).count).toBe(0);
  });

  test("Overdue starts after the target: 60 s for a fall, 30 s for a fight, 60 s for an object, none for a closed zone", () => {
    const overdue = (m: RunModel, t: number, id: string) => stateAt(m, [], t).cards[id].overdue;
    expect([at("13:57:44"), at("13:57:45"), at("13:57:46")].map((t) => overdue(base, t, "A-008"))).toEqual([false, false, true]);
    expect([atNs("12:01:03"), atNs("12:01:04"), atNs("12:01:05")].map((t) => overdue(neverSeen, t, "A-001"))).toEqual([false, false, true]);
    expect([at("14:00:42"), at("14:00:43")].map((t) => overdue(base, t, "A-009"))).toEqual([false, true]);
    expect(overdue(base, at("14:03:59"), "A-002")).toBe(false);
  });

  test("an acknowledged card waits in the second bay; looking back before the acknowledge shows it as it was", () => {
    const events = [ev("opened", "13:59:48", { card: "A-009" }), ev("acknowledged", "13:59:50", { card: "A-009" })];
    const now = stateAt(base, events, at("13:59:55"));
    expect(now.count).toBe(6);
    expect(now.summary).toBe("5 high, 1 explained by records");
    expect(now.acknowledged.map((x) => [x.card, x.strong, x.fact, x.overdue])).toEqual([["A-009", "Acknowledged", "13:59:50, Guard", false]]);
    expect(now.cards["A-009"].acknowledged).toEqual({ at: at("13:59:50"), by: "Guard" });
    const before = stateAt(base, events, at("13:59:49"));
    expect(before.acknowledged).toEqual([]);
    expect(find(before, "A-009")!.strong).toBe("7 s");
    expect(stateAt(base, events, at("14:02:00")).cards["A-009"].overdue).toBe(false); // acknowledged: never overdue
  });

  test("an acknowledged card stays open until a closed line exists", () => {
    const events = [ev("acknowledged", "13:59:50", { card: "A-009" })];
    expect(stateAt(base, events, at("14:03:00")).cards["A-009"].bay).toBe("ack");
    const closed = [...events, ev("closed", "14:01:00", { card: "A-009", alerts: ["A-009"], what: "real", reason: "Guard sent, handled on site", note: "" })];
    const s = stateAt(base, closed, at("14:01:00"));
    expect(s.cards["A-009"].bay).toBe("closed");
    expect(s.closed).toEqual(["A-009"]);
    expect(find(s, "A-009")).toBeUndefined();
    expect(stateAt(base, closed, at("14:00:59")).cards["A-009"].bay).toBe("ack");
  });

  test("a rule switched on mid-run changes only the alerts that arrive after it", () => {
    const s = stateAt(midrun, [], at("13:59:55"));
    expect([s.cards["A-003"].standing, s.cards["A-003"].since]).toEqual(["high", at("13:51:43")]);
    expect([s.cards["A-007"].standing, s.cards["A-007"].since]).toEqual(["explained", at("13:54:43")]);
    expect(s.summary).toBe("4 high, 1 medium, 2 explained by records");
  });

  test("a follow-up that arrives after its card was closed opens the card again", () => {
    const events = [ev("closed", "13:51:00", { card: "A-001", alerts: ["A-001"], what: "confirm", reason: "Explanation confirmed" })];
    expect(stateAt(base, events, at("13:52:00")).cards["A-001"].bay).toBe("closed");
    const s = stateAt(base, events, at("13:52:30")); // A-004 arrived at 13:52:24
    expect([s.cards["A-001"].bay, s.cards["A-001"].standing, s.cards["A-001"].since, s.cards["A-001"].open]).toEqual(["open", "explained", at("13:52:24"), ["A-004"]]);
    expect(text(find(s, "A-001")!)).toBe("By rule R-001. People are present inside a gymnasium court.");
    const again = [...events, ev("closed", "13:53:00", { card: "A-001", alerts: ["A-004"], what: "confirm", reason: "Explanation confirmed" })];
    expect(stateAt(base, again, at("13:54:00")).cards["A-001"].bay).toBe("closed");
    expect(stateAt(base, again, at("13:54:31")).cards["A-001"].open).toEqual(["A-006"]);
  });

  test("an acknowledged pre-alert that the agent then explains is back in the first bay, as explained", () => {
    const events = [ev("acknowledged", "13:50:12", { card: "A-001" })]; // R-001 is off: the agent checks A-001 until 13:50:16
    expect(stateAt(noR001, events, at("13:50:14")).cards["A-001"].bay).toBe("ack");
    const s = stateAt(noR001, events, at("13:59:55"));
    expect([s.cards["A-001"].bay, s.cards["A-001"].standing, s.cards["A-001"].acknowledged]).toEqual(["open", "explained", null]);
    expect(s.groups.find((g) => g.key === "explained")!.strips.map((x) => x.card)).toEqual(["A-001"]);
    expect(s.summary).toBe("5 high, 1 medium, 1 explained by records");
    expect(s.acknowledged).toEqual([]);
    // a pre-alert that becomes High keeps its acknowledge
    const high = stateAt(base, [ev("acknowledged", "13:51:30", { card: "A-002" })], at("13:59:55"));
    expect([high.cards["A-002"].bay, high.cards["A-002"].standing]).toEqual(["ack", "high"]);
  });

  test("an acknowledge from before a close does not carry over when the card opens again", () => {
    const events = [ev("acknowledged", "13:51:00", { card: "A-001" }),
      ev("closed", "13:51:00", { card: "A-001", alerts: ["A-001"], what: "confirm", reason: "Explanation confirmed" })];
    expect(stateAt(base, events, at("13:52:30")).cards["A-001"].bay).toBe("open");
  });

  test("Not right moves the card to its kind's group at its kind's priority, and its waiting time starts then", () => {
    const events = [ev("reopened", "13:55:00", { card: "A-001", alerts: ["A-001", "A-004", "A-006"], reason: "Nobody booked the hall today" })];
    const s = stateAt(base, events, at("13:55:10"));
    expect(s.groups.find((g) => g.key === "zone")!.strips.map((x) => x.card)).toEqual(["A-002", "A-003", "A-007", "A-001"]);
    const a1 = find(s, "A-001")!;
    expect([a1.standing, a1.strong, a1.fact, a1.dashed]).toEqual(["high", "10 s", "since 13:55:00", false]);
    expect(a1.checks!.map((c) => c.word)).toEqual(["Listed", "Not checked", "Not checked"]);
    expect(s.cards["A-001"].reopened).toBe(true);
    expect(s.newHigh.map((n) => n.card)).not.toContain("A-001"); // the guard did this: no new-alert notice
    const closed = [...events, ev("closed", "13:56:00", { card: "A-001", alerts: ["A-001", "A-004", "A-006"], what: "real", reason: "Passed to the supervisor" })];
    expect(stateAt(base, closed, at("13:56:00")).cards["A-001"].bay).toBe("closed");
    // an object: medium (the never-seen hint the agent did not confirm)
    const ns = stateAt(neverSeen, [{ type: "reopened", replay_time: "2026-01-01T12:02:30", by: "Guard", card: "A-011", alerts: ["A-011"], reason: "The bag is still there" }], atNs("12:02:40"));
    expect([ns.cards["A-011"].standing, ns.cards["A-011"].group, ns.cards["A-011"].waiting]).toEqual(["medium", "object", 10]);
  });

  test("the number of cards on screen is the same under any rule set", () => {
    for (const t of [at("13:51:30"), at("13:55:00"), at("13:59:55"), at("14:03:00")]) {
      const counts = [base, r004, midrun, noR001].map((m) => Object.keys(stateAt(m, [], t).cards).length);
      expect(new Set(counts).size).toBe(1);
    }
  });

  test("explained by the agent when R-001 is off", () => {
    const s = stateAt(noR001, [], at("13:59:55"));
    const a1 = find(s, "A-001")!;
    expect([a1.strong, a1.fact]).toEqual(["9 min 39 s", "since 13:50:16"]);
    expect(a1.second[0]).toEqual({ kind: "source", text: "By the agent's check." });
    expect(a1.checks!.map((c) => c.word)).toEqual(["Listed", "B-1107", "Not checked"]);
    expect(stateAt(noR001, [], at("13:50:12")).cards["A-001"].standing).toBe("checking");
  });
});

describe("timeline and notices", () => {
  test("one mark per card at the time it got its priority; the next card ahead is dashed", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(s.marks.map((m) => [m.card, clock(base, m.at), m.shape])).toEqual([
      ["A-001", "13:50:11", "ring"], ["A-002", "13:51:40", "triangle"], ["A-003", "13:51:43", "triangle"],
      ["A-007", "13:54:50", "triangle"], ["A-008", "13:56:45", "triangle"], ["A-009", "13:59:42", "diamond"],
      ["A-010", "13:59:53", "triangle"], ["A-011", "14:02:37", "dashed"]]);
    expect([s.soFar, s.ahead, s.nextAt, s.previousAt]).toEqual([7, 1, at("14:02:33"), at("13:59:53")]);
    expect(stateAt(base, [], at("13:51:30")).marks.find((m) => m.card === "A-002")).toEqual({ card: "A-002", at: at("13:51:23"), shape: "hollow" });
    expect(stateAt(r004, [], at("13:59:55")).marks.filter((m) => m.shape === "ring").map((m) => clock(r004, m.at))).toEqual(["13:50:11", "13:51:32", "13:54:43"]);
  });

  test("the tape sentence", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(tapeSentence(base, s, true, at("13:59:55"))).toBe("Run timeline, 13:50 to 14:04, folded to one line. 7 cards so far, one still ahead. The replay is at 13:59:55.");
    const back = stateAt(base, [], at("13:53:20"));
    expect(tapeSentence(base, back, true, at("13:59:55"))).toBe("Run timeline, 13:50 to 14:04, folded to one line. 3 cards so far, 5 still ahead. You are looking back at 13:53:20. The replay front is at 13:59:55.");
    expect(tapeSentence(neverSeen, stateAt(neverSeen, [], atNs("12:03:30")), true, atNs("12:03:30"))).toBe("Run timeline, 12:00 to 12:10, folded to one line. 17 cards so far, 2 still ahead. The replay is at 12:03:30.");
  });

  test("camera lanes: a bar from the card's first standing to its last update, a tick per follow-up", () => {
    const s = stateAt(base, [], at("13:59:55"), "A-009");
    const lane = (id: string) => s.lanes.find((l) => l.camera === id)!;
    expect(s.lanes.map((l) => l.camera)).toEqual(["CAM-01", "CAM-02", "CAM-03", "CAM-04", "CAM-05", "CAM-06", "CAM-07"]);
    expect(lane("CAM-01").bars.map((b) => [clock(base, b.from), clock(base, b.to), b.dashed])).toEqual([["13:51:40", "13:55:04", false]]);
    expect(lane("CAM-01").ticks.map((x) => clock(base, x))).toEqual(["13:53:09"]);
    expect(lane("CAM-03").bars[0].dashed).toBe(true);
    expect(lane("CAM-03").ticks.map((x) => clock(base, x))).toEqual(["13:52:24", "13:54:31"]);
    expect(lane("CAM-05").leads.map((l) => [clock(base, l.from), clock(base, l.to)])).toEqual([["13:58:50", "13:59:42"]]);
    expect([lane("CAM-05").current, lane("CAM-01").current, lane("CAM-06").analysis]).toEqual([true, false, "On"]);
    expect(lane("CAM-07").marks.map((m) => m.shape)).toEqual(["dashed"]);
  });

  test("a new high alert is one that became High since the guard's last action", () => {
    expect(stateAt(base, [], at("13:59:55")).newHigh.map((n) => n.card)).toEqual(["A-010", "A-008", "A-007", "A-003", "A-002"]);
    const events = [ev("opened", "13:59:45", { card: "A-009" })];
    const s = stateAt(base, events, at("13:59:55"));
    expect(s.newHigh).toEqual([{ card: "A-010", at: at("13:59:53"), title: "Person on the floor", camera: "CAM-04", area: "Staff room" }]);
    expect(stateAt(base, [...events, ev("opened", "13:59:54", { card: "A-010" })], at("13:59:55")).newHigh).toEqual([]);
    expect(stateAt(base, [], at("13:51:30")).newHigh).toEqual([]); // a pre-alert is not a new high alert
    // opened in the very second it became High: the guard has it, so it is not announced
    expect(stateAt(base, [ev("opened", "13:59:53", { card: "A-010" })], at("13:59:55")).newHigh).toEqual([]);
    expect(stateAt(base, [ev("opened", "13:59:53", { card: "A-009" })], at("13:59:55")).newHigh.map((n) => n.card)).toEqual(["A-010"]);
  });

  test("camera status is read at t", () => {
    const m: RunModel = { ...base, cameras: base.cameras.map((c) => c.id === "CAM-06" ? { ...c, degraded: [[437, 840]] } : c.id === "CAM-07" ? { ...c, not_judged: [[538, 600]] } : c) };
    const s = stateAt(m, [], at("13:59:55"));
    expect(s.cameraNotes).toEqual([{ camera: "CAM-06", area: "Lobby", state: "degraded", since: 437 }, { camera: "CAM-07", area: "Stairwell door", state: "not judged", since: 538 }]);
    expect(s.lanes.find((l) => l.camera === "CAM-06")!.analysis).toBe("Degraded");
    expect(s.lanes.find((l) => l.camera === "CAM-06")!.gaps).toEqual([{ from: 437, to: 595 }]);
    expect(strips(s).map((x) => x.card)).toEqual(strips(stateAt(base, [], at("13:59:55"))).map((x) => x.card)); // the queue is unchanged
    expect(stateAt(m, [], at("13:55:00")).cameraNotes).toEqual([]);
  });
});

describe("the panel", () => {
  test("lifelines", () => {
    expect(panelAt(base, [], at("14:00:20"), "A-010")!.lifeline).toEqual([
      { at: "13:59:40", text: "Camera first saw it" }, { at: "13:59:53", text: "On your screen, 13 s later, before any check" },
      { at: "13:59:56", text: "Agent added context, 2.8 s later" }]);
    expect(panelAt(base, [], at("13:59:55"), "A-010")!.lifeline[2]).toEqual({ at: "Now", text: "The agent is adding context" });
    expect(panelAt(base, [], at("13:59:55"), "A-002")!.lifeline).toEqual([
      { at: "13:51:10", text: "Camera first saw it" }, { at: "13:51:23", text: "Shown to you as a pre-alert, 13 s later" },
      { at: "13:51:40", text: "High after the agent's check, 17.3 s later" }]);
    expect(panelAt(base, [], at("13:51:30"), "A-002")!.lifeline[2]).toEqual({ at: "Now", text: "Being checked by the agent" });
    expect(panelAt(base, [], at("13:59:55"), "A-009")!.lifeline).toEqual([
      { at: "13:58:50", text: "Camera first saw it" }, { at: "13:59:30", text: "Sent to the agent, 40 s later" },
      { at: "13:59:42", text: "On your screen, 12.7 s later" }]);
    expect(panelAt(base, [], at("13:59:55"), "A-001")!.lifeline[2]).toEqual({ at: "13:50:11", text: "Explained by rule R-001 at once, no agent call" });
    expect(panelAt(noR001, [], at("13:59:55"), "A-001")!.lifeline[2]).toEqual({ at: "13:50:16", text: "Explained by the agent, 5 s later" });
  });

  test("the head of the panel for an object alert", () => {
    const p = panelAt(base, [], at("13:59:55"), "A-009")!;
    expect([p.title, p.camera, p.area, p.word, p.mode]).toEqual(["Unattended object", "CAM-05", "Waiting area", "Medium", "alert"]);
    expect(p.pill).toEqual({ text: "Not acknowledged, waiting 13 s", inverse: false });
    expect(p.pillNote).toBe("Target: acknowledge within 60 s");
    expect([p.part.lead, p.part.text]).toEqual(["Procedure 7.", "A guard checks the object in Waiting area in person. It is not moved before it is checked."]);
    expect(p.part.steps.map((s) => [s.done, s.lead, s.text, s.buttons])).toEqual([
      [true, "Shown to you", "at 13:59:42", []], [false, "Acknowledge,", "to say you are on it", ["acknowledge"]],
      [false, "Close,", "with your name and a reason", ["close"]]]);
    expect(p.can).toEqual({ acknowledge: true, close: true, confirm: false, notRight: false });
    expect(p.checks.map((c) => c.label)).toEqual(["Roster", "Badge log", "Video"]);
    expect(p.nearby).toEqual({ lines: [], last: null, none: "Nothing else on this camera in the last 10 minutes. No camera is next to this one." });
    expect(p.figures.still.label).toBe("CAM-05 at 13:58:50, the place the camera flagged");
    expect(p.figures.still.lead).toBe("The camera saw (object hint).");
    expect([p.figures.clip.label, p.figures.clip.lead]).toEqual(["CAM-05, 13:58:45 to 13:59:15", "Second look at the clip."]);
    expect(p.figures.still.text).toBe("A bag is left unattended on the floor behind the central seating area as a person walks away.");
    expect(panelAt(base, [], at("14:00:20"), "A-010")!.figures.still.text).toBe("A person falls from a chair and lies collapsed on the floor.");
    expect(panelAt(base, [], at("14:00:20"), "A-010")!.figures.clip).toMatchObject({ label: "CAM-04, from 13:59:40", lead: "Latest camera report, 14:00:13.", text: "A person is lying on the floor before getting up." });
    const zone = panelAt(base, [], at("13:59:55"), "A-002")!.figures;
    expect([zone.still.lead, zone.still.text]).toEqual(["The camera saw", "movement in the closed zone. Its person check did not confirm a person."]);
    expect([zone.clip.label, zone.clip.lead]).toEqual(["CAM-01, 13:50:50 to 13:51:23", "The agent asked the clip."]);
    expect(panelAt(base, [], at("13:59:55"), "A-001")!.figures.still.text).toBe("People are present inside the closed zone. Its person check confirmed a person.");
    expect(p.suggest).toBeNull();
    expect(p.log.map((e) => [e.at, e.lead])).toEqual([["13:58:50", "Camera hint."], ["13:59:30", "Sent to the agent,"], ["13:59:42", "Alert shown"], ["Next", ""]]);
    expect(p.log.map((e) => e.text)).toEqual(["A 10-second piece is flagged as an object hint.", "after a 30 s wait to see what followed.",
      "on your screen: medium, unattended object.", "Not acknowledged yet. Not closed."]);
  });

  test("the pills and the note for each standing", () => {
    expect(panelAt(base, [], at("13:59:55"), "A-002")!.pillNote).toBe("No target for a closed-zone alert");
    expect(panelAt(base, [], at("13:59:55"), "A-001")!.pill.text).toBe("Waiting for a person to close it, 9 min 44 s");
    expect(panelAt(base, [], at("13:51:30"), "A-002")!.pill.text).toBe("Pre-alert, being checked since 13:51:23");
    const acked = panelAt(base, [ev("acknowledged", "13:59:50", { card: "A-009" })], at("13:59:55"), "A-009")!;
    expect([acked.pill, acked.pillNote]).toEqual([{ text: "Acknowledged by Guard at 13:59:50", inverse: true }, "Not closed"]);
    expect(acked.part.steps[1]).toEqual({ done: true, lead: "Acknowledged", text: "by Guard at 13:59:50", buttons: [] });
    expect(acked.can).toEqual({ acknowledge: false, close: true, confirm: false, notRight: false });
  });

  test("an explained alert: the rule's words, Confirm and Not right", () => {
    const p = panelAt(base, [], at("13:59:55"), "A-001")!;
    expect([p.mode, p.word, p.part.lead, p.part.text]).toEqual(["explained", "Explained by records", "Rule R-001 says:", "People in the Hall during a booked event are expected."]);
    expect(p.part.steps.map((s) => [s.done, s.lead, s.text, s.buttons])).toEqual([
      [true, "Explained", "by rule R-001 at 13:50:11", []], [false, "Check the explanation,", "then answer", ["confirm", "not_right"]]]);
    expect(p.can).toEqual({ acknowledge: false, close: false, confirm: true, notRight: true });
    expect(p.rule).toEqual({ id: "R-001", name: "Hall: people during a booked event", words: "People in the Hall during a booked event are expected." });
    expect(p.checkedIntro).toBe("By rule R-001, without an agent call. The rule reads the roster only.");
    expect(p.suggest).toBeNull(); // a rule explained it
    const agent = panelAt(noR001, [], at("13:59:55"), "A-001")!;
    expect([agent.part.lead, agent.part.text]).toEqual(["The agent explained it", "from the badge log and the roster."]);
    expect(agent.suggest!.fine).toBe("Opens New rule with CAM-03, person in a closed zone and Sunday 13:50 filled in, and saves it as a draft.");
  });

  test("Suggest a rule is offered on a closed-zone alert no rule explained, never on a fall or an object", () => {
    expect(panelAt(base, [], at("13:59:55"), "A-002")!.suggest!.fine).toBe("Opens New rule with CAM-01, movement in a closed zone and Sunday 13:51 filled in, and saves it as a draft.");
    expect(panelAt(base, [], at("13:59:55"), "A-008")!.suggest).toBeNull();
    expect(panelAt(base, [], at("13:59:55"), "A-009")!.suggest).toBeNull();
    expect(panelAt(base, [], at("13:53:20"), "A-002", at("13:59:55"))!.suggest).toBeNull(); // not while looking back
  });

  test("nearby gives the gap and the place", () => {
    const p = panelAt(base, [], at("13:59:55"), "A-002")!;
    expect(p.nearby.lines).toEqual([
      { card: "A-003", lead: "9 s later, next camera.", text: "A-003 CAM-02 Car park, movement in a closed zone, not acknowledged." },
      { card: "A-007", lead: "3 min 20 s later, next camera.", text: "A-007 CAM-02 Car park, person in a closed zone, not acknowledged." }]);
    expect(p.nearby.last).toBe("This camera's last report: 13:55:04.");
    const oneMinute = panelAt({ ...base, nearby_window_s: 60 }, [], at("13:59:55"), "A-002")!; // only what is within the window
    expect(oneMinute.nearby.lines.map((l) => l.card)).toEqual(["A-003"]);
    const fall = panelAt(base, [], at("14:00:20"), "A-010")!;
    expect(fall.nearby.lines).toEqual([{ card: "A-008", lead: "3 min 8 s earlier, this camera.", text: "A-008 Person on the floor, not acknowledged, waiting 3 min 35 s." }]);
    expect(fall.nearby.last).toBe("This camera's last report: 14:00:13.");
    const rule = panelAt(r004, [], at("13:59:55"), "A-003")!;
    expect(rule.nearby.lines.map((l) => [l.lead, l.text])).toEqual([
      ["9 s earlier, next camera.", "A-002 CAM-01 Drop-off loop, movement in a closed zone, not acknowledged."],
      ["1 min 21 s earlier, next camera.", "A-001 CAM-03 Hall, person in a closed zone, explained by rule R-001."],
      ["3 min 11 s later, this camera.", "A-007 Person in a closed zone, explained by rule R-004."]]);
  });

  test("the log of A-002 keeps pre-alert, label, alert, follow-up, update, opened, acknowledged and closed apart", () => {
    const events = [ev("opened", "13:56:00", { card: "A-002" }), ev("acknowledged", "13:56:10", { card: "A-002" }),
      ev("closed", "13:57:00", { card: "A-002", alerts: ["A-002", "A-005"], what: "real", reason: "Passed to the supervisor", note: "" })];
    const log = panelAt(base, events, at("13:58:00"), "A-002")!.log;
    expect(log.map((e) => [e.at, e.lead])).toEqual([
      ["13:51:10", "Camera first saw it."], ["13:51:23", "Pre-alert"], ["13:51:23", "Label:"], ["13:51:30", "29 camera updates"],
      ["13:51:40", "Alert shown:"], ["13:52:50", "Camera first saw it again."], ["13:53:03", "Follow-up pre-alert"],
      ["13:53:03", "Label:"], ["13:53:09", "Follow-up shown"], ["13:56:00", "Opened"], ["13:56:10", "Acknowledged"], ["13:57:00", "Closed"]]);
    const said = Object.fromEntries(log.map((e) => [`${e.at} ${e.lead}`, e.text]));
    expect(said["13:51:23 Pre-alert"]).toBe("from the camera: movement in a closed zone.");
    expect(said["13:51:23 Label:"]).toBe("person check not confirmed.");
    expect(said["13:51:40 Alert shown:"]).toBe("high. The agent read the badge log, the roster and the clip first, 17.3 s.");
    expect(said["13:53:03 Label:"]).toBe("person check confirmed.");
    expect(said["13:53:09 Follow-up shown"]).toBe("on this card, as A-005. The agent read the badge log, the roster and the procedures again, 6.5 s.");
    expect(said["13:51:30 29 camera updates"]).toBe("until 13:55:04. The last with a sentence, 13:54:52: people are visible standing and walking around parked cars in the closed zone.");
    expect(said["13:56:00 Opened"]).toBe("by Guard.");
    expect(said["13:57:00 Closed"]).toBe("as a real incident by Guard: Passed to the supervisor.");
    expect(panelAt(base, events, at("13:58:00"), "A-002")!.mode).toBe("closed");
  });

  test("a fall's log, and what is left to do", () => {
    const log = panelAt(base, [], at("14:00:20"), "A-010")!.log;
    expect(log.map((e) => [e.at, e.lead])).toEqual([["13:59:40", "Camera first saw it."], ["13:59:53", "Pre-alert"], ["13:59:53", "Alert shown at once:"],
      ["13:59:53", "Second camera alert"], ["13:59:56", "Agent added context,"], ["14:00:02", "Camera update."], ["14:00:13", "Camera update."], ["Next", ""]]);
    expect(log[1].text).toBe("from the camera: person on the floor.");
    expect(log[2].text).toBe("high. Nothing was checked first.");
    expect(log[4].text).toBe("2.8 s later. It read no record.");
    expect(log[3].text).toBe("joined this card: a person falls onto the floor next to a white chair.");
    expect([log[5].text, log[6].text]).toEqual(["A person is seen lying collapsed on the floor in the room view.", "A person is lying on the floor before getting up."]);
    expect(log[log.length - 1]).toEqual({ at: "Next", lead: "", text: "Not acknowledged yet. Not closed.", todo: true });
    expect(panelAt(base, [], at("13:59:55"), "A-001")!.log.slice(-1)[0].text).toBe("Waiting for a person: confirm and close, or treat as an alert.");
  });

  test("while looking back the actions are off and the log stops at that time", () => {
    const p = panelAt(base, [], at("13:53:20"), "A-002", at("13:59:55"))!;
    expect(p.pill.text).toBe("Not acknowledged, waiting 1 min 40 s at that time");
    expect(p.can).toEqual({ acknowledge: false, close: false, confirm: false, notRight: false });
    expect(p.part.off).toBe("Off while looking back. Return to the front to act.");
    expect(p.log.slice(-1)[0]).toEqual({ at: "Later", lead: "", text: "Not shown while you are looking back at 13:53:20.", todo: true });
    expect(p.nearby.last).toBe("This camera's last report: 13:53:13.");
  });

  test("Close is off while the agent is still checking an alert of the card", () => {
    const p = panelAt(base, [], at("13:53:05"), "A-002")!; // A-005 arrived at 13:53:03, its result is in at 13:53:09
    expect([p.can.close, p.closeBlocked]).toEqual([false, "Close is off until the agent's result is in."]);
    expect(panelAt(base, [], at("13:53:09"), "A-002")!.can.close).toBe(true);
    const checking = panelAt(base, [], at("13:51:30"), "A-002")!;
    expect([checking.mode, checking.can.acknowledge, checking.can.close]).toEqual(["checking", true, false]);
  });

  test("instructions and the note of a rule with a video question", () => {
    const m: RunModel = JSON.parse(JSON.stringify(base));
    const a8 = m.cards.find((c) => c.id === "A-008")!.alerts[0];
    a8.marks.instruction = { id: "R-012", text: "Check the chair by the window first." };
    m.cards.find((c) => c.id === "A-003")!.alerts[0].marks.look = { id: "R-013", name: "Car park: a vehicle" };
    expect(panelAt(m, [], at("13:59:55"), "A-008")!.part.instructions).toEqual(["Instruction from rule R-012: Check the chair by the window first."]);
    expect(panelAt(m, [], at("13:59:55"), "A-003")!.part.notes[0]).toContain("Rule R-013 asks the video a question");
  });

  test("a closed card has the words of its Closed by line; an open card has none", () => {
    const real = [ev("acknowledged", "14:00:10", { card: "A-009" }),
      ev("closed", "14:00:30", { card: "A-009", what: "real", reason: "Guard sent, handled on site", note: "", by: "Guard on duty" })];
    expect(panelAt(base, [], at("14:00:40"), "A-009")!.closedLine).toBeNull();
    expect(panelAt(base, real.slice(0, 1), at("14:00:40"), "A-009")!.closedLine).toBeNull();
    expect(panelAt(base, real, at("14:00:40"), "A-009")!.closedLine).toBe("Closed by Guard on duty at 14:00:30: Guard sent, handled on site.");
    // a note goes after the reason, as in the report's timeline; a reason that ends in a full stop is not given two
    const noted = [ev("closed", "14:00:30", { card: "A-009", what: "false_alarm", reason: "Other, see the note", note: "A cleaner's bag.", by: "Guard on duty" })];
    expect(panelAt(base, noted, at("14:00:40"), "A-009")!.closedLine).toBe("Closed by Guard on duty at 14:00:30: Other, see the note (A cleaner's bag).");
    // a confirm of an explained card
    const confirmed = [ev("closed", "13:59:55", { card: "A-001", alerts: ["A-001", "A-004", "A-006"], what: "confirm", reason: "Explanation confirmed", by: "Guard on duty" })];
    expect(panelAt(base, confirmed, at("13:59:55"), "A-001")!.closedLine).toBe("Closed by Guard on duty at 13:59:55: Explanation confirmed.");
    // a line with no name still reads
    const nameless = [ev("closed", "13:59:55", { card: "A-001", alerts: ["A-001", "A-004", "A-006"], what: "confirm", reason: "Explanation confirmed", by: null })];
    expect(panelAt(base, nameless, at("13:59:55"), "A-001")!.closedLine).toBe("Closed at 13:59:55: Explanation confirmed.");
    // looking back to before the close: the card is open again, and so there is no line
    expect(panelAt(base, real, at("14:00:20"), "A-009", at("14:00:40"))!.closedLine).toBeNull();
  });

  test("an object raised again on a camera offers to close the earlier card with the same reason", () => {
    expect(panelAt(neverSeen, [], atNs("12:03:30"), "A-015")!.sameCamera).toBe("A-008");
    expect(panelAt(neverSeen, [], atNs("12:03:30"), "A-014")!.sameCamera).toBeNull(); // A-011 was not confirmed
    expect(panelAt(neverSeen, [], atNs("12:03:30"), "A-015")!.part.lead).toBe("What to do.");
  });
});
