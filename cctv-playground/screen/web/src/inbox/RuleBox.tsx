import type { PanelState } from "../state/types";
import { Tick } from "../ui/Icon";

/** The rule that explained the alert: its words and a link to it. Shown only while a rule is the reason. */
export function RuleBox({ rule }: { rule: NonNullable<PanelState["rule"]> }) {
  return (
    <section aria-labelledby="rb1">
      <h3 id="rb1">The rule</h3>
      <div className="words">
        <strong className="num">{rule.id}</strong> {rule.name}{" "}
        <span className="status active"><Tick />Active</span>
      </div>
      <p style={{ marginTop: 6 }}><a href={`#/rules/${rule.id}`}>Open rule {rule.id} in Site rules</a></p>
    </section>
  );
}
