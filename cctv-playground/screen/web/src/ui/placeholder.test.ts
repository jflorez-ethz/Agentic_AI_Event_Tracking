import { describe, expect, it, vi } from "vitest";
import { placeholderWords, reasonOfFailure } from "./placeholder";

describe("the placeholder sentences (addition 1, item 4)", () => {
  it("gives each reason its own sentence", () => {
    const reasons = ["hidden", "source_off", "missing", "unplayable"];
    const words = reasons.map((r) => placeholderWords(r));
    expect(new Set(words).size).toBe(4);
    expect(placeholderWords("hidden")).toBe("Camera images are hidden. Switch Images on in the header to see them.");
    expect(placeholderWords("source_off")).toBe("No image. The footage source of this camera is switched off in the settings file.");
    expect(placeholderWords("missing")).toBe("No image. The video file of this camera is not on this machine. Everything else on the card is from the run files.");
    expect(placeholderWords("unplayable")).toBe("No image. The file is on this machine, but it is outside the project folder or in a format a browser cannot play. Everything else on the card is from the run files.");
  });

  it("drops the sentence about the card on a camera tile", () => {
    expect(placeholderWords("missing", "tile")).toBe("No image. The video file of this camera is not on this machine.");
    expect(placeholderWords("unplayable", "tile")).toBe("No image. The file is on this machine, but it is outside the project folder or in a format a browser cannot play.");
    expect(placeholderWords("hidden", "tile")).toBe(placeholderWords("hidden"));
  });

  it("reads an unknown or empty reason as a missing file", () => {
    expect(placeholderWords(null)).toBe(placeholderWords("missing"));
    expect(placeholderWords("what")).toBe(placeholderWords("missing"));
  });
});

describe("why a file the server sent did not show", () => {
  it("is the server's reason when it answers 404 with one", async () => {
    const fetcher = vi.fn(async () => new Response(JSON.stringify({ reason: "missing" }), { status: 404 }));
    expect(await reasonOfFailure("/api/media/CAM-05?kind=clip", fetcher)).toBe("missing");
    expect(fetcher).toHaveBeenCalledWith("/api/media/CAM-05?kind=clip", { headers: { Range: "bytes=0-0" } });
  });
  it("is unplayable when the server sends the file: the browser could not show it", async () => {
    expect(await reasonOfFailure("/x", async () => new Response("x", { status: 206 }))).toBe("unplayable");
    expect(await reasonOfFailure("/x", async () => new Response("x", { status: 200 }))).toBe("unplayable");
  });
  it("is missing when the server cannot be asked", async () => {
    expect(await reasonOfFailure("/x", async () => { throw new TypeError("down"); })).toBe("missing");
    expect(await reasonOfFailure("/x", async () => new Response("not json", { status: 500 }))).toBe("missing");
  });
});
