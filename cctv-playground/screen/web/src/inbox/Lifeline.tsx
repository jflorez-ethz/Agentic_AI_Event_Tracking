import type { LifeStep } from "../state/types";

/** The steps of how the alert reached the screen, at the top right of the panel. */
export function Lifeline({ steps }: { steps: LifeStep[] }) {
  return (
    <ol className="life sc num" aria-label="How this alert reached you">
      {steps.map((step, i) => <li key={i}><strong>{step.at}</strong>{step.text}</li>)}
    </ol>
  );
}
