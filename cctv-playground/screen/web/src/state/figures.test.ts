// Addition 1, items 1 to 3: where in the clip the alert's moment is, and what fills the still's place.
import { describe, expect, test } from "vitest";
import baseJson from "./fixtures/base-starter.json";
import neverSeenJson from "./fixtures/never-seen.json";
import { frameNote, panelAt } from "./panel";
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

describe("the still's place, filled from the clip (item 2)", () => {
  const clipOk = (m: RunModel, card: string, start: number | null) => {
    media(m, card).clip = { ...media(m, card).clip, ok: true, reason: null, start };
  };

  test("a card with a clip and no still takes a frame of the clip at the time the camera flagged", () => {
    const m = fresh();
    clipOk(m, "A-009", at(m, "13:58:45"));
    expect(figuresOf(m, "A-009").still.fromClip).toEqual({ seek: 5, moment: "13:58:50", first: "13:58:45", own: false });
  });

  test("with a still there, or a source that is off, or no clip, nothing is taken from the clip", () => {
    const m = fresh();
    clipOk(m, "A-009", at(m, "13:58:45"));
    media(m, "A-009").still = { ...media(m, "A-009").still, ok: true, reason: null };
    expect(figuresOf(m, "A-009").still.fromClip).toBeNull();
    const off = fresh();
    media(off, "A-009").still = { ...media(off, "A-009").still, ok: false, reason: "source_off" };
    media(off, "A-009").clip = { ...media(off, "A-009").clip, ok: true, reason: null, start: 0 };
    expect(figuresOf(off, "A-009").still.fromClip).toBeNull();
    expect(figuresOf(fresh(), "A-009").still.fromClip).toBeNull();     // the sample: no clip either
  });

  test("an unplayable still is filled too, and a clip of unknown start gives no first time", () => {
    const m = fresh();
    media(m, "A-009").still = { ...media(m, "A-009").still, ok: false, reason: "unplayable" };
    clipOk(m, "A-009", null);
    expect(figuresOf(m, "A-009").still.fromClip).toEqual({ seek: null, moment: "13:58:50", first: null, own: false });
  });

  test("the words under the frame say where it is from", () => {
    expect(frameNote({ seek: 5, moment: "13:58:50", first: "13:58:45", own: false }, 5)).toBe("A frame from the clip at 13:58:50.");
    expect(frameNote({ seek: 90, moment: "13:58:50", first: "13:57:20", own: false }, 0)).toBe("A frame from the clip at 13:57:20, its first picture.");
    expect(frameNote({ seek: null, moment: "13:58:50", first: null, own: false }, 0)).toBe("A frame from the start of the clip.");
  });
});

describe("a card with neither still nor clip: the camera's own recording (item 3)", () => {
  test("the fight of the never-seen run takes its frame from the camera's recording at the time the camera flagged", () => {
    const m = structuredClone(neverSeenJson) as unknown as RunModel;
    const c = m.cards.find((x) => x.id === "A-001")!;
    c.media.clip = { ...c.media.clip, ok: true, reason: null, start: 0, own: true };
    const f = panelAt(m, [], toS(m, "2026-01-01T12:03:30"), "A-001")!.figures;
    expect(f.still.fromClip).toEqual({ seek: 20, moment: "12:00:20", first: "12:00:00", own: true });
    expect(f.clip.seek).toBe(20);
    expect(f.clip.lead).toBe("The camera's own recording.");
  });

  test("the words under the frame name the camera's recording", () => {
    expect(frameNote({ seek: 20, moment: "12:00:20", first: "12:00:00", own: true }, 20)).toBe("A frame from the camera's own recording at 12:00:20.");
    expect(frameNote({ seek: 900, moment: "12:15:00", first: "11:59:50", own: true }, 0)).toBe("A frame from the camera's own recording at 11:59:50, its first picture.");
    expect(frameNote({ seek: null, moment: "12:00:20", first: null, own: true }, 0)).toBe("A frame from the start of the camera's own recording.");
  });
});
