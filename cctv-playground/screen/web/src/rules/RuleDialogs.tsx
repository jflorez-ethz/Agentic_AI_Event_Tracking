import { useState } from "react";
import { Dialog } from "../ui/Dialog";
import type { Overview } from "./types";

interface Props {
  /** Resolves when the change was made or has failed (the failure is shown on the view). */
  onConfirm: () => Promise<unknown>;
  onCancel: () => void;
}

/** What the person is about to lose when the starter rules come back: the rules that are not starter rules, and any edits. */
const dropped = (overview: Overview): string => {
  const extra = overview.rules.map((r) => r.rule.id as string).filter((id) => !overview.starter_ids.includes(id));
  return extra.length > 0 ? `${extra.join(", ")} and your edits are dropped.` : "Your edits are dropped.";
};

/** Asked first: "Put the starter rules back?" */
export function ResetRulesDialog({ overview, onConfirm, onCancel }: Props & { overview: Overview }) {
  const [busy, setBusy] = useState(false);
  const go = async () => { if (busy) return; setBusy(true); await onConfirm(); setBusy(false); };
  const count = overview.starter_ids.length;
  return (
    <Dialog labelledBy="rs1" role="alertdialog" onCancel={onCancel} initialFocus="[data-cancel]">
      <h2 id="rs1">Put the starter rules back?</h2>
      <p>The working copy goes back to the {count} starter rules. {dropped(overview)} The change goes into the shift log.</p>
      <div className="btns">
        <button type="button" className="btn main auto" aria-disabled={busy ? "true" : undefined} onClick={go}>Reset to starter rules</button>
        <button type="button" className="btn auto" data-cancel onClick={onCancel}>Cancel</button>
      </div>
    </Dialog>
  );
}

/** Asked first: "Drop R-004?" */
export function DropRuleDialog({ id, onConfirm, onCancel }: Props & { id: string }) {
  const [busy, setBusy] = useState(false);
  const go = async () => { if (busy) return; setBusy(true); await onConfirm(); setBusy(false); };
  return (
    <Dialog labelledBy="dr1" role="alertdialog" onCancel={onCancel} initialFocus="[data-cancel]">
      <h2 id="dr1">Drop {id}?</h2>
      <p>The rule leaves the working copy. Alerts it already explained stay as they are, each still waiting for a person. The change goes into the shift log.</p>
      <div className="btns">
        <button type="button" className="btn main auto" aria-disabled={busy ? "true" : undefined} onClick={go}>Drop {id}</button>
        <button type="button" className="btn auto" data-cancel onClick={onCancel}>Cancel</button>
      </div>
    </Dialog>
  );
}
