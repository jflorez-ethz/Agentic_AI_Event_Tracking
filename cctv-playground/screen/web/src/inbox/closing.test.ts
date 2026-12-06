import { describe, expect, it } from "vitest";
import { draftFailure, firstSentenceSmall, readyToClose } from "./closing";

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
