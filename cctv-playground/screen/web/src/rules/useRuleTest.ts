import { useEffect, useState } from "react";
import { testRule } from "../api";
import { sentenceOf } from "./useRules";
import type { Rule, TestAnswer } from "./types";

/**
 * The test of a draft on the recorded alerts, with the active rules: asked of the server once when the view opens, and
 * again only when the rule changes (its status is left out: switching it on does not change what it matches). Code only.
 */
export function useRuleTest(run: string, rule: Rule): { answer: TestAnswer | null; failed: string | null } {
  const [state, setState] = useState<{ answer: TestAnswer | null; failed: string | null }>({ answer: null, failed: null });
  const key = JSON.stringify({ ...rule, status: "draft" });
  useEffect(() => {
    let gone = false;
    setState({ answer: null, failed: null });
    testRule(run, { rule: JSON.parse(key) as Rule }).then(
      (answer) => { if (!gone) setState({ answer, failed: null }); },
      (err) => { if (!gone) setState({ answer: null, failed: sentenceOf(err) }); },
    );
    return () => { gone = true; };
  }, [run, key]);
  return state;
}
