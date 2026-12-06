import type { PanelState, PartStep } from "../state/types";
import { Tick } from "../ui/Icon";
import { WHY } from "../ui/Why";
import type { Answering } from "./closing";
import { CloseForm } from "./CloseForm";
import { NotRightForm } from "./NotRightForm";
import { Nums } from "./Nums";
import { RuleText } from "./RuleText";

type Button = PartStep["buttons"][number];

const BUTTONS: Record<Button, { label: string; key: string; main: boolean; can: keyof PanelState["can"] }> = {
  acknowledge: { label: "Acknowledge", key: "A", main: true, can: "acknowledge" },
  close: { label: "Close with a reason", key: "C", main: false, can: "close" },
  confirm: { label: "Confirm and close", key: "C", main: true, can: "confirm" },
  not_right: { label: "Not right, treat as an alert", key: "N", main: false, can: "notRight" },
};

interface Actions { onAcknowledge: () => void; answering: Answering }

/** One button of a step. A button that cannot be used now is dashed and says so to a screen reader. */
function PartButton({ button, can, why, actions }: { button: Button; can: PanelState["can"]; why: string | undefined; actions: Actions }) {
  const { label, key, main, can: allowed } = BUTTONS[button];
  const on = can[allowed];
  const { answering } = actions;
  const act = () => {
    if (!on) return;
    if (button === "acknowledge") actions.onAcknowledge();
    else if (button === "close") answering.openClose();
    else if (button === "confirm") answering.confirm();
    else answering.openNotRight();
  };
  return (
    <button className={`btn${on && main ? " main" : ""}`} aria-disabled={on ? undefined : true} aria-describedby={on ? undefined : why} data-answer={button} onClick={act}>
      {label}<span className="key" aria-hidden="true">{key}</span>
    </button>
  );
}

/** The form that opens in place of a step's buttons: the close form on the close step, Not right on the answer step. */
function formOf(step: PartStep, panel: PanelState, answering: Answering) {
  const { form } = answering;
  if (!form) return null;
  if (form.kind === "close" && step.buttons.includes("close")) return <CloseForm panel={panel} answering={answering} what={form.what} />;
  if (form.kind === "not_right" && step.buttons.includes("not_right")) return <NotRightForm answering={answering} />;
  return null;
}

function Step({ step, number, panel, actions }: { step: PartStep; number: number; panel: PanelState; actions: Actions }) {
  const form = formOf(step, panel, actions.answering);
  const { can } = panel;
  // the lines under the steps say why a button is off: looking back, or the close that waits for the agent
  const why = panel.part.off ? WHY.away : panel.closeBlocked ? WHY.blocked : panel.mode === "closed" ? WHY.closed : undefined;
  return (
    <li className="step">
      {step.done
        ? <span className="n done"><Tick label="Done" /></span>
        : <span className="n">{number}</span>}
      <span>
        <strong>{step.lead}</strong>{" "}
        {step.rule ? <RuleText text={step.text} rule={step.rule} /> : <Nums text={step.text} />}
        {form ?? step.buttons.map((button) => <PartButton key={button} button={button} can={can} why={why} actions={actions} />)}
      </span>
    </li>
  );
}

export function YourPart({ panel, onAcknowledge, answering }: { panel: PanelState; onAcknowledge: () => void; answering: Answering }) {
  const actions = { onAcknowledge, answering };
  const { part } = panel;
  return (
    <section className="part" aria-labelledby="p1">
      <h3 id="p1">Your part</h3>
      <p className="proc"><strong>{part.lead}</strong> {part.text}</p>
      {part.instructions.map((text) => <p key={text} className="proc">{text}</p>)}
      {part.notes.map((text) => <p key={text} className="fine">{text}</p>)}
      <ol className="steps">
        {part.steps.map((step, i) => <Step key={i} step={step} number={i + 1} panel={panel} actions={actions} />)}
      </ol>
      {answering.refusal && !answering.form && <p className="hint" role="alert">{answering.refusal}</p>}
      {panel.closeBlocked && <p className="fine" id={WHY.blocked}>{panel.closeBlocked}</p>}
      {part.fine && <p className="fine">{part.fine}</p>}
      {part.off && <p className="fine" id={WHY.away}>{part.off}</p>}
      {panel.mode === "closed" && part.steps.some((step) => step.buttons.length > 0) && <p className="fine" id={WHY.closed}>This alert is closed.</p>}
    </section>
  );
}
