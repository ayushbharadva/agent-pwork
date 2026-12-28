"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { followScroll, part, wantsCalm } from "@/lib/motion";
import { Envelope, Policy } from "./Sheet";

const STEPS = [0.07, 0.3, 0.46, 0.6, 0.79]; // where each new sentence starts

/** The first screen, and then one letter that you follow: out of the envelope, onto the light table, beside last year's. */
export function Journey({ children }: { children: ReactNode }) {
  const box = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const more = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const calm = wantsCalm();
    return followScroll(box.current!, (at) => {
      const here = stage.current!;
      const set = (name: string, a: number, b: number) => {
        const value = part(at, a, b);
        here.style.setProperty(name, String(calm ? Math.round(value) : value.toFixed(4)));
        return value;
      };
      set("--lift", 0.05, 0.22);
      set("--old", 0.28, 0.42);
      set("--join", 0.46, 0.57);
      set("--mark", 0.6, 0.66);
      set("--pull", 0.64, 0.7);
      const sum = set("--sum", 0.79, 0.92);
      here.dataset.step = String(STEPS.filter((start) => at >= start).length);
      box.current!.dataset.field = at < 0.13 ? "sky" : "night";
      more.current!.textContent = `₹${Math.round(1400 * (calm ? 1 : sum)).toLocaleString("en-IN")}`;
    });
  }, []);

  return (
    <section id="how" className="journey" data-field="sky" ref={box}>
      <div className="stage" data-step="0" ref={stage}>
        <div className="dusk" />
        <div className="copy">{children}</div>
        <ol className="told-steps">
          <li><h2>This is all they send you.</h2><p>A new price. Not a word about the old one.</p></li>
          <li><h2>This is what you had last year.</h2><p>pwork finds it among the papers you saved. If it is not there, it asks you.</p></li>
          <li><h2>Hold both to the light.</h2><p>Everything that stayed the same becomes one line.</p></li>
          <li><h2>Two lines don&apos;t match.</h2><p>AI only reads the papers. Plain code compares them, so the maths is right.</p></li>
          <li>
            <h2><span className="sum" ref={more}>₹1,400</span> more to pay.</h2>
            <p>And the 20% discount for a year without a claim is gone. Now you know what to ask.</p>
          </li>
        </ol>
        <div className="board" aria-hidden="true">
          <div className="table" />
          <div className="post back"><Envelope /></div>
          <div className="carry last"><Policy old /></div>
          <div className="carry this"><div className="arrive"><Policy /></div></div>
          <div className="post front"><Envelope /></div>
        </div>
      </div>
    </section>
  );
}
