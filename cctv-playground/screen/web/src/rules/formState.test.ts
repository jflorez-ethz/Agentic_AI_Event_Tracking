import { describe, expect, it } from "vitest";
import { formOf, ruleOf, withThen, type FormState } from "./formState";
import type { Rule } from "./types";

const R002: Rule = {
  id: "R-002", name: "Lobby and waiting area: open to visitors on Sunday afternoon", status: "active", then: "explain",
  cameras: [], areas: ["Lobby", "Waiting area"], kinds: ["after_hours_person", "after_hours_activity"],
  when: { days: ["sun"], from: "13:00", to: "15:00" }, evidence: { roster: false, badge: null, person_check: null },
  look: null, priority: null, instruction: null, words: "Open to visitors on Sunday afternoon.", source: "starter",
};
const EXPLAINABLE = ["after_hours_person", "after_hours_activity"];

describe("the form of a rule", () => {
  it("gives back the same rule when nothing is changed", () => {
    expect(ruleOf(formOf(R002), R002)).toEqual(R002);
  });

  it("builds a new draft with no id, from the user", () => {
    const rule = ruleOf({ ...formOf(R002), name: " Car park " }, null);
    expect(rule).toMatchObject({ id: null, name: "Car park", status: "draft", source: "user" });
  });

  it("keeps the id, the status and the source of the rule it edits", () => {
    const off: Rule = { ...R002, status: "off", source: "assistant" };
    expect(ruleOf(formOf(off), off)).toMatchObject({ id: "R-002", status: "off", source: "assistant" });
  });

  it("has no window when no day and no time is given", () => {
    const form: FormState = { ...formOf(R002), days: [], from: "", to: "" };
    expect(ruleOf(form, R002).when).toBeNull();
    expect(ruleOf({ ...form, from: "13:00" }, R002).when).toEqual({ days: [], from: "13:00", to: null });
  });

  it("reads the badge only when it is ticked, with the minutes as a number", () => {
    const form: FormState = { ...formOf(R002), badge: true, doors: ["Main gate"], minutes: "5" };
    expect(ruleOf(form, R002).evidence.badge).toEqual({ doors: ["Main gate"], within_min: 5 });
    expect(ruleOf({ ...form, badge: false }, R002).evidence.badge).toBeNull();
    expect(ruleOf({ ...form, minutes: "" }, R002).evidence.badge?.within_min).toBeNull();
  });

  it("sends the fields of the chosen kind of rule only", () => {
    const form: FormState = { ...formOf(R002), then: "priority", priority: "high", look: "Is it a car?", instruction: "Call me." };
    expect(ruleOf(form, R002)).toMatchObject({ then: "priority", priority: "high", look: null, instruction: null });
    expect(ruleOf({ ...form, then: "instruction" }, R002)).toMatchObject({ priority: null, instruction: "Call me.", look: null });
    expect(ruleOf({ ...form, then: "explain" }, R002)).toMatchObject({ priority: null, instruction: null, look: "Is it a car?" });
  });

  it("unticks the kinds that cannot be explained when the rule becomes an explain rule", () => {
    const form: FormState = { ...formOf(R002), then: "priority", kinds: ["person_down", "after_hours_person"] };
    expect(withThen(form, "explain", EXPLAINABLE).kinds).toEqual(["after_hours_person"]);
    expect(withThen(form, "instruction", EXPLAINABLE).kinds).toEqual(["person_down", "after_hours_person"]);
  });
});
