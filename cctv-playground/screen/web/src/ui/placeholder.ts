/** Why a camera image is not shown, in one sentence for each reason the server or the browser can give. */

const WORDS: Record<string, string> = {
  hidden: "Camera images are hidden. Switch Images on in the header to see them.",
  source_off: "No image. The footage source of this camera is switched off in the settings file.",
  missing: "No image. The video file of this camera is not on this machine.",
  unplayable: "No image. The file is on this machine, but it is outside the project folder or in a format a browser cannot play.",
};
/** On a card the rest still works: the alert comes from the run files, not from the footage. */
const ON_CARD = " Everything else on the card is from the run files.";

export function placeholderWords(reason: string | null, where: "card" | "tile" = "card"): string {
  const key = reason !== null && reason in WORDS ? reason : "missing";
  const card = where === "card" && (key === "missing" || key === "unplayable");
  return WORDS[key] + (card ? ON_CARD : "");
}

type Fetcher = (url: string, init: RequestInit) => Promise<Response>;

/**
 * A picture or a clip the model said was there did not show. Ask the server for its first byte: a 404 carries the
 * server's reason; a file that comes back means the browser could not show it.
 */
export async function reasonOfFailure(src: string, fetcher: Fetcher = (u, i) => fetch(u, i)): Promise<string> {
  try {
    const answer = await fetcher(src, { headers: { Range: "bytes=0-0" } });
    if (answer.ok) return "unplayable";
    const body = await answer.json() as { reason?: unknown };
    return typeof body.reason === "string" ? body.reason : "missing";
  } catch {
    return "missing";
  }
}
