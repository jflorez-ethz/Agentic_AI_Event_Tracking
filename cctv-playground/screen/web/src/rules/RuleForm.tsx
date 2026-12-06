import type { FormEvent, ReactNode } from "react";
import { withThen, type FormState } from "./formState";
import type { Names, Then } from "./types";

interface Props {
  names: Names;
  value: FormState;
  onChange: (value: FormState) => void;
  onSubmit: () => void;
  /** Every control is off (the replay looks back). */
  off?: boolean;
  /** Makes the ids of the controls unique when the form is on a view with another form. */
  prefix?: string;
  label?: string;
  /** The buttons under the form. */
  children?: ReactNode;
}

const THEN: { id: Then; words: string }[] = [
  { id: "explain", words: "Explain the alert" },
  { id: "always_alert", words: "Always send the alert to the guard" },
  { id: "priority", words: "Set a priority" },
  { id: "instruction", words: "Add an instruction for the guard" },
];
const DAY_WORDS: Record<string, string> = { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" };
const CHECK_WORDS: Record<string, string> = { confirmed: "Confirmed", not_confirmed: "Not confirmed", unverified: "Unverified" };
const PRIORITIES = [{ id: "low", words: "Low" }, { id: "medium", words: "Medium" }, { id: "high", words: "High" }];
const ROW = { alignItems: "flex-start", gap: "0 16px" } as const;

const toggled = (list: string[], item: string, on: boolean) => (on ? [...list.filter((x) => x !== item), item] : list.filter((x) => x !== item));

/** One checkbox or radio with its words, as the artboards draw it. */
function Choice({ type = "checkbox", name, checked, onChange, disabled, locked, children }: {
  type?: "checkbox" | "radio"; name?: string; checked: boolean; onChange: (on: boolean) => void; disabled?: boolean; locked?: boolean; children: ReactNode;
}) {
  return (
    <label className={locked ? "chk locked" : "chk"}>
      <input type={type} name={name} checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} /><span>{children}</span>
    </label>
  );
}

/**
 * The form of a rule: the fields of Rule-Edit.html. Every list it offers (kinds, areas, cameras, doors, days, person
 * checks) comes from the server's `names`. The form only holds what is typed; the rule it makes is ruleOf().
 */
