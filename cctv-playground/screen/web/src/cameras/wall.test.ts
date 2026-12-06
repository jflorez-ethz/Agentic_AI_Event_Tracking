// Addition 1, item 6: the Cameras view. The grid, the alert a tile carries, and the notes of a tile.
import { describe, expect, test } from "vitest";
import baseJson from "../state/fixtures/base-starter.json";
import neverSeenJson from "../state/fixtures/never-seen.json";
import { stateAt } from "../state/stateAt";
import { toS } from "../state/time";
import type { RunModel, SessionEvent } from "../state/types";
import { bestGrid, tileAlert, tileNotes, tiles } from "./wall";

const base = baseJson as unknown as RunModel;
const neverSeen = neverSeenJson as unknown as RunModel;
const at = (hms: string) => toS(base, `2018-03-11T${hms}`);

describe("the grid", () => {
  test("seven cameras in a wide stage: a grid of 4 by 2 gives the biggest pictures", () => {
    const g = bestGrid(7, 1872, 860, 10, 70);
    expect([g.cols, g.rows]).toEqual([4, 2]);
    expect(g.videoHeight).toBeGreaterThan(200);
  });
  test("fifteen cameras at 1440 by 900 still fit, five by three", () => {
    const g = bestGrid(15, 1392, 700, 10, 70);
    expect([g.cols, g.rows]).toEqual([5, 3]);
    expect(g.videoHeight).toBeGreaterThan(100);
  });
  test("every camera has a cell, and no row is empty", () => {
    for (let n = 1; n <= 20; n++) {
      const g = bestGrid(n, 1300, 600, 10, 70);
      expect(g.cols * g.rows).toBeGreaterThanOrEqual(n);
      expect(g.cols * (g.rows - 1)).toBeLessThan(n);
    }
  });
  test("a stage with no room gives no video height", () => {
    expect(bestGrid(15, 300, 200, 10, 70).videoHeight).toBeLessThan(40);
  });
});

describe("the alert a tile carries", () => {
  test("a camera with an open card carries its standing, with the strip's word", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(tileAlert(s, "CAM-05")).toMatchObject({ card: "A-009", standing: "medium", word: "Medium", more: 0 });
    expect(tileAlert(s, "CAM-04")).toMatchObject({ standing: "high", word: "High", more: 1 });   // A-008 and A-010
    expect(tileAlert(s, "CAM-03")).toMatchObject({ card: "A-001", standing: "explained", word: "Explained by records" });
    expect(tileAlert(s, "CAM-06")).toBeNull();
  });
  test("the highest standing wins, then the queue's order", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(tileAlert(s, "CAM-04")!.card).toBe(s.groups.flatMap((g) => g.strips).find((x) => x.camera === "CAM-04")!.card);
  });
  test("an acknowledged card still counts; a closed one does not", () => {
    const ev = (type: string, card: string, hms: string, more: Partial<SessionEvent> = {}): SessionEvent =>
      ({ type, card, replay_time: `2018-03-11T${hms}`, by: "Guard", ...more });
    const ack = stateAt(base, [ev("acknowledged", "A-009", "13:59:50")], at("13:59:55"));
    expect(tileAlert(ack, "CAM-05")).toMatchObject({ card: "A-009" });
    const closed = stateAt(base, [ev("closed", "A-009", "13:59:52", { alerts: ["A-009"], what: "real", reason: "x", note: "", decisions: [] })], at("13:59:55"));
    expect(tileAlert(closed, "CAM-05")).toBeNull();
  });
  test("nothing before the card is on screen", () => {
    expect(tileAlert(stateAt(base, [], at("13:58:00")), "CAM-05")).toBeNull();
  });
});

describe("the tiles", () => {
  test("one per camera of the run, in the run's order, with its area and credit", () => {
    const list = tiles(neverSeen);
    expect(list.map((t) => t.id)).toEqual(neverSeen.cameras.map((c) => c.id));
    expect(list).toHaveLength(15);
    expect(list[0]).toMatchObject({ id: "NS-121", area: "Public area" });
  });
  test("the notes of a tile: the camera's status, and where the recording is", () => {
    const s = stateAt(base, [], at("13:59:55"));
    expect(tileNotes(base, s, "CAM-01", { start: 0, duration: 840 }, at("13:59:55"))).toEqual([]);
    expect(tileNotes(base, s, "CAM-01", { start: 700, duration: 60 }, at("13:59:55"))).toEqual(["The recording of this camera starts at 14:01:40."]);
    expect(tileNotes(base, s, "CAM-01", { start: 0, duration: 300 }, at("13:59:55"))).toEqual(["The recording of this camera ended at 13:55:00."]);
    const note = { camera: "CAM-01", area: "Drop-off loop", state: "degraded" as const, since: at("13:57:17") };
    expect(tileNotes(base, { ...s, cameraNotes: [note] }, "CAM-01", null, at("13:59:55"))).toEqual(["Degraded since 13:57:17: its picture cannot be judged."]);
    const nj = { ...note, state: "not judged" as const };
    expect(tileNotes(base, { ...s, cameraNotes: [nj] }, "CAM-01", null, at("13:59:55"))).toEqual(["Not judged since 13:57:17: an alert here may be missed."]);
  });
});
