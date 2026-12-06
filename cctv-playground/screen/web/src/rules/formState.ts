// The form of a rule: what the person types, and the rule it makes. Names and kinds come from the server's overview.
import type { Rule, Then } from "./types";

export interface FormState {
  name: string;
  then: Then;
  kinds: string[];
  areas: string[];
  cameras: string[];
  days: string[];
  from: string;
  to: string;
  roster: boolean;
  badge: boolean;
  minutes: string;
  doors: string[];
  personCheck: string;      // "" is any
  look: string;
  priority: string;
  instruction: string;
  words: string;
}

export const EMPTY_FORM: FormState = {
  name: "", then: "explain", kinds: [], areas: [], cameras: [], days: [], from: "", to: "", roster: false, badge: false,
  minutes: "", doors: [], personCheck: "", look: "", priority: "high", instruction: "", words: "",
};

/** The form of a rule that is being edited. */
export function formOf(rule: Rule): FormState {
  const badge = rule.evidence.badge;
  return {
    name: rule.name ?? "", then: rule.then ?? "explain", kinds: [...rule.kinds], areas: [...rule.areas], cameras: [...rule.cameras],
    days: [...(rule.when?.days ?? [])], from: rule.when?.from ?? "", to: rule.when?.to ?? "",
    roster: rule.evidence.roster, badge: badge !== null, minutes: badge?.within_min == null ? "" : String(badge.within_min),
    doors: [...(badge?.doors ?? [])], personCheck: rule.evidence.person_check ?? "",
    look: rule.look ?? "", priority: rule.priority ?? "high", instruction: rule.instruction ?? "", words: rule.words ?? "",
  };
}

const text = (value: string): string | null => (value.trim() === "" ? null : value.trim());

/**
 * The rule the form makes. `was` is the rule being edited: its id, status and source stay. A new rule is a draft
 * from the user with no id; the server gives it the next free one. Only the fields of the chosen kind of rule are sent.
 */
export function ruleOf(form: FormState, was: Rule | null): Rule {
  const window = form.days.length > 0 || form.from.trim() !== "" || form.to.trim() !== "";
  const minutes = form.minutes.trim() === "" ? null : Number(form.minutes);
  return {
    id: was?.id ?? null, name: text(form.name), status: was?.status ?? "draft", then: form.then,
    cameras: [...form.cameras], areas: [...form.areas], kinds: [...form.kinds],
    when: window ? { days: [...form.days], from: text(form.from), to: text(form.to) } : null,
    evidence: {
      roster: form.roster,
      badge: form.badge ? { doors: [...form.doors], within_min: minutes } : null,
      person_check: form.personCheck === "" ? null : form.personCheck,
    },
    look: form.then === "explain" ? text(form.look) : null,
    priority: form.then === "priority" ? form.priority : null,
    instruction: form.then === "instruction" ? text(form.instruction) : null,
    words: text(form.words), source: was?.source ?? "user",
  };
}

/** The form with another kind of rule chosen. An explain rule cannot name a kind that cannot be explained, so those are unticked. */
export function withThen(form: FormState, then: Then, explainable: string[]): FormState {
  return { ...form, then, kinds: then === "explain" ? form.kinds.filter((k) => explainable.includes(k)) : form.kinds };
}
