import { useEffect, useRef, useState } from "react";
import { checkRule } from "../api";
import { clock, weekday } from "../state/time";
import type { RunModel, SessionEvent } from "../state/types";
import { Note, Running, Warn } from "./Pieces";
import { RuleForm } from "./RuleForm";
import { EMPTY_FORM, formOf, ruleOf, type FormState } from "./formState";
import { newRuleAddress, type Part, type RuleRoute } from "./route";
import type { Overview, Rule } from "./types";
import { sentenceOf, type RulesHook } from "./useRules";

interface Props {
  model: RunModel;
  overview: Overview;
  rules: RulesHook;
  route: Extract<RuleRoute, { page: "new" }>;
  /** The draft of `route.rule`, when it exists. */
  draft: Overview["rules"][number] | undefined;
  events: SessionEvent[];
  onOpen: (card: string) => void;
}

/** The first control of a part of the form: the one that is ticked, else the first. */
function controlOf(card: HTMLElement, part: Part): HTMLElement | null {
  const inside = (legend: string) => {
    const set = [...card.querySelectorAll("fieldset")].find((f) => f.querySelector("legend")?.textContent === legend);
    return set?.querySelector<HTMLElement>("input:checked:not(:disabled)") ?? set?.querySelector<HTMLElement>("input:not(:disabled)") ?? null;
  };
  switch (part) {
    case "does": return inside("What it does");
    case "alerts": return inside("Alert kinds");
    case "where": return inside("Where: areas");
    case "only_when": return card.querySelector<HTMLElement>("#nfrom");
    case "look": return card.querySelector<HTMLElement>("#nlook");
  }
}

/** "Started from alert A-003: CAM-02 Car park, movement in a closed zone, Sunday 13:51:20. Saved as draft R-004." */
function StartedFrom({ model, alert, rule, onOpen }: { model: RunModel; alert: string; rule: string; onOpen: (card: string) => void }) {
  const card = model.cards.find((c) => c.alerts.some((a) => a.id === alert));
  const first = card?.alerts.find((a) => a.id === alert);
  if (!card || !first) return null;
  const title = first.title.charAt(0).toLowerCase() + first.title.slice(1);
  return (
    <Note>
      <strong>Started from alert <a href="#/inbox" onClick={() => onOpen(card.id)}>{alert}</a>:</strong>{" "}
      {card.camera} {card.area}, {title}, {weekday(model, first.first_seen)} {clock(model, first.first_seen)}. Saved as draft {rule}.
    </Note>
  );
}

/** Step 1, "New rule: describe it": the form (code only), and the box for the assistant (drawn, off until step 11). */
export function StepDescribe({ model, overview, rules, route, draft, events, onOpen }: Props) {
  const run = model.run.id;
  const was: Rule | null = draft?.rule ?? null;
  const [form, setForm] = useState<FormState>(() => (was ? formOf(was) : EMPTY_FORM));
  const [refused, setRefused] = useState<string[] | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const asking = Boolean(route.from) && !route.rule && refusal === null;
  const card = useRef<HTMLElement>(null);

  // from=A-003: the server makes the draft from that alert, and the page goes on to the draft
  const asked = useRef<string | null>(null);
  const { suggest } = rules;
  useEffect(() => {
    const from = route.from;
    if (!from || route.rule || asked.current === from) return;
    asked.current = from;
    void suggest(from).then((made) => {
      if ("refused" in made) setRefusal(made.refused);
      else if (window.location.hash.includes(`from=${from}`)) window.location.replace(newRuleAddress(1, made.rule.id as string));
    });
  }, [route.from, route.rule, suggest]);

  // "Edit" on step 2 comes back here with the focus on that part of the form
  useEffect(() => {
    if (route.focus && card.current && !asking) controlOf(card.current, route.focus)?.focus();
  }, [route.focus, asking, was?.id]);

  const origin = route.rule ? events.find((e) => e.type === "rule_created" && e.rule_id === route.rule && e.from_alert) : undefined;

  const edit = (next: FormState) => { setForm(next); setRefused(null); setTrouble(null); };
  const go = async () => {
    if (saving) return;
    setSaving(true);
    setRefused(null);
    setTrouble(null);
    try {
      const checked = await checkRule(run, ruleOf(form, was));
      if (!checked.ok || !checked.rule) { setRefused(checked.problems); return; }
      if (await rules.save(checked.rule, "The change was not saved.")) window.location.hash = newRuleAddress(2, checked.rule.id as string);
    } catch (err) {
      setTrouble(sentenceOf(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      {origin?.from_alert && route.rule && <StartedFrom model={model} alert={origin.from_alert} rule={route.rule} onOpen={onOpen} />}
      {refusal && <Warn>{refusal}</Warn>}
      <div className="split"><div className="wide">
        <section className="card" aria-labelledby="f1" ref={card}><h2 id="f1">Fill in the form</h2>
          <p className="small sub" style={{ marginBottom: 10 }}>Code only. No model call.</p>
          {asking ? (
            <Running>Making a draft from alert {route.from}. Code only, no model call.</Running>
          ) : (
            <RuleForm names={overview.names} value={form} onChange={edit} onSubmit={() => void go()} prefix="n" label="Rule">
              {(refused || trouble) && (
                <div style={{ flexBasis: "100%" }}>
                  <Warn>{refused ? <><strong>This rule is not allowed.</strong> {refused.join(" ")}</> : trouble}</Warn>
                </div>
              )}
              <button type="submit" className="btn main auto" aria-disabled={saving ? "true" : undefined}>Go to the draft</button>
              <a className="btn auto" href="#/rules">Cancel</a>
            </RuleForm>
          )}
        </section>
      </div><div className="side" style={{ flexBasis: 560 }}>
        <section className="card" aria-labelledby="as1"><h2 id="as1">Or describe it in your own words</h2>
          <div className="field"><label htmlFor="say">What is normal on this site?</label><textarea id="say" className="inp" rows={3} /></div>
          <div className="btns" style={{ marginTop: 10 }}>
            <button type="button" className="btn auto" aria-disabled="true">Ask the assistant</button>
            <span className="small sub" style={{ flex: "1 1 260px" }}>Calls a model through the local server, about half a cent for a conversation. The assistant only writes a draft. A person tests it and switches it on.</span>
          </div>
        </section>
      </div></div>
    </>
  );
}
