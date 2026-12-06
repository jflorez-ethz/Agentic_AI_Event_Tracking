import { describe, expect, it } from "vitest";
import type { SessionAnswer, Written } from "../api";
import { mergeWritten } from "./merge";

const line = (type: string, card?: string) => ({ type, replay_time: "2018-03-11T14:00:41", by: "Guard on duty", ...(card ? { card } : {}) });
const session = { run: "r1", started: true, on_shift: "Guard on duty", front: "2018-03-11T14:00:40", events: [line("session_start")], model: {} } as unknown as SessionAnswer;

describe("mergeWritten", () => {
  it("adds the new lines after the old ones, and takes the front", () => {
    const answer: Written = { front: "2018-03-11T14:00:41", events: [line("opened", "A-009")] };
    const next = mergeWritten(session, answer);
    expect(next.events.map((e) => e.type)).toEqual(["session_start", "opened"]);
    expect(next.front).toBe("2018-03-11T14:00:41");
    expect(next.on_shift).toBe("Guard on duty");
  });

  it("keeps what it had when the answer brings nothing new", () => {
    const next = mergeWritten(session, { front: null, events: [] });
    expect(next.events).toBe(session.events);
    expect(next.front).toBe("2018-03-11T14:00:40");
  });

  it("takes a new name when the answer has one", () => {
    expect(mergeWritten(session, { front: null, events: [], on_shift: "Night guard" }).on_shift).toBe("Night guard");
  });

  it("takes the lines of a report draft the same way", () => {
    const draft = { title: "t", summary: "s", timeline: [], context_checked: [], open_points: [], flags: [], checks: "c",
      front: "2018-03-11T14:00:40", events: [line("report_drafted", "A-009")] };
    const next = mergeWritten(session, draft);
    expect(next.events.map((e) => e.type)).toEqual(["session_start", "report_drafted"]);
  });
});
