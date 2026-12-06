// Every colour is a token: no hex value, rgb(), hsl() or colour name as a value in a component or in app.css, and the
// stylesheet of the design is the design's own, byte for byte.
import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, test } from "vitest";

const SRC = path.resolve(import.meta.dirname);

/** The CSS colour names. `transparent`, `currentColor`, `inherit` and `none` are not colours of their own. */
const NAMES = ("aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse chocolate coral " +
  "cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred " +
  "darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite " +
  "forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen " +
  "lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray " +
  "lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue " +
  "mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid " +
  "palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon " +
  "sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white " +
  "whitesmoke yellow yellowgreen").split(" ");
const NAME = new RegExp(`\\b(${NAMES.join("|")})\\b`, "i");

const HEX = /#[0-9a-fA-F]{3,8}\b/;
const FUNCTION = /\b(rgb|rgba|hsl|hsla|hwb|lab|lch|oklab|oklch)\(/i;
/** CSS properties that take a colour; a name in one of their values is a colour. */
const COLOUR_PROPERTY = /(?:^|[;{\s])(color|background|background-color|border|border-[a-z]+|outline|outline-color|fill|stroke|box-shadow|text-shadow|caret-color|accent-color|stop-color)\s*:\s*([^;}]*)/gi;

/** What is a colour that is not a token, in the text of one file. `css` is true for a stylesheet. */
export function colourValues(text: string, css: boolean): string[] {
  const found: string[] = [];
  const code = css ? text.replace(/\/\*[\s\S]*?\*\//g, "") : text.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
  for (const line of code.split("\n")) {
    const hex = HEX.exec(line), fn = FUNCTION.exec(line);
    if (hex) found.push(hex[0]);
    if (fn) found.push(fn[0]);
  }
  if (css) {
    for (const m of code.matchAll(COLOUR_PROPERTY)) {
      const name = NAME.exec(m[2].replace(/var\([^)]*\)/g, ""));
      if (name) found.push(name[0]);
    }
  } else {
    // a string that is a colour name, and a colour property written inside a string (a style attribute, a CSS text)
    for (const m of code.matchAll(/(["'`])([a-zA-Z]+)\1/g)) if (NAMES.includes(m[2].toLowerCase())) found.push(m[2]);
    for (const m of code.matchAll(/(?:fill|stroke|stopColor|color|background|backgroundColor|borderColor)\s*[=:]\s*["']([a-zA-Z]+)["']/g)) if (NAMES.includes(m[1].toLowerCase())) found.push(m[1]);
  }
  return found;
}

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return name === "fixtures" ? [] : files(full);
    return [full];
  });
}

const OWN = files(SRC).filter((f) => {
  const name = path.basename(f);
  if (name === "guard-screen.css") return false;                       // the design's file, compared below
  if (/\.test\.ts$/.test(name) || /\.(json)$/.test(name)) return false;  // tests and fixtures
  return /\.(tsx|ts|css)$/.test(name);
});

describe("the detector", () => {
  test("it finds a hex colour, a colour function and a colour name", () => {
    expect(colourValues("a { color: #14181B }", true)).toEqual(["#14181B"]);
    expect(colourValues("a { color: #fff; }", true)).toEqual(["#fff"]);
    expect(colourValues("a { background: rgb(1, 2, 3) }", true)).toEqual(["rgb("]);
    expect(colourValues("a { border: 1px solid red }", true)).toEqual(["red"]);
    expect(colourValues("a { box-shadow: 0 0 0 5px white }", true)).toEqual(["white"]);
    expect(colourValues('<path fill="#E5484D" />', false)).toEqual(["#E5484D"]);
    expect(colourValues('<path fill="white" />', false).length).toBeGreaterThan(0);
    expect(colourValues('const c = { color: "tomato" }', false).length).toBeGreaterThan(0);
    expect(colourValues("const x = `hsl(10 20% 30%)`", false)).toEqual(["hsl("]);
  });

  test("it leaves tokens, addresses and the words of a sentence alone", () => {
    expect(colourValues("a { color: var(--frame-text); background: transparent; border: 1px solid currentColor }", true)).toEqual([]);
    expect(colourValues('<a href="#/inbox">The red zone, a white door</a>', false)).toEqual([]);
    expect(colourValues("a { font-family: 'Barlow', system-ui, sans-serif; border-radius: var(--radius-tag) }", true)).toEqual([]);
    expect(colourValues('<svg stroke="currentColor" fill="none" fill="var(--medium)" />', false)).toEqual([]);
    expect(colourValues("// #E5484D in a comment\nconst a = 1;", false)).toEqual([]);
  });
});

describe("every colour is a token", () => {
  test("the files of the front end are found", () => {
    expect(OWN.length).toBeGreaterThan(40);
    expect(OWN.some((f) => f.endsWith("app.css"))).toBe(true);
    expect(OWN.some((f) => f.endsWith("Lanes.tsx"))).toBe(true);
  });

  test("no component, module or app.css holds a hex colour, rgb(), hsl() or a colour name as a value", () => {
    const faults = OWN.flatMap((f) => colourValues(readFileSync(f, "utf8"), f.endsWith(".css")).map((v) => `${path.relative(SRC, f)}: ${v}`));
    expect(faults).toEqual([]);
  });

  test("guard-screen.css has the same bytes as the design's file", () => {
    const mine = readFileSync(path.join(SRC, "styles/guard-screen.css"));
    const design = readFileSync(path.resolve(SRC, "../../design/guard-screen.css"));
    expect(mine.equals(design)).toBe(true);
  });
});
