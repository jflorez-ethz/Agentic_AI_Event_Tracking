import type { RunModel } from "../state/types";
import { WHY } from "../ui/Why";
import { AlertText, BeforeAfter, CanDo, Limit, StatusTag } from "./Pieces";
import { newRuleAddress } from "./route";
import type { RulesHook } from "./useRules";
import type { Overview, Rule } from "./types";

interface Props {
  model: RunModel;
  overview: Overview;
  rules: RulesHook;
  /** The replay looks back: every control that changes a rule is off. */
  looking: boolean;
  onOpen: (card: string) => void;
  onAskReset: () => void;
}

/** The switch of a rule: its new status, and the words of the box that says it was not made. */
export const switched = (rule: Rule): { rule: Rule; title: string } =>
  rule.status === "active"
    ? { rule: { ...rule, status: "off" }, title: "The change was not saved." }
    : { rule: { ...rule, status: "active" }, title: `${rule.id} was not switched on.` };

/** The view at #/rules: a card for each rule, and on the side what the active rules do to the recorded alerts. */
export function RulesList({ model, overview, rules, looking, onOpen, onAskReset }: Props) {
  const off = looking ? "true" : undefined;
  return (
    <div className="split"><div className="wide">
      {overview.rules.map(({ rule, plain, summary, status_word: word }) => (
        <section key={rule.id} className="card" aria-labelledby={`r-${rule.id} h-${rule.id}`}>
          <div className="rhead"><span className="rid num" id={`r-${rule.id}`}>{rule.id}</span><h2 id={`h-${rule.id}`}>{rule.name}</h2><StatusTag status={rule.status} word={word} /></div>
          <dl className="kv">
            <dt>What it does</dt><dd>{plain.does}</dd>
            <dt>Alerts</dt><dd>{plain.alerts}</dd>
            <dt>Where</dt><dd>{plain.where}</dd>
            {plain.only_when && <><dt>Only when</dt><dd>{plain.only_when}</dd></>}
            {plain.look && <><dt>Question for the video</dt><dd>&ldquo;{plain.look}&rdquo;</dd></>}
            <dt>On this recording</dt><dd><AlertText text={summary} model={model} onOpen={onOpen} /></dd>
          </dl>
          <div className="btns" style={{ marginTop: 12 }}>
            <a className="btn auto main" href={rule.status === "draft" ? newRuleAddress(2, rule.id as string) : `#/rules/${rule.id}`}>Open {rule.id}</a>
            <button type="button" className="btn auto" aria-disabled={off} aria-describedby={looking ? WHY.looking : undefined}
              onClick={() => { if (!looking) { const change = switched(rule); void rules.save(change.rule, change.title); } }}>
              {rule.status === "active" ? "Switch off" : "Switch on"}
            </button>
          </div>
        </section>
      ))}
    </div><div className="side">
      {overview.table && (
        <section className="card" aria-labelledby="ba1"><h2 id="ba1">The active rules on this recording</h2>
          <BeforeAfter before={overview.table.before} after={overview.table.after} caption="Before and after, active rules" />
          <p className="fine">{overview.source}</p></section>
      )}
      <CanDo />
      <Limit />
      <section className="card" aria-labelledby="rf1"><h2 id="rf1">Rule file</h2>
        <p>You are editing a working copy. The starter rules are kept and can be put back.</p>
        <div className="btns" style={{ marginTop: 10 }}>
          <button type="button" className="btn auto" aria-disabled={off} aria-describedby={looking ? WHY.looking : undefined} onClick={() => { if (!looking) onAskReset(); }}>Reset to starter rules</button>
        </div></section>
    </div></div>
  );
}
