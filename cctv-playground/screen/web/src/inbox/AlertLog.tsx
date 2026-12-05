import type { LogEntry } from "../state/types";

export function AlertLog({ log }: { log: LogEntry[] }) {
  return (
    <section aria-labelledby="l1">
      <h3 id="l1">Log of this alert</h3>
      <ol className="rail">
        {log.map((entry, i) => (
          <li key={i} className={entry.todo ? "todo" : undefined}>
            <span className="num">{entry.at}</span>
            <span className="nd"><i></i></span>
            <span>{entry.lead && <strong>{entry.lead}</strong>}{entry.lead && entry.text ? " " : ""}{entry.text}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
