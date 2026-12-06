import { describe, expect, it } from "vitest";
import { piecesOf } from "./Assistant";

describe("the words of the assistant", () => {
  it("splits paragraphs at empty lines and keeps the order", () => {
    expect(piecesOf("One.\n\nTwo.\n  \nThree.")).toEqual([
      { kind: "text", text: "One." }, { kind: "text", text: "Two." }, { kind: "text", text: "Three." },
    ]);
  });
  it("turns the lines that start with a dash into a list, between the text around them", () => {
    expect(piecesOf("What I can offer:\n- An instruction.\n- A priority.\nDo you want one?\n\nLast.")).toEqual([
      { kind: "text", text: "What I can offer:" }, { kind: "list", items: ["An instruction.", "A priority."] },
      { kind: "text", text: "Do you want one?" }, { kind: "text", text: "Last." },
    ]);
  });
  it("joins the lines of one paragraph and keeps HTML as plain text", () => {
    expect(piecesOf("a <b>b</b>\nsecond line")).toEqual([{ kind: "text", text: "a <b>b</b> second line" }]);
  });
  it("gives nothing for empty words, and a dash with no words is text", () => {
    expect(piecesOf("")).toEqual([]);
    expect(piecesOf("-")).toEqual([{ kind: "text", text: "-" }]);
  });
});
