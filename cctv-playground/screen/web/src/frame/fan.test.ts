import { describe, expect, it } from "vitest";
import { fanOut } from "./fan";

const px = (percents: number[], width: number) => percents.map((p) => (p * width) / 100);

describe("fanOut", () => {
  it("does not move marks that are far apart", () => {
    expect(fanOut([1.3, 11.9, 34.5, 90.1], 1000)).toEqual([1.3, 11.9, 34.5, 90.1]);
  });

  it("leaves a mark that is exactly the minimum away where it is", () => {
    expect(fanOut([10, 11.4], 1000)).toEqual([10, 11.4]);
  });

  it("moves a mark that is too close to the one before it, to the right", () => {
    const out = fanOut([10, 10.5], 1000);
    expect(out[0]).toBe(10);
    expect(px(out, 1000)[1] - px(out, 1000)[0]).toBeCloseTo(14);
  });

  it("puts three marks at the same place 14 px apart", () => {
    const out = px(fanOut([50, 50, 50], 1000), 1000);
    expect(out[0]).toBeCloseTo(500);
    expect(out[1] - out[0]).toBeCloseTo(14);
    expect(out[2] - out[1]).toBeCloseTo(14);
  });

  it("pushes a chain: a mark close to a pushed mark is pushed too", () => {
    const out = px(fanOut([10, 10.5, 11.5], 1000), 1000);
    expect(out[1] - out[0]).toBeGreaterThanOrEqual(14 - 1e-9);
    expect(out[2] - out[1]).toBeGreaterThanOrEqual(14 - 1e-9);
  });

  it("never goes past 100 percent: the whole run shifts left", () => {
    const out = fanOut([100, 100, 100], 1000);
    expect(Math.max(...out)).toBeLessThanOrEqual(100);
    const p = px(out, 1000);
    expect(p[2]).toBeCloseTo(1000);
    expect(p[1]).toBeCloseTo(986);
    expect(p[0]).toBeCloseTo(972);
  });

  it("shifts only the crowded run, not the marks far to its left", () => {
    const out = fanOut([20, 99.5, 100, 100], 1000);
    expect(out[0]).toBe(20);
    expect(Math.max(...out)).toBeLessThanOrEqual(100);
    const p = px(out, 1000);
    expect(p[3] - p[2]).toBeCloseTo(14);
    expect(p[2] - p[1]).toBeCloseTo(14);
  });

  it("uses the minimum it is given", () => {
    const p = px(fanOut([50, 50], 1000, 20), 1000);
    expect(p[1] - p[0]).toBeCloseTo(20);
  });

  it("returns the percents unchanged when the width is not known yet", () => {
    expect(fanOut([5, 5, 5], 0)).toEqual([5, 5, 5]);
  });

  it("handles no marks", () => {
    expect(fanOut([], 800)).toEqual([]);
  });
});
