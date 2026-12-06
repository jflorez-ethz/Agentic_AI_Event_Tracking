// The window sizes of the layout tests, as "WxH" pairs.
// The owner uses the screen in a laptop window, 1260 to 1512 px wide and 700 to 980 px high, and it was designed at 1920 by 1080.

export type Size = { width: number; height: number; name: string };

/** The four laptop windows of the owner, smallest first. Flow tests that check a layout fact run at each of them. */
export const LAPTOPS: Size[] = ["1260x700", "1280x720", "1440x900", "1512x982"].map(parse);

/** The quick list: one phone, the laptop sizes and the design size. */
export const FAST = ["360x800", "1260x700", "1280x720", "1440x900", "1512x982", "1920x1080"];

/** The full list: 18 widths at two heights, and the laptop sizes. */
const WIDTHS = [320, 360, 390, 414, 480, 540, 600, 768, 820, 1024, 1180, 1280, 1366, 1440, 1536, 1680, 1920, 2560];
export const FULL = [...WIDTHS.flatMap((w) => [`${w}x1080`, `${w}x800`]), "1260x700", "1280x720", "1440x900", "1512x982"];

export function parse(pair: string): Size {
  const found = /^(\d+)x(\d+)$/.exec(pair.trim());
  if (!found) throw new Error(`"${pair}" is not a size like 1280x720`);
  return { width: Number(found[1]), height: Number(found[2]), name: pair.trim() };
}

/** SIZES: "full", "fast" or a comma list of WxH. The default is fast. */
export function sizesFrom(value: string | undefined): Size[] {
  const text = (value ?? "fast").trim();
  if (text === "full") return FULL.map(parse);
  if (text === "fast") return FAST.map(parse);
  return text.split(",").map(parse);
}