export function RuleForm({ names, value: v, onChange, onSubmit, off = false, prefix = "e", label = "Rule", children }: Props) {
  const set = (changes: Partial<FormState>) => onChange({ ...v, ...changes });
  const explain = v.then === "explain";
  const id = (name: string) => `${prefix}${name}`;
  const explainable = names.kinds.filter((k) => k.explainable).map((k) => k.id);
  const submit = (e: FormEvent) => { e.preventDefault(); if (!off) onSubmit(); };
  const free = names.cameras.filter((c) => !v.cameras.includes(c));
  return (
    <form className="form" aria-label={label} onSubmit={submit}>
      <div className="field"><label htmlFor={id("name")}>Name</label>
        <input id={id("name")} className="inp" value={v.name} disabled={off} onChange={(e) => set({ name: e.target.value })} /></div>
      <fieldset><legend>What it does</legend>
        <div className="row" style={ROW}>
          {THEN.map(({ id: then, words }) => (
            <Choice key={then} type="radio" name={id("then")} checked={v.then === then} disabled={off} onChange={() => onChange(withThen(v, then, explainable))}>{words}</Choice>
          ))}
        </div>
      </fieldset>
      <fieldset><legend>Alert kinds</legend>
        <div className="row" style={ROW}>
          {names.kinds.filter((k) => !explain || k.explainable).map((k) => (
            <Choice key={k.id} checked={v.kinds.includes(k.id)} disabled={off} onChange={(on) => set({ kinds: toggled(v.kinds, k.id, on) })}>{k.words}</Choice>
          ))}
        </div>
        {explain && (
          <>
            <div className="row" style={ROW}>
              {names.kinds.filter((k) => !k.explainable).map((k) => (
                <Choice key={k.id} checked={false} disabled locked onChange={() => undefined}>{k.words}</Choice>
              ))}
            </div>
            <p className="hint small sub">Locked for an explain rule. A fall, a fight and an unattended object can never be explained by a rule.</p>
          </>
        )}
      </fieldset>
      <fieldset><legend>Where: areas</legend>
        <div className="row" style={ROW}>
          {names.areas.map((area) => (
            <Choice key={area} checked={v.areas.includes(area)} disabled={off} onChange={(on) => set({ areas: toggled(v.areas, area, on) })}>{area}</Choice>
          ))}
        </div>
      </fieldset>
      <div className="field"><label htmlFor={id("cam")}>Where: cameras</label>
        <select id={id("cam")} className="inp" value="" disabled={off} onChange={(e) => { if (e.target.value) set({ cameras: [...v.cameras, e.target.value] }); }}>
          <option value="">Every camera of the areas above</option>
          {free.map((camera) => <option key={camera} value={camera}>{camera}</option>)}
        </select>
        {v.cameras.length > 0 && (
          <div className="row" style={{ gap: "6px 8px" }}>
            {v.cameras.map((camera) => (
              <button key={camera} type="button" className="chip" disabled={off} aria-label={`Remove camera ${camera}`}
                onClick={() => set({ cameras: v.cameras.filter((c) => c !== camera) })} style={{ flex: "0 0 auto" }}>{camera} &times;</button>
            ))}
          </div>
        )}
      </div>
      <fieldset><legend>When: days</legend>
        <div className="row" style={{ alignItems: "flex-start", gap: "0 12px" }}>
          {names.days.map((day) => (
            <Choice key={day} checked={v.days.includes(day)} disabled={off} onChange={(on) => set({ days: toggled(v.days, day, on) })}>{DAY_WORDS[day] ?? day}</Choice>
          ))}
        </div>
      </fieldset>
      <div className="row">
        <div className="field"><label htmlFor={id("from")}>From</label><input id={id("from")} className="inp num" value={v.from} disabled={off} onChange={(e) => set({ from: e.target.value })} /></div>
        <div className="field"><label htmlFor={id("to")}>To</label><input id={id("to")} className="inp num" value={v.to} disabled={off} onChange={(e) => set({ to: e.target.value })} /></div>
      </div>
      <fieldset><legend>Only when the records show</legend>
        <Choice checked={v.roster} disabled={off} onChange={(on) => set({ roster: on })}>The roster lists the camera&#39;s area at that time</Choice>
        <Choice checked={v.badge} disabled={off} onChange={(on) => set({ badge: on })}>A granted badge at a door of the camera, in the minutes before (240 at most)</Choice>
        {v.badge && (
          <>
            <div className="field"><label htmlFor={id("min")}>Minutes before (240 at most)</label>
              <input id={id("min")} className="inp num" inputMode="numeric" value={v.minutes} disabled={off} onChange={(e) => set({ minutes: e.target.value })} /></div>
            <div className="row" style={ROW}>
              {names.doors.map((door) => (
                <Choice key={door} checked={v.doors.includes(door)} disabled={off} onChange={(on) => set({ doors: toggled(v.doors, door, on) })}>{door}</Choice>
              ))}
            </div>
          </>
        )}
      </fieldset>
      <div className="field"><label htmlFor={id("pc")}>Camera&#39;s person check</label>
        <select id={id("pc")} className="inp" value={v.personCheck} disabled={off} onChange={(e) => set({ personCheck: e.target.value })}>
          <option value="">Any</option>
          {names.person_checks.map((check) => <option key={check} value={check}>{CHECK_WORDS[check] ?? check}</option>)}
        </select></div>
      {explain && (
        <div className="field"><label htmlFor={id("look")}>Question for the video <span className="sub" style={{ fontWeight: 400 }}>(optional)</span></label>
          <input id={id("look")} className="inp" value={v.look} disabled={off} aria-describedby={id("lookh")} onChange={(e) => set({ look: e.target.value })} />
          <span className="hint" id={id("lookh")}>A rule with a question still calls the agent. Its effect shows only after a new agent run.</span></div>
      )}
      {v.then === "priority" && (
        <div className="field"><label htmlFor={id("prio")}>Priority</label>
          <select id={id("prio")} className="inp" value={v.priority} disabled={off} onChange={(e) => set({ priority: e.target.value })}>
            {PRIORITIES.map((p) => <option key={p.id} value={p.id}>{p.words}</option>)}
          </select></div>
      )}
      {v.then === "instruction" && (
        <div className="field"><label htmlFor={id("instr")}>Instruction for the guard</label>
          <input id={id("instr")} className="inp" value={v.instruction} disabled={off} onChange={(e) => set({ instruction: e.target.value })} /></div>
      )}
      <div className="field"><label htmlFor={id("words")}>Words on the card</label>
        <input id={id("words")} className="inp" value={v.words} disabled={off} onChange={(e) => set({ words: e.target.value })} /></div>
      {children && <div className="btns">{children}</div>}
    </form>
  );
}
