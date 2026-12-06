import type { PanelState, PartStep } from "../state/types";
import { Tick } from "../ui/Icon";
import { Nums } from "./Nums";
import { RuleText } from "./RuleText";

type Button = PartStep["buttons"][number];

const BUTTONS: Record<Button, { label: string; key: string; main: boolean; can: keyof PanelState["can"] }> = {
  acknowledge: { label: "Acknowledge", key: "A", main: true, can: "acknowledge" },
  close: { label: "Close with a reason", key: "C", main: false, can: "close" },
  confirm: { label: "Confirm and close", key: "C", main: true, can: "confirm" },
  not_right: { label: "Not right, treat as an alert", key: "N", main: false, can: "notRight" },
};

interface Actions { onAcknowledge: () => void }

/** One button of a step. A button that cannot be used now is dashed and says so to a screen reader. Only Acknowledge does anything yet. */
function PartButton({ button, can, actions }: { button: Button; can: PanelState["can"]; actions: Actions }) {
  const { label, key, main, can: allowed } = BUTTONS[button];
  const on = can[allowed];
  const act = () => { if (on && button === "acknowledge") actions.onAcknowledge(); };
  return (
    <button className={`btn${on && main ? " main" : ""}`} aria-disabled={on ? undefined : true} onClick={act}>
      {label}<span className="key" aria-hidden="true">{key}</span>
    </button>
  );
}

function Step({ step, number, can, actions }: { step: PartStep; number: number; can: PanelState["can"]; actions: Actions }) {
  return (
    <li className="step">
      {step.done
        ? <span className="n done"><Tick label="Done" /></span>
        : <span className="n">{number}</span>}
      <span>
        <strong>{step.lead}</strong>{" "}
        {step.rule ? <RuleText text={step.text} rule={step.rule} /> : <Nums text={step.text} />}
        {step.buttons.map((button) => <PartButton key={button} button={button} can={can} actions={actions} />)}
      </span>
    </li>
  );
}

export function YourPart({ panel, onAcknowledge }: { panel: PanelState; onAcknowledge: () => void }) {
  const actions = { onAcknowledge };
  const { part } = panel;
  return (
    <section className="part" aria-labelledby="p1">
      <h3 id="p1">Your part</h3>
      <p className="proc"><strong>{part.lead}</strong> {part.text}</p>
      {part.instructions.map((text) => <p key={text} className="proc">{text}</p>)}
      {part.notes.map((text) => <p key={text} className="fine">{text}</p>)}
      <ol className="steps">
        {part.steps.map((step, i) => <Step key={i} step={step} number={i + 1} can={panel.can} actions={actions} />)}
      </ol>
      {panel.closeBlocked && <p className="fine">{panel.closeBlocked}</p>}
      {part.fine && <p className="fine">{part.fine}</p>}
      {part.off && <p className="fine">{part.off}</p>}
    </section>
  );
}
