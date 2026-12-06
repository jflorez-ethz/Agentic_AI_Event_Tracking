import { describe, expect, it } from "vitest";
import { readAddress } from "./address";
import type { RunModel } from "./state/types";

const model = { run: { id: "r", name: "x", line: "y", start: "2018-03-11T13:50:00", duration_s: 840, site_records: true, rules_on: true } } as unknown as RunModel;

describe("readAddress", () => {
  it("is empty for an empty query", () => {
    expect(readAddress("")).toEqual({ run: null, t: null, open: null, theme: null, bar: null });
  });

  it("reads the run, the card, the theme and the bar", () => {
    expect(readAddress("?run=20261204-141838&open=A-009&theme=dark&bar=open")).toEqual({
      run: "20261204-141838", t: null, open: "A-009", theme: "dark", bar: "open",
    });
  });

  it("ignores a theme that is not light or dark, and a bar that is not open", () => {
    const a = readAddress("?theme=purple&bar=wide");
    expect(a.theme).toBeNull();
    expect(a.bar).toBeNull();
  });

  it("gives no time without a model, because seconds need the run start", () => {
    expect(readAddress("?t=13:59:55").t).toBeNull();
  });

  it("turns t into seconds since the run start", () => {
    expect(readAddress("?t=13:59:55", model).t).toBe(595);
    expect(readAddress("?t=13:50:00", model).t).toBe(0);
  });

  it("keeps t inside the run", () => {
    expect(readAddress("?t=13:40:00", model).t).toBe(0);
    expect(readAddress("?t=15:00:00", model).t).toBe(840);
  });

  it("ignores a time that is not HH:MM:SS", () => {
    expect(readAddress("?t=soon", model).t).toBeNull();
    expect(readAddress("?t=13:59", model).t).toBeNull();
    expect(readAddress("?t=25:00:00", model).t).toBeNull();
  });

  it("reads a run that goes past midnight", () => {
    const night = { run: { ...model.run, start: "2026-01-01T23:55:00", duration_s: 600 } } as unknown as RunModel;
    expect(readAddress("?t=00:02:00", night).t).toBe(420);
  });

  it("ignores an empty value", () => {
    expect(readAddress("?run=&open=").run).toBeNull();
    expect(readAddress("?run=&open=").open).toBeNull();
  });
});
