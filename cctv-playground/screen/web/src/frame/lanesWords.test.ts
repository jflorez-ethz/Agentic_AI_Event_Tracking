// The sentence a screen reader gets for the lanes of the unfolded replay bar.
import { describe, expect, test } from "vitest";
import baseJson from "../state/fixtures/base-starter.json";
import neverSeenJson from "../state/fixtures/never-seen.json";
import { stateAt, tapeSentence } from "../state/stateAt";
import { toS } from "../state/time";
import type { RunModel } from "../state/types";
import { lanesSentence } from "./lanesWords";

const base = baseJson as unknown as RunModel;
const neverSeen = neverSeenJson as unknown as RunModel;
const atBase = (hms: string) => toS(base, `2018-03-11T${hms}`);
const atNever = (hms: string) => toS(neverSeen, `2026-01-01T${hms}`);

describe("lanesSentence", () => {
  test("it starts with the tape sentence of the unfolded bar", () => {
    const front = atBase("13:59:55");
    const state = stateAt(base, [], front, "A-009");
    expect(lanesSentence(base, state, front).startsWith(tapeSentence(base, state, false, front) + " ")).toBe(true);
  });

  test("one part per camera at 13:59:55, and analysis on for all 7 cameras", () => {
    const front = atBase("13:59:55");
    const words = lanesSentence(base, stateAt(base, [], front, "A-009"), front);
    for (const part of ["CAM-01: 1 high.", "CAM-02: 2 high.", "CAM-03: 1 explained by records.", "CAM-05: 1 medium.", "CAM-06: none.", "CAM-07: 1 ahead."]) {
      expect(words).toContain(` ${part} `);
    }
    expect(words).toMatch(/ CAM-04: [^.]*\. /);
    expect(words.endsWith(" Analysis is on for all 7 cameras.")).toBe(true);
    // the parts come in the order of the lanes
    const places = ["CAM-01:", "CAM-02:", "CAM-03:", "CAM-04:", "CAM-05:", "CAM-06:", "CAM-07:"].map((p) => words.indexOf(p));
    expect([...places].sort((a, b) => a - b)).toEqual(places);
  });

  test("two camera periods: the ending names both cameras and counts the others", () => {
    const m: RunModel = { ...base, cameras: base.cameras.map((c) => c.id === "CAM-06" ? { ...c, degraded: [[437, 840]] } : c.id === "CAM-07" ? { ...c, not_judged: [[538, 600]] } : c) };
    const front = atBase("13:59:55");
    const words = lanesSentence(m, stateAt(m, [], front, "A-009"), front);
    expect(words.endsWith(" CAM-06 is degraded and CAM-07 is not judged. Analysis is on for the other 5 cameras.")).toBe(true);
    expect(words).not.toContain("Analysis is on for all");
  });

  test("one camera period: one name and the other 6 cameras", () => {
    const m: RunModel = { ...base, cameras: base.cameras.map((c) => c.id === "CAM-07" ? { ...c, not_judged: [[538, 600]] } : c) };
    const front = atBase("13:59:55");
    expect(lanesSentence(m, stateAt(m, [], front), front).endsWith(" CAM-07 is not judged. Analysis is on for the other 6 cameras.")).toBe(true);
  });

  test("a camera with no mark yet reads none, and the ahead mark is the only one at 13:50:05", () => {
    const front = atBase("13:50:05");
    const words = lanesSentence(base, stateAt(base, [], front), front);
    expect(words).toContain(" CAM-03: 1 ahead. ");
    for (const camera of ["CAM-01", "CAM-02", "CAM-04", "CAM-05", "CAM-06", "CAM-07"]) expect(words).toContain(` ${camera}: none. `);
  });

  test("a mark that is being checked reads being checked", () => {
    const front = atBase("13:51:30");
    expect(lanesSentence(base, stateAt(base, [], front), front)).toContain(" CAM-01: 1 being checked.");
  });

  test("several kinds on one camera are joined with a comma", () => {
    const front = atBase("13:59:55");
    const state = stateAt(base, [], front);
    const lanes = state.lanes.map((l) => l.camera === "CAM-06"
      ? { ...l, marks: [{ card: "X", at: 1, shape: "triangle" as const }, { card: "Y", at: 2, shape: "diamond" as const }, { card: "Z", at: 3, shape: "dashed" as const }] }
      : l);
    expect(lanesSentence(base, { ...state, lanes }, front)).toContain(" CAM-06: 1 high, 1 medium, 1 ahead. ");
  });

  test("on a run without site records a ring is not confirmed by the agent", () => {
    const front = atNever("12:03:30");
    const state = stateAt(neverSeen, [], front);
    const ring = state.lanes.find((l) => l.marks.some((m) => m.shape === "ring"));
    expect(ring).toBeDefined();
    const words = lanesSentence(neverSeen, state, front);
    expect(words).toContain(" not confirmed by the agent");
    expect(words).not.toContain("explained by records");
    expect(words.endsWith(` Analysis is on for all ${neverSeen.cameras.length} cameras.`)).toBe(true);
  });
});
