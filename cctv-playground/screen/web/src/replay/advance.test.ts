import { describe, expect, it } from "vitest";
import { advance } from "./advance";

describe("advance", () => {
  it("grows by the wall seconds passed", () => {
    expect(advance(10, 250, 1, 840)).toBeCloseTo(10.25);
    expect(advance(10, 1000, 1, 840)).toBeCloseTo(11);
  });

  it("multiplies by the speed", () => {
    expect(advance(0, 250, 4, 840)).toBeCloseTo(1);
    expect(advance(0, 250, 16, 840)).toBeCloseTo(4);
  });

  it("stops at the duration of the run", () => {
    expect(advance(839.5, 1000, 1, 840)).toBe(840);
    expect(advance(800, 10000, 16, 840)).toBe(840);
  });

  it("does not move when no time passed, and never goes back", () => {
    expect(advance(12, 0, 4, 840)).toBe(12);
    expect(advance(12, -500, 4, 840)).toBe(12);
  });

  it("stays at the end when already there", () => {
    expect(advance(840, 250, 1, 840)).toBe(840);
  });
});
