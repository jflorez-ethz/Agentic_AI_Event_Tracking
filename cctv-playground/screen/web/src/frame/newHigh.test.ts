// The words of the new-alert band, and which alerts it still names.
import { describe, expect, test } from "vitest";
import { bandFor, shownHigh } from "./newHigh";
import type { NewHigh } from "../state/types";

const a010: NewHigh = { card: "A-010", at: 593, title: "Person on the floor", camera: "CAM-04", area: "Staff room" };
const a008: NewHigh = { card: "A-008", at: 405, title: "Person on the floor", camera: "CAM-04", area: "Staff room" };
const a011: NewHigh = { card: "A-011", at: 757, title: "Person in a closed zone", camera: "CAM-07", area: "Stairwell door" };

describe("bandFor", () => {
  test("no new high alert, no band", () => {
    expect(bandFor([], null, 595, true)).toBeNull();
  });

  test("one alert", () => {
    expect(bandFor([a010], null, 595, true)).toEqual({
      strong: "New high alert, 2 s ago.", text: "Person on the floor, CAM-04 Staff room.", open: "A-010", label: "Open A-010" });
  });

  test("the time is the front minus the alert's time, written as a span", () => {
    expect(bandFor([a011], null, 757 + 190, true)?.strong).toBe("New high alert, 3 min 10 s ago.");
    expect(bandFor([a011], null, 757, true)?.strong).toBe("New high alert, 0 s ago.");
  });

  test("several alerts name the newest", () => {
    expect(bandFor([a010, a008], null, 595, true)).toEqual({
      strong: "2 new high alerts.", text: "The newest, 2 s ago: Person on the floor, CAM-04 Staff room.", open: "A-010", label: "Open the newest" });
  });

  test("the newest is found whatever the order of the list", () => {
    expect(bandFor([a008, a010, a011], null, 760, true)).toMatchObject({ strong: "3 new high alerts.", open: "A-011" });
  });

  test("with Sound off the sentence ends with the words", () => {
    expect(bandFor([a010], null, 595, false)?.text).toBe("Person on the floor, CAM-04 Staff room. The sound is off.");
    expect(bandFor([a010, a008], null, 595, false)?.text).toBe("The newest, 2 s ago: Person on the floor, CAM-04 Staff room. The sound is off.");
  });
});

describe("Hide this notice", () => {
  test("alerts at or before the hidden time are not named again", () => {
    expect(bandFor([a010, a008], 593, 595, true)).toBeNull();
    expect(bandFor([a010, a008], 405, 595, true)).toMatchObject({ strong: "New high alert, 2 s ago.", open: "A-010" });
    expect(shownHigh([a011, a010, a008], 593, 800)).toEqual([a011]);
  });

  test("a newer alert brings the band back, with only the newer ones", () => {
    expect(bandFor([a011, a010, a008], 593, 760, true)).toEqual({
      strong: "New high alert, 3 s ago.", text: "Person in a closed zone, CAM-07 Stairwell door.", open: "A-011", label: "Open A-011" });
  });

  test("a hidden time later than the front belongs to a replay that started again, so it hides nothing", () => {
    expect(bandFor([a008], 593, 500, true)).toMatchObject({ open: "A-008" });
    expect(shownHigh([a008], 593, 500)).toEqual([a008]);
  });
});
