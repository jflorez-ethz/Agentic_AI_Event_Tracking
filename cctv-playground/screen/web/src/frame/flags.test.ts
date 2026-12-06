import { describe, expect, it } from "vitest";
import { flagShifts, timeAt } from "./flags";

describe("timeAt", () => {
  it("turns a place on the tape into whole seconds of the run", () => {
    expect(timeAt(100, 100, 1000, 840)).toBe(0);
    expect(timeAt(600, 100, 1000, 840)).toBe(420);
    expect(timeAt(1050, 100, 1000, 840)).toBe(798);   // 95% of the width
  });

  it("stays inside the run when the pointer is outside the tape", () => {
    expect(timeAt(20, 100, 1000, 840)).toBe(0);
    expect(timeAt(2000, 100, 1000, 840)).toBe(840);
  });

  it("gives 0 for a tape that has no width yet", () => {
    expect(timeAt(500, 100, 0, 840)).toBe(0);
  });
});

describe("flagShifts", () => {
  it("centres both flags on their lines when there is room", () => {
    expect(flagShifts(300, 700, 130, 100, 1000)).toEqual(["centre", "centre"]);
  });

  it("puts the first flag to the left of its line and the second to the right when they would overlap", () => {
    expect(flagShifts(700, 760, 130, 100, 1000)).toEqual(["left", "right"]);
    expect(flagShifts(700, 700 + 115 + 7, 130, 100, 1000)).toEqual(["left", "right"]);   // closer than half of both widths plus the gap
  });

  it("leaves them centred when they just clear each other", () => {
    expect(flagShifts(500, 500 + 115 + 8, 130, 100, 1000)).toEqual(["centre", "centre"]);
  });

  it("starts a flag at its line when centring would cross the left edge, and ends it there at the right edge", () => {
    expect(flagShifts(10, 700, 130, 100, 1000)).toEqual(["right", "centre"]);
    expect(flagShifts(300, 990, 130, 100, 1000)).toEqual(["centre", "left"]);
  });

  it("centres both while the tape has not been measured", () => {
    expect(flagShifts(10, 20, 0, 0, 0)).toEqual(["centre", "centre"]);
  });
});
