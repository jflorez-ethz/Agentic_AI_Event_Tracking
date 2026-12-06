// What a screen reader gets from the new-alert band: the alert's own time, never "2 s ago".
import { describe, expect, test } from "vitest";
import { spokenFor } from "./newHigh";
import type { NewHigh } from "../state/types";

const a010: NewHigh = { card: "A-010", at: 593, title: "Person on the floor", camera: "CAM-04", area: "Staff room" };
const a008: NewHigh = { card: "A-008", at: 405, title: "Person on the floor", camera: "CAM-04", area: "Staff room" };

describe("spokenFor", () => {
  test("nothing to say, nothing spoken", () => {
    expect(spokenFor([], null, 595, true, () => "x")).toBeNull();
  });

  test("one alert: its own time, and the same words however long ago it was", () => {
    const words = "New high alert at 13:59:53. Person on the floor, CAM-04 Staff room.";
    expect(spokenFor([a010], null, 595, true, () => "13:59:53")).toBe(words);
    expect(spokenFor([a010], null, 599, true, () => "13:59:53")).toBe(words);
    expect(spokenFor([a010], null, 840, true, () => "13:59:53")).toBe(words);
  });

  test("several alerts: the count, and the newest one's time", () => {
    expect(spokenFor([a008, a010], null, 595, true, () => "13:59:53"))
      .toBe("2 new high alerts. The newest came at 13:59:53: Person on the floor, CAM-04 Staff room.");
  });

  test("with Sound off the sentence ends with the words, as the band does", () => {
    expect(spokenFor([a010], null, 595, false, () => "13:59:53")).toBe("New high alert at 13:59:53. Person on the floor, CAM-04 Staff room. The sound is off.");
  });

  test("a hidden alert is not spoken", () => {
    expect(spokenFor([a010, a008], 593, 595, true, () => "x")).toBeNull();
  });
});
