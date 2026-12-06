// The words of the camera status band: one sentence per camera whose picture is degraded or not judged.
import { clock } from "../state/time";
import type { CameraNote, RunModel } from "../state/types";

export interface CameraWords { before: string; strong: string; after: string }

/** "CAM-06 Lobby is **degraded** since 13:57:17: ...", in three parts so the state can be set in bold. */
export function cameraSentence(model: Pick<RunModel, "run">, note: CameraNote): CameraWords {
  const since = ` since ${clock(model, note.since)}`;
  return {
    before: `${note.camera} ${note.area} is `,
    strong: note.state,
    after: note.state === "degraded"
      ? `${since}: its picture cannot be judged, so an alert there may be missed.`
      : `${since}: an alert there may be missed.`,
  };
}
