// The tone of a new high alert: one short beep made with the Web Audio API. No sound file.
// A browser lets a page make sound only after a first click; "Start the shift" is that click.
// Every call is safe when the API is missing or blocked.

const PITCH_HZ = 880;
const LENGTH_S = 0.2;
const FADE_S = 0.02;      // a quick rise, so the start does not click
const LOUDNESS = 0.2;

let context: AudioContext | null = null;

export function playTone(): void {
  try {
    const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext };
    const Context = w.AudioContext ?? w.webkitAudioContext;
    if (!Context) return;
    context ??= new Context();
    const ctx = context;
    if (ctx.state === "suspended") void Promise.resolve(ctx.resume()).catch(() => undefined);
    const now = ctx.currentTime;
    const oscillator = ctx.createOscillator();
    const volume = ctx.createGain();
    oscillator.type = "sine";
    oscillator.frequency.value = PITCH_HZ;
    volume.gain.setValueAtTime(0, now);
    volume.gain.linearRampToValueAtTime(LOUDNESS, now + FADE_S);
    volume.gain.linearRampToValueAtTime(0, now + LENGTH_S);   // and a quick fall
    oscillator.connect(volume);
    volume.connect(ctx.destination);
    oscillator.start(now);
    oscillator.stop(now + LENGTH_S);
  } catch {
    // no sound: the band still says what happened
  }
}
