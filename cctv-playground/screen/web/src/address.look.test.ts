import { describe, expect, it } from "vitest";
import { readLook } from "./address";
import type { RunModel } from "./state/types";

const model = { run: { id: "r", name: "x", line: "y", start: "2018-03-11T13:50:00", duration_s: 840, site_records: true, rules_on: true } } as unknown as RunModel;

describe("readLook", () => {
  it("turns look into seconds since the run start", () => {
    expect(readLook("?look=13:53:20", model)).toBe(200);
    expect(readLook("?t=13:59:55&look=13:50:00", model)).toBe(0);
  });

  it("keeps look inside the run", () => {
    expect(readLook("?look=15:00:00", model)).toBe(840);
  });

  it("gives nothing without a model, without the key, or for a time that is not HH:MM:SS", () => {
    expect(readLook("?look=13:53:20")).toBeNull();
    expect(readLook("?t=13:59:55", model)).toBeNull();
    expect(readLook("?look=soon", model)).toBeNull();
    expect(readLook("?look=13:53", model)).toBeNull();
  });
});
