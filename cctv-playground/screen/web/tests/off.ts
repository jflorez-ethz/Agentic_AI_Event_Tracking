import type { Page } from "@playwright/test";

/**
 * Every button that is off (`aria-disabled="true"`) must say why: its `aria-describedby` names an element that has words.
 * Returns one entry per button that does not, with its text. (A link that is off, like the Rules item of a run without
 * rules, has its reason in its own name and is not a button.)
 */
export async function offWithoutReason(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const out: string[] = [];
    for (const button of document.querySelectorAll<HTMLElement>('button[aria-disabled="true"]')) {
      const ids = (button.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(Boolean);
      const words = ids.map((id) => document.getElementById(id)?.textContent?.trim() ?? "").join("");
      if (!words) out.push(`"${(button.getAttribute("aria-label") ?? button.textContent ?? "").replace(/\s+/g, " ").trim()}" is off and has no reason`);
    }
    return out;
  });
}
