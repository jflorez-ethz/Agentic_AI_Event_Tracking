// The sentence of the camera status band, one per camera.
import { describe, expect, test } from "vitest";
import { cameraSentence } from "./cameraBand";
import type { CameraNote } from "../state/types";

const model = { run: { start: "2018-03-11T13:50:00" } } as Parameters<typeof cameraSentence>[0];
const plain = (s: ReturnType<typeof cameraSentence>) => s.before + s.strong + s.after;

describe("cameraSentence", () => {
  test("a degraded camera: its picture cannot be judged, so an alert there may be missed", () => {
    const note: CameraNote = { camera: "CAM-06", area: "Lobby", state: "degraded", since: 437 };
    expect(cameraSentence(model, note)).toEqual({
      before: "CAM-06 Lobby is ", strong: "degraded",
      after: " since 13:57:17: its picture cannot be judged, so an alert there may be missed.",
    });
  });

  test("a camera that is not judged", () => {
    const note: CameraNote = { camera: "CAM-07", area: "Stairwell door", state: "not judged", since: 538 };
    expect(cameraSentence(model, note)).toEqual({
      before: "CAM-07 Stairwell door is ", strong: "not judged",
      after: " since 13:58:58: an alert there may be missed.",
    });
  });

  test("the words are read in one line, with the clock of the run", () => {
    expect(plain(cameraSentence(model, { camera: "CAM-01", area: "Drop-off loop", state: "degraded", since: 0 })))
      .toBe("CAM-01 Drop-off loop is degraded since 13:50:00: its picture cannot be judged, so an alert there may be missed.");
  });
});
