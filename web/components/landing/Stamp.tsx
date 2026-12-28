"use client";

import { useEffect, useRef, useState } from "react";
import { wantsCalm } from "@/lib/motion";
import { Envelope, Folded } from "./Sheet";

// What happens after you press the stamp, and how long each part takes in milliseconds
const WAY = [["press", 420], ["inked", 1000], ["fold", 950], ["in", 850], ["go", 800], ["sent", 0]] as const;
type Phase = "wait" | (typeof WAY)[number][0];

/** The email waits. Only your stamp sends it on its way. */
export function Stamp() {
  const [phase, setPhase] = useState<Phase>("wait");
  const [today, setToday] = useState("");
  const bench = useRef<HTMLDivElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const sent = phase === "sent";

  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => { // on a phone the page moved down to the letter: come back to the headline
    const say = bench.current!.previousElementSibling!;
    if (sent && say.getBoundingClientRect().top < 64) say.scrollIntoView({ behavior: wantsCalm() ? "auto" : "smooth" });
  }, [sent]);

  function press() {
    if (phase !== "wait") return;
    setToday(new Date().toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }));
    const below = bench.current!.getBoundingClientRect().bottom > innerHeight; // on a phone the letter is under the button
    if (below) bench.current!.scrollIntoView({ block: "center", behavior: wantsCalm() ? "auto" : "smooth" });
    if (wantsCalm()) return setPhase("sent");
    (function next(at: number) {
      setPhase(WAY[at][0]);
      if (at < WAY.length - 1) timer.current = setTimeout(() => next(at + 1), WAY[at][1]);
    })(0);
  }

  return (
    <div className="in sign" data-phase={phase}>
      <div className="say" aria-live="polite">
        <h2>{sent ? "Sent, exactly once." : "Nothing leaves without your stamp."}</h2>
        <p className="lead">
          {sent
            ? "No answer after 3 days? pwork writes a reminder. Then it waits for your stamp again."
            : "pwork writes the email. You can change every word, or throw it away. It goes out only when you approve it."}
        </p>
        {sent
          ? <button className="ink-button" onClick={() => setPhase("wait")}>Do it again</button>
          : <button className="ink-button" onClick={press} disabled={phase !== "wait"}>Stamp it</button>}
      </div>
      <div className="bench" ref={bench}>
        <div className="parcel">
          <div className="post back"><Envelope /></div>
          <Folded
            className="mail-sheet"
            parts={[
              <>
                <p className="to"><span>To</span>help@suraksha-motor.example</p>
                <p className="to"><span>Subject</span>Policy Update</p>
                <p className="dear">Dear Suraksha Motor Insurance team,</p>
              </>,
              <p key="why">
                My policy MH-4471 had a premium change from ₹7,800 to ₹9,200, which is an increase of ₹1,400 (17.9%). My
                policy also had a discount change from 20% to not applied. Why did the premium go up? Why did the discount
                change? If it is a mistake, please correct the premium.
              </p>,
              <>
                <p>I did not make a claim last year.</p>
                <p>Regards,<br />R. Mehta</p>
                <svg className="approved" viewBox="0 0 200 92" aria-hidden="true">
                  <filter id="worn"><feTurbulence baseFrequency="0.55" numOctaves="2" seed="4" /><feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -7 4.6" /><feComposite in="SourceGraphic" operator="in" /></filter>
                  <g filter="url(#worn)">
                    <rect x="4" y="4" width="192" height="84" rx="9" /><rect x="11" y="11" width="178" height="70" rx="5" />
                    <text x="100" y="51">Approved</text><text x="100" y="71" className="date">by you, {today}</text>
                  </g>
                </svg>
              </>,
            ]}
          />
          <div className="post front"><Envelope /></div>
        </div>
        <svg className="tool" viewBox="0 0 150 190" onClick={press} aria-hidden="true">
          <path className="wood" d="M75 4c23 0 35 15 35 32 0 20-17 25-19 46-1 16 5 26 11 34H48c6-8 12-18 11-34-2-21-19-26-19-46C40 19 52 4 75 4Z" />
          <path className="shine" d="M57 22c-7 9-4 22 3 31 7 10 9 22 7 40" />
          <path className="wood dark" d="M43 116h64v13H43z" />
          <path className="block" d="M14 129h122a7 7 0 0 1 7 7v29H7v-29a7 7 0 0 1 7-7Z" />
          <path className="rubber" d="M11 165h128v13H11z" />
        </svg>
        <svg className="postmark" viewBox="0 0 420 200" aria-hidden="true">
          <circle cx="100" cy="100" r="88" /><circle cx="100" cy="100" r="60" />
          <path d="M196 48q28-16 56 0t56 0 56 0 48 0M200 82q28-16 56 0t56 0 56 0 44 0M200 116q28-16 56 0t56 0 56 0 44 0M196 150q28-16 56 0t56 0 56 0 48 0" />
          <path id="ring" d="M28 100a72 72 0 0 1 144 0" className="none" />
          <text><textPath href="#ring" startOffset="50%">Test inbox</textPath></text>
          <text x="100" y="98" className="big">Sent</text><text x="100" y="120">{today}</text>
        </svg>
      </div>
    </div>
  );
}
