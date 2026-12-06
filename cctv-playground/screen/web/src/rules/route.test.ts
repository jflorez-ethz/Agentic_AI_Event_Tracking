import { describe, expect, it } from "vitest";
import { leaveFor, newRuleAddress, routeOf, tabOf } from "./route";

describe("the addresses of the site rules", () => {
  it("reads each address of the plan", () => {
    expect(routeOf("#/rules")).toEqual({ page: "list" });
    expect(routeOf("#/rules/")).toEqual({ page: "list" });
    expect(routeOf("#/rules/R-001")).toEqual({ page: "open", id: "R-001" });
    expect(routeOf("#/rules/R-002/edit")).toEqual({ page: "edit", id: "R-002" });
    expect(routeOf("#/rules/new/1")).toEqual({ page: "new", step: 1 });
    expect(routeOf("#/rules/new/4")).toEqual({ page: "new", step: 4 });
    expect(routeOf("#/rules/new")).toEqual({ page: "new", step: 1 });
    expect(routeOf("#/rules/wishes")).toEqual({ page: "wishes" });
  });

  it("falls back to the list for anything else", () => {
    expect(routeOf("#/rules/new/9")).toEqual({ page: "new", step: 1 });
    expect(routeOf("#/rules/R-001/delete")).toEqual({ page: "list" });
    expect(routeOf("#/inbox")).toEqual({ page: "list" });
  });

  it("puts one rule, and its edit form, under the Rules tab", () => {
    expect(tabOf({ page: "list" })).toBe("rules");
    expect(tabOf({ page: "open", id: "R-001" })).toBe("rules");
    expect(tabOf({ page: "edit", id: "R-001" })).toBe("rules");
    expect(tabOf({ page: "new", step: 2 })).toBe("new");
    expect(tabOf({ page: "wishes" })).toBe("wishes");
  });

  it("reads the draft, the alert and the part of the form from the query of New rule", () => {
    expect(routeOf("#/rules/new/1?from=A-003")).toEqual({ page: "new", step: 1, from: "A-003" });
    expect(routeOf("#/rules/new/1?rule=R-004")).toEqual({ page: "new", step: 1, rule: "R-004" });
    expect(routeOf("#/rules/new/2?rule=R-004")).toEqual({ page: "new", step: 2, rule: "R-004" });
    expect(routeOf("#/rules/new/3?rule=R-004")).toEqual({ page: "new", step: 3, rule: "R-004" });
    expect(routeOf("#/rules/new/4?rule=R-004")).toEqual({ page: "new", step: 4, rule: "R-004" });
    expect(routeOf("#/rules/new/1?rule=R-004&focus=where")).toEqual({ page: "new", step: 1, rule: "R-004", focus: "where" });
    expect(routeOf("#/rules/new?rule=R-004")).toEqual({ page: "new", step: 1, rule: "R-004" });
  });

  it("ignores a rule or an alert that is not an id, and a part that the form does not have", () => {
    expect(routeOf("#/rules/new/2?rule=../etc")).toEqual({ page: "new", step: 2 });
    expect(routeOf("#/rules/new/1?from=A-0&focus=zzz")).toEqual({ page: "new", step: 1 });
    expect(routeOf("#/rules/R-001?rule=R-004")).toEqual({ page: "open", id: "R-001" });
  });

  it("writes the address of a step", () => {
    expect(newRuleAddress(2, "R-004")).toBe("#/rules/new/2?rule=R-004");
    expect(newRuleAddress(1, "R-004", "where")).toBe("#/rules/new/1?rule=R-004&focus=where");
    expect(newRuleAddress(1)).toBe("#/rules/new/1");
  });

  it("sends a step away when it has nothing to show: a rule that is not a draft, or a step after the first with no draft", () => {
    const at = (step: number, rule?: string) => ({ page: "new" as const, step, ...(rule ? { rule } : {}) });
    expect(leaveFor(at(2, "R-001"), { id: "R-001", status: "active" }, false)).toBe("#/rules/R-001");
    expect(leaveFor(at(4, "R-004"), { id: "R-004", status: "active" }, true)).toBeNull();      // switched on here, a moment ago
    expect(leaveFor(at(3, "R-004"), { id: "R-004", status: "draft" }, false)).toBeNull();
    expect(leaveFor(at(3), undefined, false)).toBe("#/rules/new/1");
    expect(leaveFor(at(1), undefined, false)).toBeNull();
    expect(leaveFor(at(2, "R-077"), undefined, false)).toBeNull();                              // no such rule: the view says so
  });
});
