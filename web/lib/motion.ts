/** True when the person turned animations off on their device. CSS checks this by itself; scripts must ask. */
export const wantsCalm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
