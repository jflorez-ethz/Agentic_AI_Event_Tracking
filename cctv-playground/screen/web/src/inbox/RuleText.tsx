/** A text in which "rule R-001" is a link to that rule. The text is left as it is when it does not name the rule. */
export function RuleText({ text, rule }: { text: string; rule?: string }) {
  const name = rule ? `rule ${rule}` : null;
  const at = name ? text.indexOf(name) : -1;
  if (!rule || !name || at < 0) return <>{text}</>;
  return <>{text.slice(0, at)}<a href={`#/rules/${rule}`}>{name}</a>{text.slice(at + name.length)}</>;
}
