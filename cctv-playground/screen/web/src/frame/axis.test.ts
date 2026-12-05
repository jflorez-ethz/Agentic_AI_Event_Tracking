import { describe, expect, it } from "vitest";
import { axisLabels } from "./axis";

describe("axisLabels", () => {
  it("gives a label every 2 minutes, from the start to the end", () => {
    const labels = axisLabels("2018-03-11T13:50:00", 840);
    expect(labels.map((l) => l.label)).toEqual(["13:50", "13:52", "13:54", "13:56", "13:58", "14:00", "14:02", "14:04"]);
    expect(labels.map((l) => l.pct)).toEqual([0, 14.29, 28.57, 42.86, 57.14, 71.43, 85.71, 100]);
  });

  it("works for a run that starts on the hour", () => {
    const labels = axisLabels("2026-01-01T12:00:00", 600);
    expect(labels.map((l) => l.label)).toEqual(["12:00", "12:02", "12:04", "12:06", "12:08", "12:10"]);
    expect(labels.map((l) => l.pct)).toEqual([0, 20, 40, 60, 80, 100]);
  });
});
