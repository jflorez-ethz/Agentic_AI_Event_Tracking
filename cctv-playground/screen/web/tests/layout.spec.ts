// The facts of section 8 of the brief: the layout at its two breakpoints, the frame ground, the sizes of what a person presses,
// the smallest text, no motion, and the focus ring.
import { expect, test, type Page } from "@playwright/test";
import { fresh } from "./session";
import { ready, states, visit } from "./states";

async function open(page: Page, width: number, height: number, path: string, theme = "light") {
  await fresh(page, { front: "13:59:55" });
  await page.setViewportSize({ width, height });
  await page.goto(`${path}${path.includes("?") ? "&" : "?"}theme=${theme}#/inbox`);
  await ready(page);
  await page.waitForSelector("section.board .strip, article.detail h2.atitle");
}

const BASE = "/?t=13:59:55&open=A-009";

test.describe("the layout", () => {
  test("at 1920 by 1080 the window does not scroll and neither the queue nor the panel needs to", async ({ page }) => {
    await open(page, 1920, 1080, BASE);
    const sizes = await page.evaluate(() => {
      const doc = document.documentElement;
      const box = (sel: string) => { const el = document.querySelector(sel)!; return { scroll: el.scrollHeight, client: el.clientHeight }; };
      return { windowY: doc.scrollHeight - window.innerHeight, windowX: doc.scrollWidth - window.innerWidth, board: box(".board"), detail: box(".detail") };
    });
    expect(sizes.windowY).toBeLessThanOrEqual(0);
    expect(sizes.windowX).toBeLessThanOrEqual(0);
    expect(sizes.board.scroll).toBeLessThanOrEqual(sizes.board.client);
    expect(sizes.detail.scroll).toBeLessThanOrEqual(sizes.detail.client);
  });

  test("from 1100 px the queue gives the panel room for its columns, and with no card open it keeps up to 880 px; at 1099 the card shows alone", async ({ page }) => {
    const beside = () => page.evaluate(() => {
      const board = document.querySelector(".board")!.getBoundingClientRect(), detail = document.querySelector(".detail")!.getBoundingClientRect();
      return { width: board.width, besideX: detail.left >= board.right, sameRow: detail.top < board.bottom, scrolls: document.documentElement.scrollHeight > window.innerHeight };
    });
    for (const width of [1340, 1339, 1260, 1100]) {
      await open(page, width, 900, BASE);
      const wide = await beside();
      expect(wide.besideX, `${width}: the panel is beside the queue`).toBe(true);
      expect(wide.sameRow).toBe(true);
      expect(wide.scrolls, `${width}: the window does not scroll`).toBe(false);
      expect(wide.width, `${width}: the queue shrinks`).toBeLessThan(880);
      expect(wide.width, "but never below where its strips are still readable").toBeGreaterThanOrEqual(420);
    }
    await open(page, 1340, 900, "/?t=13:59:55");                // no card open: the queue keeps its 880 px
    expect(await page.evaluate(() => document.querySelector(".board")!.getBoundingClientRect().width)).toBe(880);
    await open(page, 1100, 900, "/?t=13:59:55");                // no card open, and the block beside it keeps room
    const none = await beside();
    expect(none).toMatchObject({ besideX: true, sameRow: true, scrolls: false });
    expect(none.width).toBeLessThan(880);
    await open(page, 1099, 900, BASE);
    expect(await page.evaluate(() => ({ board: document.querySelectorAll(".board").length, scrolls: document.documentElement.scrollHeight > window.innerHeight }))).toEqual({ board: 0, scrolls: true });
  });

  test("at 1920 by 1080 the queue keeps its 880 px beside the open panel", async ({ page }) => {
    await open(page, 1920, 1080, BASE);
    expect(await page.evaluate(() => document.querySelector(".board")!.getBoundingClientRect().width)).toBe(880);
  });

  for (const theme of ["light", "dark"]) {
    test(`the header and the replay bar have the frame ground, ${theme}`, async ({ page }) => {
      await open(page, 1280, 800, BASE, theme);
      const grounds = await page.evaluate(() => {
        const token = (() => { const probe = document.createElement("div"); probe.style.background = "var(--frame)"; document.querySelector(".gs")!.append(probe); const c = getComputedStyle(probe).backgroundColor; probe.remove(); return c; })();
        return { token, frames: Array.from(document.querySelectorAll(".frame")).map((el) => `${el.tagName.toLowerCase()} ${getComputedStyle(el).backgroundColor}`) };
      });
      expect(grounds.frames.length).toBeGreaterThanOrEqual(2);
      expect(grounds.frames).toEqual(grounds.frames.map((f) => `${f.split(" ")[0]} ${grounds.token}`));
      expect(grounds.frames.map((f) => f.split(" ")[0]).sort()).toEqual(["footer", "header"]);
    });
  }

  test("a frame has the same ground when the bar is unfolded", async ({ page }) => {
    await open(page, 1280, 800, `${BASE}&bar=open`, "dark");
    const same = await page.evaluate(() => new Set(Array.from(document.querySelectorAll(".frame")).map((el) => getComputedStyle(el).backgroundColor)).size);
    expect(same).toBe(1);
  });
});

