// The addresses of the site rules: #/rules, #/rules/R-001, #/rules/R-001/edit, #/rules/wishes and New rule:
// #/rules/new/1 to /4, with the draft in the query: ?rule=R-004, the alert it comes from: ?from=A-003, and the part of the
// form to put the focus on: ?focus=where.

/** The parts of the form that step 2 can send a person back to. */
export type Part = "does" | "alerts" | "where" | "only_when" | "look";
const PARTS: readonly string[] = ["does", "alerts", "where", "only_when", "look"];

export type RuleRoute =
  | { page: "list" }
  | { page: "open"; id: string }
  | { page: "edit"; id: string }
  | { page: "new"; step: number; rule?: string; from?: string; focus?: Part }
  | { page: "wishes" };

export type Tab = "rules" | "new" | "wishes";

const ID = /^R-\d{3,}$/;
const ALERT = /^A-\d{3,}$/;

export function routeOf(hash: string): RuleRoute {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const parts = path.split("/").filter(Boolean);       // ["rules", ...]
  const [, second, third] = parts;
  if (second === "wishes" && parts.length === 2) return { page: "wishes" };
  if (second === "new" && parts.length <= 3) {
    const step = third === undefined ? 1 : Number(third);
    const asked = new URLSearchParams(query);
    const rule = asked.get("rule"), from = asked.get("from"), focus = asked.get("focus");
    return {
      page: "new", step: Number.isInteger(step) && step >= 1 && step <= 4 ? step : 1,
      ...(rule && ID.test(rule) ? { rule } : {}), ...(from && ALERT.test(from) ? { from } : {}),
      ...(focus && PARTS.includes(focus) ? { focus: focus as Part } : {}),
    };
  }
  if (second !== undefined && ID.test(second)) {
    if (parts.length === 2) return { page: "open", id: second };
    if (parts.length === 3 && third === "edit") return { page: "edit", id: second };
  }
  return { page: "list" };
}

/** The address of a step of New rule, for the draft `rule` (none yet at the first step of a rule from nothing). */
export function newRuleAddress(step: number, rule?: string, focus?: Part): string {
  const query = [rule ? `rule=${rule}` : "", focus ? `focus=${focus}` : ""].filter(Boolean).join("&");
  return `#/rules/new/${step}${query ? `?${query}` : ""}`;
}

/**
 * The address a step of New rule must leave for. A rule that is not a draft has its own page, unless it was a draft when this
 * view saw it (the switch-on just made). A step after the first needs a draft.
 */
export function leaveFor(route: Extract<RuleRoute, { page: "new" }>, rule: { id: string | null; status: string } | undefined, wasDraft: boolean): string | null {
  if (rule && rule.status !== "draft" && !wasDraft) return `#/rules/${rule.id}`;
  if (!route.rule && route.step > 1) return "#/rules/new/1";
  return null;
}

export function tabOf(route: RuleRoute): Tab {
  return route.page === "new" ? "new" : route.page === "wishes" ? "wishes" : "rules";
}
