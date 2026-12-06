import { useState } from "react";
import { clock } from "../state/time";
import { Why, WHY } from "../ui/Why";
import type { RunModel } from "../state/types";
import { AlertText, Note, RuleHead, Running, Warn } from "./Pieces";
import { lookedAt, placesIn, sentToTheGuard } from "./places";
import { newRuleAddress } from "./route";
import { useRuleTest } from "./useRuleTest";
import type { RulesHook } from "./useRules";
import type { Overview } from "./types";

interface Props {
  model: RunModel;
  overview: Overview;
  row: Overview["rules"][number];
  rules: RulesHook;
  onShift: string | null;
  onOpen: (card: string) => void;
  /** "Reset session and replay": asks first, then starts the recording again with the rule on and goes to the first alert it changes. */
  onReset: (ruleId: string) => void;
}

/** Step 4, "New rule: switch it on": the words, the warnings, the tick when the test warned, and the switch. */
export function StepSwitchOn({ model, overview, row, rules, onShift, onOpen, onReset }: Props) {
  const { rule } = row;
  const id = rule.id as string;
  const on = rule.status === "active";
  const { answer, failed } = useRuleTest(model.run.id, rule);
  const sent = sentToTheGuard(answer);
  const [looked, setLooked] = useState(false);
  const [busy, setBusy] = useState(false);
  const unticked = sent.length > 0 && !looked;
  const blocked = !answer || unticked || busy;
  // the line that says why: the running test, the test that failed, or the box that is not ticked (busy is a moment: no line)
  const why = !answer ? (failed ? WHY.failed : WHY.running) : unticked ? "why-tick" : undefined;
  const go = (to: string) => { window.location.hash = to; };

  const switchOn = async () => {
    if (blocked) return;
    setBusy(true);
    await rules.save({ ...rule, status: "active" }, `${id} was not switched on.`);
    setBusy(false);
  };

  return (
    <div className="split"><div className="wide">
      <section className="card strong" aria-labelledby="s4">
        <RuleHead id={id} headingId="s4" title={rule.name ?? ""} status={rule.status} word={row.status_word} />
        {rule.words && <p className="words">&ldquo;{rule.words}&rdquo;</p>}
        {failed && <div style={{ marginTop: 10 }}><Warn id={WHY.failed}>{failed}</Warn></div>}
        {!answer && !failed && <div style={{ marginTop: 10 }}><Running id={WHY.running}>Testing {id} on {overview.alerts} recorded alerts. Code only, no model call.</Running></div>}
        {answer?.warnings.map((words) => (
          <div key={words} style={{ marginTop: 10 }}>
            <Warn role="note"><strong>Warning.</strong> <AlertText text={words} model={model} onOpen={onOpen} />{answer.after_warning[words] && <> {answer.after_warning[words]}</>}</Warn>
          </div>
        ))}
        {sent.length > 0 && !on && (
          <label className="chk" style={{ marginTop: 6 }}>
            <input type="checkbox" checked={looked} onChange={(e) => setLooked(e.target.checked)} />
            <span>{lookedAt(sent, placesIn(rule))}</span>
          </label>
        )}
        <p>Switched on by <strong>{onShift}</strong>, the name on shift.</p>
        {on && (
          <div style={{ marginTop: 10 }}>
            <Note><strong>{id} is on.</strong> It applies to alerts that arrive from now on. Alerts already in the inbox do not change.</Note>
          </div>
        )}
        <div className="btns" style={{ marginTop: 12 }}>
          {!on && <button type="button" className="btn main auto" aria-disabled={blocked ? "true" : undefined} aria-describedby={blocked ? why : undefined} onClick={() => void switchOn()}>Switch on {id}</button>}
          <button type="button" className="btn auto" onClick={() => go(newRuleAddress(3, id))}>Back to the test</button>
          {on ? <button type="button" className="btn auto" onClick={() => go("#/rules")}>Go to the rules</button>
            : <button type="button" className="btn auto" onClick={() => go("#/rules")}>Keep as a draft and leave</button>}
          {!on && unticked && answer && <Why id="why-tick">Tick the box first.</Why>}
        </div>
      </section>
    </div><div className="side" style={{ flexBasis: 520 }}>
      <section className="card" aria-labelledby="w4"><h2 id="w4">When it is on</h2>
        <ul className="ul"><li><strong>The rule applies to alerts that arrive after it is switched on.</strong></li>
          <li>Alerts already in the inbox do not change.</li>
          <li>The change goes into the shift log with your name.</li>
          <li>The rule file is a working copy. The starter rules are kept.</li></ul>
        <h3 style={{ marginTop: 14 }}>See its effect on this recording from the start</h3>
        <div className="btns" style={{ marginTop: 8 }}>
          <button type="button" className="btn auto" aria-disabled={on ? undefined : "true"} aria-describedby={on ? undefined : "why-reset"} onClick={() => { if (on) onReset(id); }}>Reset session and replay</button>
        </div>
        <p className="fine" id="why-reset">Ready once the rule is on. It starts the recording again at {clock(model, 0)} with {id} on. The session log is cleared and starts with the list of active rules.</p>
      </section>
    </div></div>
  );
}
