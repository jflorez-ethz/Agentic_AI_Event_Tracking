// Addition 1, item 6: how a camera tile's video follows the replay clock. The player is a stand-in, not a browser video.
import { describe, expect, test } from "vitest";
import { fresh, syncOne, type Player } from "./sync";

/** Behaves like a browser video for what the sync reads and sets: setting a speed it cannot play throws, as Chrome does. */
class FakePlayer implements Player {
  paused = true; duration = 840; seeking = false; readyState = 4;
  maxRate = 16; seeks: number[] = [];
  private t = 0; private rate = 1;
  get currentTime() { return this.t; }
  set currentTime(v: number) { this.t = v; this.seeks.push(v); }
  get playbackRate() { return this.rate; }
  set playbackRate(v: number) { if (v > this.maxRate) throw new DOMException("not supported", "NotSupportedError"); this.rate = v; }
  play() { this.paused = false; return Promise.resolve(); }
  pause() { this.paused = true; }
  /** where the video got to by itself, not a move made by the sync */
  drift(t: number) { this.t = t; }
}

describe("a tile's video and the clock", () => {
  test("paused: it shows the picture of the clock's time, and is paused", () => {
    const p = new FakePlayer();
    const r = syncOne(p, { at: 125.4, playing: false, speed: 1 }, fresh(), 0);
    expect(p.paused).toBe(true);
    expect(p.currentTime).toBeCloseTo(125.4);
    expect(r.note).toBeNull();
  });

  test("playing: it plays at the replay's speed and is moved only when it is off by more than a quarter second", () => {
    const p = new FakePlayer();
    p.drift(100);
    let m = syncOne(p, { at: 100.1, playing: true, speed: 1 }, fresh(), 0).memo;
    expect(p.paused).toBe(false);
    expect(p.playbackRate).toBe(1);
    expect(p.seeks).toEqual([]);
    p.drift(100);   // fell behind by 0.6 s
    m = syncOne(p, { at: 100.6, playing: true, speed: 1 }, m, 1000).memo;
    expect(p.seeks).toHaveLength(1);
    expect(Math.abs(p.currentTime - 100.6)).toBeLessThanOrEqual(0.5);
  });

  test("a jump of the clock moves the picture at once", () => {
    const p = new FakePlayer();
    p.drift(10);
    syncOne(p, { at: 400, playing: true, speed: 1 }, fresh(), 0);
    expect(p.currentTime).toBeGreaterThanOrEqual(400);
    expect(p.currentTime).toBeLessThan(400.5);
  });

  test("speed 4 and 16: the video plays faster", () => {
    const p = new FakePlayer();
    syncOne(p, { at: 0, playing: true, speed: 4 }, fresh(), 0);
    expect(p.playbackRate).toBe(4);
    syncOne(p, { at: 0, playing: true, speed: 16 }, fresh(), 0);
    expect(p.playbackRate).toBe(16);
  });

  test("when it cannot keep up at 16 times, it steps the picture and says so", () => {
    const p = new FakePlayer();
    let m = fresh();
    let at = 0;
    for (let i = 0; i < 20; i++) {
      at += 4;                         // the clock moves 4 s each 250 ms at 16 times
      const r = syncOne(p, { at, playing: true, speed: 16 }, m, i * 250);
      m = r.memo;
      p.drift(Math.max(0, at - 2));    // the video always ends up 2 s behind
    }
    expect(m.mode).toBe("steps");
    const r = syncOne(p, { at: at + 4, playing: true, speed: 16 }, m, 20 * 250);
    expect(r.note).toBe("steps");
    expect(p.paused).toBe(true);
    expect(p.currentTime).toBeCloseTo(at + 4);
  });

  test("a speed the browser refuses is stepped at once", () => {
    const p = new FakePlayer();
    p.maxRate = 4;
    const r = syncOne(p, { at: 10, playing: true, speed: 16 }, fresh(), 0);
    expect(r.memo.mode).toBe("steps");
    expect(r.note).toBe("steps");
    expect(p.paused).toBe(true);
  });

  test("at 1 time it never steps, it only corrects", () => {
    const p = new FakePlayer();
    let m = fresh();
    for (let i = 0; i < 20; i++) {
      const r = syncOne(p, { at: i, playing: true, speed: 1 }, m, i * 1000);
      m = r.memo;
      p.drift(Math.max(0, i - 2));
    }
    expect(m.mode).toBe("smooth");
  });

  test("a new speed, a pause or a play starts smooth again", () => {
    const p = new FakePlayer();
    p.maxRate = 4;
    let m = syncOne(p, { at: 10, playing: true, speed: 16 }, fresh(), 0).memo;
    expect(m.mode).toBe("steps");
    m = syncOne(p, { at: 10, playing: true, speed: 4 }, m, 100).memo;
    expect(m.mode).toBe("smooth");
    expect(p.playbackRate).toBe(4);
  });

  test("before the recording starts and after it ends: paused at its first or last picture", () => {
    const p = new FakePlayer();
    p.duration = 73;
    p.drift(30);
    let r = syncOne(p, { at: -5, playing: true, speed: 1 }, fresh(), 0);
    expect([r.note, p.paused, p.currentTime]).toEqual(["before", true, 0]);
    r = syncOne(p, { at: 90, playing: true, speed: 1 }, fresh(), 0);
    expect(r.note).toBe("after");
    expect(p.paused).toBe(true);
    expect(p.currentTime).toBeGreaterThan(72.8);
  });

  test("a video with no metadata yet is left alone", () => {
    const p = new FakePlayer();
    p.readyState = 0;
    const r = syncOne(p, { at: 50, playing: true, speed: 1 }, fresh(), 0);
    expect(p.seeks).toEqual([]);
    expect(r.note).toBeNull();
  });
});
