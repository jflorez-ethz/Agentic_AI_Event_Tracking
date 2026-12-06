import { describe, expect, it } from "vitest";
import { closeMissing, draftFailure, firstSentenceSmall, nextAlert, readyToClose } from "./closing";

describe("the words of the close form", () => {
  it("takes the first sentence of the procedure, with a small first letter", () => {
    expect(firstSentenceSmall("A guard checks the object in Waiting area in person. It is not moved before it is checked."))
      .toBe("a guard checks the object in Waiting area in person.");
    expect(firstSentenceSmall("Check on the person at once.")).toBe("check on the person at once.");
    expect(firstSentenceSmall("")).toBe("");
  });

  it("keeps a first word that is a name or an id", () => {
    expect(firstSentenceSmall("CAM-05 needs a look. Then go.")).toBe("CAM-05 needs a look.");
    expect(firstSentenceSmall("A-009 is open.")).toBe("A-009 is open.");
  });

  it("splits the server's sentence into the bold lead and the rest", () => {
    expect(draftFailure("The report text was not drafted. RuntimeError: The service did not answer."))
      .toEqual({ lead: "The report text was not drafted.", rest: "RuntimeError: The service did not answer." });
    expect(draftFailure("The report text was not drafted.")).toEqual({ lead: "The report text was not drafted.", rest: "" });
    expect(draftFailure("The local server is not answering."))
      .toEqual({ lead: "The report text was not drafted.", rest: "The local server is not answering." });
  });

  it("is ready when an answer, a reason, a name and, for Other, a note are there", () => {
    const base = { what: "real" as const, reason: "Guard sent", note: "", other: "Other, see the note", onShift: "Guard on duty" };
    expect(readyToClose(base)).toBe(true);
    expect(readyToClose({ ...base, what: null })).toBe(false);
    expect(readyToClose({ ...base, reason: "" })).toBe(false);
    expect(readyToClose({ ...base, onShift: null })).toBe(false);
    expect(readyToClose({ ...base, reason: "Other, see the note" })).toBe(false);
    expect(readyToClose({ ...base, reason: "Other, see the note", note: "  " })).toBe(false);
    expect(readyToClose({ ...base, reason: "Other, see the note", note: "A cleaner" })).toBe(true);
  });
});

describe("the line beside Close this alert while it is off", () => {
  const base = { what: "real" as const, reason: "Guard sent", note: "", other: "Other, see the note", onShift: "Guard on duty" };
  it("is empty when the button is on", () => {
    expect(closeMissing(base)).toBeNull();
    expect(closeMissing({ ...base, reason: "Other, see the note", note: "A cleaner" })).toBeNull();
  });
  it("names the first thing that is missing", () => {
    expect(closeMissing({ ...base, what: null, reason: "" })).toBe("Choose what it was first.");
    expect(closeMissing({ ...base, reason: "" })).toBe("Choose a reason first.");
    expect(closeMissing({ ...base, reason: "Other, see the note" })).toBe("Write a note first: the reason is \u201cOther, see the note\u201d.");
    expect(closeMissing({ ...base, reason: "Other, see the note", note: "  ", onShift: null })).toBe("Write a note first: the reason is \u201cOther, see the note\u201d.");
    expect(closeMissing({ ...base, onShift: null })).toBe("Set the name on shift first.");
  });
  it("agrees with readyToClose", () => {
    for (const what of ["real", null] as const) for (const reason of ["", "Guard sent", "Other, see the note"]) for (const note of ["", "x"]) for (const onShift of [null, "G"]) {
      const a = { what, reason, note, other: "Other, see the note", onShift };
      expect(closeMissing(a) === null).toBe(readyToClose(a));
    }
  });
});

describe("the Next alert button of a closed card", () => {
  const strip = (card: string, title: string) => ({ card, title });
  it("opens the first strip of the first bay", () => {
    const state = { groups: [{ strips: [strip("A-008", "Person on the floor"), strip("A-010", "Unattended object")] }, { strips: [strip("A-002", "Person in a closed zone")] }], acknowledged: [strip("A-009", "Unattended object")] };
    expect(nextAlert(state)).toEqual({ card: "A-008", text: "Next alert: A-008, Person on the floor" });
  });
  it("skips a group with no strip", () => {
    const state = { groups: [{ strips: [] }, { strips: [strip("A-002", "Person in a closed zone")] }], acknowledged: [] };
    expect(nextAlert(state)?.card).toBe("A-002");
  });
  it("falls back to the first strip of Acknowledged, not closed", () => {
    const state = { groups: [], acknowledged: [strip("A-009", "Unattended object"), strip("A-011", "Person on the floor")] };
    expect(nextAlert(state)).toEqual({ card: "A-009", text: "Next alert: A-009, Unattended object" });
  });
  it("is null when no card is left", () => {
    expect(nextAlert({ groups: [], acknowledged: [] })).toBeNull();
  });
});
