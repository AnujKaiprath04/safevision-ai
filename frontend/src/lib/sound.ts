/**
 * Short alert tone made with the Web Audio API (no audio file to ship).
 * Browsers only allow sound after the user has interacted with the page; until
 * then this silently does nothing.
 */
let ctx: AudioContext | null = null;

export function playAlertTone(severity: "low" | "medium" | "high" | "critical") {
  try {
    const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctor) return;
    ctx ??= new Ctor();
    if (ctx.state === "suspended") void ctx.resume();
    // Higher severity: more beeps.
    const beeps = severity === "critical" ? 3 : severity === "high" ? 2 : 1;
    for (let i = 0; i < beeps; i++) {
      const start = ctx.currentTime + i * 0.18;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.0001, start);
      gain.gain.exponentialRampToValueAtTime(0.15, start + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.14);
      osc.connect(gain).connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 0.15);
    }
  } catch {
    // Sound is a nice-to-have; never break the page over it.
  }
}
