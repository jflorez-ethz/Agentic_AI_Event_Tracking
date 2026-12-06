// The Cameras view (addition 1, item 6): every camera of the run at the replay time. The grid, and what each tile says.
import { clock } from "../state/time";
import type { CameraVideo, RunModel, ScreenState, StandingNow, Strip } from "../state/types";

export interface Grid { cols: number; rows: number; videoHeight: number }

/**
 * The grid that gives `n` tiles the biggest pictures (16 by 9) in a stage of width by height, with `gap` between tiles
 * and `reserve` px of each tile for its words (a number, or a function of the tile's width, as words wrap).
 */
export function bestGrid(n: number, width: number, height: number, gap: number, reserve: number | ((tileWidth: number) => number)): Grid {
  let best: Grid = { cols: Math.max(1, n), rows: 1, videoHeight: -Infinity };
  for (let cols = 1; cols <= Math.max(1, n); cols++) {
    const rows = Math.ceil(n / cols);
    const tileWidth = (width - (cols - 1) * gap) / cols;
    const rowHeight = (height - (rows - 1) * gap) / rows;
    const words = typeof reserve === "number" ? reserve : reserve(tileWidth);
    const videoHeight = Math.min((tileWidth * 9) / 16, rowHeight - words);
    if (videoHeight > best.videoHeight + 0.5) best = { cols, rows, videoHeight };
  }
  return best;
}

export interface TileAlert { card: string; title: string; label: string; standing: StandingNow; word: string; more: number }

const RANK: Record<StandingNow, number> = { high: 0, medium: 1, checking: 2, low: 3, not_confirmed: 4, explained: 5 };

/** The open card a camera's tile carries: the highest standing of its strips in the queue (both bays), then the queue's order. */
export function tileAlert(state: Pick<ScreenState, "groups" | "acknowledged">, camera: string): TileAlert | null {
  const strips: Strip[] = [...state.groups.flatMap((g) => g.strips), ...state.acknowledged].filter((s) => s.camera === camera);
  if (strips.length === 0) return null;
  const top = strips.reduce((a, b) => (RANK[b.standing] < RANK[a.standing] ? b : a));
  return { card: top.card, title: top.title, label: top.label, standing: top.standing, word: top.word, more: strips.length - 1 };
}

export interface TileFacts { id: string; area: string; credit: string | null; video: CameraVideo | null }

/** One tile per camera of the run, in the run's order. */
export function tiles(model: RunModel): TileFacts[] {
  return model.cameras.map((c) => ({ id: c.id, area: c.area, credit: c.credit ?? null, video: c.video ?? null }));
}

/** The lines of a tile: the camera's status, then where its recording is when the clock is outside it. */
export function tileNotes(model: Pick<RunModel, "run">, state: Pick<ScreenState, "cameraNotes">, camera: string,
  video: { start: number | null; duration: number | null } | null, t: number): string[] {
  const notes: string[] = [];
  for (const n of state.cameraNotes.filter((x) => x.camera === camera)) {
    notes.push(n.state === "degraded"
      ? `Degraded since ${clock(model, n.since)}: its picture cannot be judged.`
      : `Not judged since ${clock(model, n.since)}: an alert here may be missed.`);
  }
  if (video && video.start !== null) {
    if (t < video.start) notes.push(`The recording of this camera starts at ${clock(model, video.start)}.`);
    else if (video.duration !== null && t >= video.start + video.duration) notes.push(`The recording of this camera ended at ${clock(model, video.start + video.duration)}.`);
  }
  return notes;
}
