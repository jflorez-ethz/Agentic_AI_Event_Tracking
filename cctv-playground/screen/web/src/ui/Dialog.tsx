import { useEffect, useRef, type ReactNode } from "react";

const FOCUSABLE = 'input:not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])';

interface Props {
  /** The id of the heading that names the dialog. */
  labelledBy: string;
  role?: "dialog" | "alertdialog";
  /** Escape closes the dialog only when there is a way to cancel. */
  onCancel?: () => void;
  /** A selector inside the dialog for the element that takes the focus first. Without it, the first field or button. */
  initialFocus?: string;
  children: ReactNode;
}

/**
 * A modal dialog over a backdrop. It takes the focus when it opens (the first field or button), keeps it
 * (Tab and Shift+Tab stay inside, and the rest of the screen cannot be reached), and gives it back to the
 * element that had it. It is drawn inside the screen's own root so the tokens apply.
 */
export function Dialog({ labelledBy, role = "dialog", onCancel, initialFocus, children }: Props) {
  const backdrop = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const cancel = useRef(onCancel);
  cancel.current = onCancel;

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const shell = backdrop.current?.parentElement;
    // everything else on the screen is out of reach while the dialog is open
    const others = shell ? [...shell.children].filter((el): el is HTMLElement => el instanceof HTMLElement && el !== backdrop.current && !el.inert) : [];
    others.forEach((el) => { el.inert = true; });
    const wanted = initialFocus ? box.current?.querySelector<HTMLElement>(initialFocus) : null;
    (wanted ?? box.current?.querySelector<HTMLElement>(FOCUSABLE))?.focus();
    return () => {
      others.forEach((el) => { el.inert = false; });
      if (opener?.isConnected) opener.focus();
    };
  }, []);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape" && cancel.current) {
      e.preventDefault();
      cancel.current();
    } else if (e.key === "Tab" && box.current) {
      const inside = [...box.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (inside.length === 0) { e.preventDefault(); return; }
      const first = inside[0], last = inside[inside.length - 1];
      const at = document.activeElement;
      if (e.shiftKey && (at === first || !box.current.contains(at))) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (at === last || !box.current.contains(at))) { e.preventDefault(); first.focus(); }
    }
  };

  return (
    <div className="backdrop" ref={backdrop} onKeyDown={onKeyDown}>
      <div className="dialog" ref={box} role={role} aria-modal="true" aria-labelledby={labelledBy}>
        {children}
      </div>
    </div>
  );
}
