/** True when the person turned animations off on their device. CSS checks this by itself; scripts must ask. */
export const wantsCalm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** How far we are between a and b, from 0 to 1, with a soft start and end. */
export function part(at: number, a: number, b: number) {
  const x = Math.min(1, Math.max(0, (at - a) / (b - a)));
  return x * x * (3 - 2 * x);
}

/** Calls draw with 0 to 1 while you scroll through a tall box. It follows a little softly, like a hand. */
export function followScroll(box: HTMLElement, draw: (at: number) => void) {
  const calm = wantsCalm();
  let now = -1;
  let frame = 0;
  function step() {
    const { top, height } = box.getBoundingClientRect();
    const goal = Math.min(1, Math.max(0, -top / Math.max(1, height - innerHeight)));
    const next = calm || now < 0 || Math.abs(goal - now) < 0.0004 ? goal : now + (goal - now) * 0.18;
    if (next !== now) draw((now = next));
    frame = requestAnimationFrame(step);
  }
  const watch = new IntersectionObserver(([entry]) => {
    cancelAnimationFrame(frame);
    if (entry.isIntersecting) step();
  });
  watch.observe(box);
  return () => (watch.disconnect(), cancelAnimationFrame(frame));
}
