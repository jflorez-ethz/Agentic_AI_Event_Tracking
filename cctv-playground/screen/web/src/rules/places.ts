// Small words of the rule views that two views must say in the same way.
import type { Rule, TestAnswer } from "./types";

/** "A-003", "A-003 and A-007", "A-001, A-003 and A-007". */
export const andList = (words: string[]): string =>
  words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}` : words.join("");

/** The places of a rule for a sentence: each area with "the" and a small first letter, then each camera as it is. */
export const placesIn = (rule: Pick<Rule, "areas" | "cameras">): string =>
  andList([...rule.areas.map((area) => `the ${area.charAt(0).toLowerCase()}${area.slice(1)}`), ...rule.cameras]);

/** The words of the tick that comes before a rule that explains alerts the recorded run sent to the guard. */
export const lookedAt = (alerts: string[], places: string): string =>
  `I have looked at ${andList(alerts)}. This activity is normal in ${places} at that time.`;

/** The alerts that the rule would explain and the recorded run sent to the guard: a person must look at them before the switch-on. */
export const sentToTheGuard = (answer: TestAnswer | null): string[] =>
  (answer?.rule?.matches ?? []).filter((m) => m.recorded === "sent to the guard" && m.with_rule.startsWith("explained")).map((m) => m.alert);
