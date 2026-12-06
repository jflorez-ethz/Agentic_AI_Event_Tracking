import { Fragment } from "react";
import type { Check, SecondPart, Strip as StripData } from "../state/types";
import { Busy } from "../ui/Icon";
import { MARK_ICON, MARK_SR } from "./Marks";
import { PriorityIcon, cellClass } from "./Priority";
import { RuleText } from "./RuleText";

/** One part of the second line. A rule's name is a link to the rule. */
function Part({ part }: { part: SecondPart }) {
  return <RuleText text={part.text} rule={part.rule} />;
}

function Rec({ check }: { check: Check }) {
  return (
    <span className="rec">
      <span className="lab">{check.label}{" "}</span>
      {MARK_ICON[check.mark]()}
      <span>{check.word}<span className="sr">{MARK_SR[check.mark]}</span></span>
    </span>
  );
}

interface Props { strip: StripData; onOpen: (card: string) => void }

export function Strip({ strip, onOpen }: Props) {
  const classes = ["strip", "cols", "sc", strip.selected && "sel", strip.dashed && "expl", strip.again && "again"].filter(Boolean).join(" ");
  return (
    <li className={classes}>
      <span className={`pri ${cellClass(strip.standing)}`}><PriorityIcon standing={strip.standing} />{strip.word}</span>
      <span className="w num">
        <strong>{strip.strong}</strong>
        {strip.overdue && <span className="over">Overdue</span>}
        <span className="fact">{strip.fact}</span>
      </span>
      <span className="c"><strong>{strip.camera}</strong><span className="fact">{strip.area}</span></span>
      <span className="t">
        <span className="tl">
          <button className="open" aria-label={strip.label} aria-current={strip.selected ? "true" : undefined} onClick={() => onOpen(strip.card)}>{strip.title}</button>
          <span className="cid num">{strip.card}</span>
        </span>
        <span className="fact two">
          {strip.second.map((part, i) => <Fragment key={part.kind}>{i > 0 && " "}<Part part={part} /></Fragment>)}
        </span>
      </span>
      <span className="recs">
        {strip.cell
          ? <span className="rec one">{strip.cell.busy && <Busy />}<span>{strip.cell.text}</span></span>
          : strip.checks?.map((check) => <Rec key={check.label} check={check} />)}
      </span>
    </li>
  );
}
