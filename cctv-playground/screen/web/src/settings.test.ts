import { afterEach, describe, expect, it, vi } from "vitest";
import { recall, remember } from "./settings";

afterEach(() => vi.unstubAllGlobals());

function fakeStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
  };
}

describe("remember and recall", () => {
  it("gives the fallback when nothing is stored", () => {
    vi.stubGlobal("localStorage", fakeStorage());
    expect(recall("gs.theme", "light")).toBe("light");
  });

  it("gives back what was remembered", () => {
    vi.stubGlobal("localStorage", fakeStorage());
    remember("gs.theme", "dark");
    expect(recall("gs.theme", "light")).toBe("dark");
  });

  it("is safe when there is no storage", () => {
    vi.stubGlobal("localStorage", undefined);
    expect(() => remember("gs.sound", "off")).not.toThrow();
    expect(recall("gs.sound", "on")).toBe("on");
  });

  it("is safe when the storage refuses", () => {
    const refusing = {
      getItem: () => { throw new Error("blocked"); },
      setItem: () => { throw new Error("blocked"); },
    };
    vi.stubGlobal("localStorage", refusing);
    expect(() => remember("gs.images", "off")).not.toThrow();
    expect(recall("gs.images", "on")).toBe("on");
  });
});
