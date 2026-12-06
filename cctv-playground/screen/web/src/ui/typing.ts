/** Where a letter key means nothing to the screen: a field, a list, a text area, or any dialog. */
export const TYPING = "input, select, textarea, [contenteditable=''], [contenteditable='true'], [role='dialog'], [role='alertdialog']";

/** An answer form that is open (the close form, Not right): while one is open no letter key acts, wherever the focus is. */
export const KEYS_OFF = "[data-keys-off]";

/**
 * A key press that may be a shortcut: no Ctrl, Alt or Meta, not held down, not handled, not in a field or a dialog, no dialog
 * open, and no answer form open.
 */
export function isShortcut(e: KeyboardEvent): boolean {
  if (e.ctrlKey || e.altKey || e.metaKey || e.repeat || e.defaultPrevented) return false;
  if (e.target instanceof Element && e.target.closest(TYPING)) return false;
  return !document.querySelector(`[aria-modal='true'], ${KEYS_OFF}`);
}
