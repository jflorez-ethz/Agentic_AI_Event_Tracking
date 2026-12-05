import { Fragment } from "react";
import type { PanelState } from "../state/types";
import { MARK_ICON, MARK_SR } from "./Marks";

export function Checked({ panel }: { panel: PanelState }) {
  return (
    <section aria-labelledby="c1">
      <h3 id="c1">What was checked</h3>
      {panel.checkedIntro && <p className="small sub" style={{ marginBottom: 6 }}>{panel.checkedIntro}</p>}
      <div className="tbl">
        {panel.checks.map((check) => (
          <Fragment key={check.label}>
            <span><strong>{check.label}</strong></span>
            <span>
              <span className="st">
                {MARK_ICON[check.mark]()}
                <span>{check.word}<span className="sr">{MARK_SR[check.mark]}</span></span>
              </span>
              <span className="note">{check.note}</span>
            </span>
          </Fragment>
        ))}
      </div>
    </section>
  );
}
