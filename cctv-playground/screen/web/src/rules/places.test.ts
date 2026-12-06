import { describe, expect, it } from "vitest";
import { andList, lookedAt, placesIn } from "./places";

describe("the words of a place and of the tick", () => {
  it("joins words with commas and one 'and'", () => {
    expect(andList([])).toBe("");
    expect(andList(["A-003"])).toBe("A-003");
    expect(andList(["A-003", "A-007"])).toBe("A-003 and A-007");
    expect(andList(["A-001", "A-003", "A-007"])).toBe("A-001, A-003 and A-007");
  });

  it("says 'the' and a small first letter for an area, and leaves a camera as it is", () => {
    expect(placesIn({ areas: ["Car park"], cameras: [] })).toBe("the car park");
    expect(placesIn({ areas: ["Lobby", "Waiting area"], cameras: [] })).toBe("the lobby and the waiting area");
    expect(placesIn({ areas: [], cameras: ["CAM-02"] })).toBe("CAM-02");
    expect(placesIn({ areas: ["Hall"], cameras: ["CAM-02", "CAM-03"] })).toBe("the hall, CAM-02 and CAM-03");
  });

  it("writes the sentence of the tick the same way on every view", () => {
    expect(lookedAt(["A-003", "A-007"], "the car park")).toBe("I have looked at A-003 and A-007. This activity is normal in the car park at that time.");
    expect(lookedAt(["A-003"], "CAM-02")).toBe("I have looked at A-003. This activity is normal in CAM-02 at that time.");
  });
});