test.describe("keyboard focus", () => {
  /** The outline colour of the focused element, and a token read through a probe so that no colour is typed here. */
  const ring = (page: Page, sel: string) => page.evaluate(async (selector) => {
    const el = document.querySelector<HTMLElement>(selector)!;
    el.focus();
    return { outline: getComputedStyle(el).outlineColor, width: getComputedStyle(el).outlineWidth, focused: document.activeElement === el };
  }, sel);
  const token = (page: Page, name: string) => page.evaluate((n) => {
    const probe = document.createElement("div");
    probe.style.color = `var(${n})`;
    document.querySelector(".gs")!.append(probe);
    const c = getComputedStyle(probe).color;
    probe.remove();
    return c;
  }, name);

  for (const theme of ["light", "dark"]) {
    test(`a button of the page rings in --focus, a button of the frame in the frame's own ring, ${theme}`, async ({ page }) => {
      await open(page, 1280, 800, BASE, theme);
      await page.keyboard.press("Tab");                       // the keyboard is in use, so :focus-visible applies
      const own = await ring(page, "article.detail button.btn");
      expect(own.focused).toBe(true);
      expect(own.outline).toBe(await token(page, "--focus"));
      expect(own.width).toBe("3px");
      const frame = await ring(page, "footer.frame .fbtn");
      expect(frame.focused).toBe(true);
      expect(frame.outline).toBe("rgb(156, 200, 255)");   // the frame's own ring, light or dark: it stands on the dark frame
      expect(frame.width).toBe("3px");
      const header = await ring(page, "header.frame .fbtn");
      expect(header.outline).toBe("rgb(156, 200, 255)");
    });
  }
});

// every state, both themes: the sizes, the smallest text and no motion
const PRESSABLE = "button, a.fbtn, a.bbtn, a.btn, a.chip, a.tab, .fbtn, .bbtn, .btn, .chip, .tab, select, textarea, input:not([type]), input[type=text], input[type=search], input[type=email], input[type=number], input[type=url], input[type=tel], input[type=password]";

const measure = (page: Page) =>
  page.evaluate((pressable) => {
        const shown = (el: Element) => {
          const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
          return r.width > 1.5 && r.height > 1.5 && cs.visibility !== "hidden" && cs.display !== "none" && !el.closest(".sr");
        };
        const name = (el: Element) => `${el.tagName.toLowerCase()}${el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).join(".") : ""} "${(el.textContent ?? "").trim().slice(0, 30)}"`;
        // the open button of a strip is as high as its text, and its ::after covers the strip: that is the size it is pressed at
        const pressedAt = (el: Element) => (el.classList.contains("open") ? parseFloat(getComputedStyle(el, "::after").height) : el.getBoundingClientRect().height);
        const small = Array.from(document.querySelectorAll(pressable)).filter(shown).filter((el) => pressedAt(el) < 43.99).map((el) => `${name(el)} is ${pressedAt(el).toFixed(1)} px high`);
        const strips = Array.from(document.querySelectorAll(".strip")).filter(shown).filter((el) => el.getBoundingClientRect().height < 65.99).map((el) => `${name(el)} is ${el.getBoundingClientRect().height.toFixed(1)} px high`);
        const text: string[] = [];
        const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          const el = node.parentElement;
          if (!node.nodeValue?.trim() || !el || !shown(el)) continue;
          const size = parseFloat(getComputedStyle(el).fontSize);
          if (size < 12.5) text.push(`${name(el)} is ${size} px`);
        }
        const motion: string[] = [];
        const zero = (value: string) => value.split(",").every((v) => parseFloat(v) === 0);
        for (const el of Array.from(document.querySelectorAll("*"))) {
          const cs = getComputedStyle(el);
          if (!zero(cs.transitionDuration) || !zero(cs.animationDuration)) motion.push(`${name(el)}: ${cs.transitionDuration} / ${cs.animationDuration}`);
        }
        return { small, strips, text, motion };
  }, PRESSABLE);
for (const state of states) {
  for (const theme of ["light", "dark"]) {
    test(`sizes, text and motion: ${state.name}, ${theme}`, async ({ page }) => {
      await visit(page, state, theme);
      const found = await measure(page);
      expect.soft(found.small, "pressable things under 44 px").toEqual([]);
      expect.soft(found.strips, "strips under 66 px").toEqual([]);
      expect.soft(found.text, "text under 12.5 px").toEqual([]);
      expect.soft(found.motion, "transitions and animations").toEqual([]);
    });
  }
}

test("the measures do find a small button, a small strip, small text and a transition", async ({ page }) => {
  await visit(page, states.find((s) => s.name === "inbox-1359")!, "light");
  await page.addStyleTag({ content: ".fbtn{min-height:30px!important;height:30px}.strip .cid{font-size:11px!important}.strip{min-height:40px!important;height:40px}.gs .band,.gs .head1{transition:color 1s}" });
  const found = await measure(page);
  expect(found.small.length).toBeGreaterThan(0);
  expect(found.strips.length).toBeGreaterThan(0);
  expect(found.text.length).toBeGreaterThan(0);
  expect(found.motion.length).toBeGreaterThan(0);
});
