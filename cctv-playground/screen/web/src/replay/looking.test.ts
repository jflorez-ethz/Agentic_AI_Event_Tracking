// The rules of looking back that need no screen: where a look goes, and which card "Previous alert" and "Next alert" reach.
import { describe, expect, it } from "vitest";
import baseJson from "../state/fixtures/base-starter.json";
import { stateAt } from "../state/stateAt";
import type { RunModel } from "../state/types";
import { afterNext, lookTarget, previousAlertAt } from "./looking";

const base = baseJson as unknown as RunModel;

describe("lookTarget", () => {
  it("looks at a time before the front, in whole seconds", () => {
    expect(lookTarget(595, 200)).toBe(200);
    expect(lookTarget(595, 200.9)).toBe(200);
    expect(lookTarget(595, 594)).toBe(594);
  });

  it("gives null, which means return to the front, for the front itself and for any later time", () => {
    expect(lookTarget(595, 595)).toBeNull();
    expect(lookTarget(595, 595.5)).toBeNull();   // the same whole second as the front
    expect(lookTarget(595, 700)).toBeNull();
  });

  it("never looks before the start of the run", () => {
    expect(lookTarget(595, -5)).toBe(0);
  });
});

describe("previousAlertAt", () => {
  it("is the same card time as the state function's previousAt, at every second of the run", () => {
    for (let t = 0; t <= base.run.duration_s; t += 7) {
      expect(previousAlertAt(base, t)).toBe(stateAt(base, [], t).previousAt);
    }
  });

  it("has nothing before the first card", () => {
    const first = Math.min(...base.cards.map((c) => c.appears_at));
    expect(previousAlertAt(base, first)).toBeNull();
    expect(previousAlertAt(base, first + 1)).toBe(first);
  });
});

describe("afterNext", () => {
  it("moves the front forward when the guard is at the front", () => {
    expect(afterNext(700, 595, false)).toEqual({ move: "front", to: 700 });
    expect(afterNext(null, 595, false)).toEqual({ move: "none" });
  });

  it("looks at the next card while that is still before the front", () => {
    expect(afterNext(300, 595, true)).toEqual({ move: "look", to: 300 });
    expect(afterNext(594, 595, true)).toEqual({ move: "look", to: 594 });
  });

  it("returns to the front when the next card is at the front or later, or there is none", () => {
    expect(afterNext(595, 595, true)).toEqual({ move: "return" });
    expect(afterNext(700, 595, true)).toEqual({ move: "return" });
    expect(afterNext(null, 595, true)).toEqual({ move: "return" });
  });
});
