// Addition 1, items 1 to 3: where in the clip the alert's moment is, and what fills the still's place.
import { describe, expect, test } from "vitest";
import baseJson from "./fixtures/base-starter.json";
import { panelAt } from "./panel";
import { toS } from "./time";
import type { RunModel } from "./types";

const fresh = () => structuredClone(baseJson) as unknown as RunModel;
const at = (m: RunModel, hms: string) => toS(m, `2018-03-11T${hms}`);
const figuresOf = (m: RunModel, card: string, hms = "13:59:55") => panelAt(m, [], at(m, hms), card)!.figures;
const media = (m: RunModel, card: string) => m.cards.find((c) => c.id === card)!.media;

describe("the moment in the clip (item 1)", () => {
  test("is the time the camera flagged, counted from the clip's first picture", () => {
    const m = fresh();
    media(m, "A-009").clip = { ...media(m, "A-009").clip, ok: true, reason: null, start: at(m, "13:58:45") };
    expect(media(m, "A-009").still.at).toBe(at(m, "13:58:50"));
    expect(figuresOf(m, "A-009").clip.seek).toBe(5);
  });

  test("is not known when the clip's start is not known", () => {
    const m = fresh();
    media(m, "A-009").clip = { ...media(m, "A-009").clip, ok: true, reason: null, start: null };
    expect(figuresOf(m, "A-009").clip.seek).toBeNull();
  });

  test("is not used when the clip starts after it", () => {
    const m = fresh();
    media(m, "A-009").clip = { ...media(m, "A-009").clip, ok: true, reason: null, start: at(m, "13:59:00") };
    expect(figuresOf(m, "A-009").clip.seek).toBeNull();
  });

  test("of the camera's own recording, which starts with the run, is the time itself", () => {
    const m = fresh();
    media(m, "A-008").clip = { ...media(m, "A-008").clip, ok: true, reason: null, start: 0 };
    expect(figuresOf(m, "A-008").clip.seek).toBe(media(m, "A-008").still.at);
  });
});
