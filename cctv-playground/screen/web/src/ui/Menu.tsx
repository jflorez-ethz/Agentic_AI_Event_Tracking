import { useEffect, useRef } from "react";

export interface MenuItem {
  id: string;
  /** The bold line. */
  name: string;
  /** The small line under it. */
  detail: string;
  checked: boolean;
}

interface Props {
  /** The name of the menu for a screen reader. */
  label: string;
  items: MenuItem[];
  /** A line after the items. It is not an item. */
  note: string;
  onChoose: (id: string) => void;
  /** Escape or Tab. The one who opened the menu closes it and takes the focus back. */
  onClose: () => void;
}

/**
 * A list of choices with one checked, drawn under its button as its own layer (the stylesheet places it).
 * It takes the focus when it opens, on the checked item. Arrow down and up move through the items and wrap,
 * Home and End go to the first and the last, Enter and Space choose, Escape and Tab close.
 * Unlike a dialog it is not modal: the rest of the screen stays where it is.
 */
export function Menu({ label, items, note, onChoose, onClose }: Props) {
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const buttons = box.current?.querySelectorAll<HTMLElement>('[role="menuitemradio"]');
    if (!buttons || buttons.length === 0) return;
    const checked = items.findIndex((i) => i.checked);
    buttons[Math.max(checked, 0)].focus();
    // only when the menu opens: a change of the items does not move the focus
  }, []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    const buttons = [...(box.current?.querySelectorAll<HTMLElement>('[role="menuitemradio"]') ?? [])];
    const at = buttons.indexOf(document.activeElement as HTMLElement);
    const go = (to: number) => { e.preventDefault(); buttons[(to + buttons.length) % buttons.length]?.focus(); };
    if (e.key === "ArrowDown") go(at + 1);
    else if (e.key === "ArrowUp") go(at < 0 ? buttons.length - 1 : at - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(buttons.length - 1);
    else if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); onClose(); }
    else if ((e.key === "Enter" || e.key === " ") && at >= 0) { e.preventDefault(); onChoose(items[at].id); }
  };

  return (
    // a key that opened the menu must not click the item that now has the focus when it is let go
    <div className="menu" role="menu" aria-label={label} ref={box} onKeyDown={onKeyDown} onKeyUp={(e) => { if (e.key === " ") e.preventDefault(); }}>
      {items.map((item) => (
        <button key={item.id} type="button" role="menuitemradio" aria-checked={item.checked} tabIndex={-1} onClick={() => onChoose(item.id)}>
          <strong>{item.name}</strong>
          <span className="fsub num">{item.detail}</span>
        </button>
      ))}
      <p className="fsub">{note}</p>
    </div>
  );
}
