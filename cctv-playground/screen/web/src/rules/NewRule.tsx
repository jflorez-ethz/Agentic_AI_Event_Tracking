import { useEffect, useRef } from "react";
import type { RunModel, SessionEvent } from "../state/types";
import { Stepper } from "./Pieces";
import { StepDescribe } from "./StepDescribe";
import { StepDraft } from "./StepDraft";
import { StepSwitchOn } from "./StepSwitchOn";
import { StepTest } from "./StepTest";
import { leaveFor, type RuleRoute } from "./route";
import type { Overview } from "./types";
import type { AssistantHook } from "./useAssistant";
import type { RulesHook } from "./useRules";

interface Props {
  model: RunModel;
  overview: Overview;
  rules: RulesHook;
  assistant: AssistantHook;
  route: Extract<RuleRoute, { page: "new" }>;
  events: SessionEvent[];
  /** The name on shift. */
  onShift: string | null;
  onOpen: (card: string) => void;
  onReset: (ruleId: string) => void;
}

/** The four steps of a new rule, under one stepper. The draft is in the working copy from the first step on. */
export function NewRule({ model, overview, rules, assistant, route, events, onShift, onOpen, onReset }: Props) {
  const row = route.rule ? overview.rules.find((r) => r.rule.id === route.rule) : undefined;
  // a rule that was a draft when this view saw it and is on now stays on step 4: that is the switch-on that was just made
  const drafts = useRef(new Set<string>());
  if (row?.rule.status === "draft") drafts.current.add(row.rule.id as string);
  const leave = leaveFor(route, row?.rule, drafts.current.has(route.rule ?? ""));
  useEffect(() => { if (leave) window.location.replace(leave); }, [leave]);

  // a new step is a new page: the focus goes to its heading (a link that asked for a part of the form keeps its own focus)
  const step = useRef(route.step);
  useEffect(() => {
    if (step.current === route.step) return;
    step.current = route.step;
    if (!route.focus) document.querySelector<HTMLElement>("main.stage h1")?.focus();
  }, [route.step, route.focus]);

  if (route.rule && !row) {
    return <section className="card"><p>There is no rule {route.rule}.</p><p style={{ marginTop: 6 }}><a href="#/rules">All rules</a></p></section>;
  }
  if (leave) return null;
  return (
    <>
      <Stepper step={route.step} />
      {route.step === 1 && <StepDescribe key={route.rule ?? "new"} model={model} overview={overview} rules={rules} assistant={assistant} route={route} draft={row} events={events} onOpen={onOpen} />}
      {route.step === 2 && row && <StepDraft overview={overview} run={model.run.id} row={row} rules={rules} />}
      {route.step === 3 && row && <StepTest model={model} overview={overview} row={row} onOpen={onOpen} />}
      {route.step === 4 && row && <StepSwitchOn model={model} overview={overview} row={row} rules={rules} onShift={onShift} onOpen={onOpen} onReset={onReset} />}
    </>
  );
}
