"use client";

import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";
import { followScroll, part, wantsCalm } from "@/lib/motion";

const CODE = "https://github.com/ayushbharadva/agent-pwork";
const HERE = [["How it works", "#how"], ["In your language", "#languages"], ["Your stamp", "#stamp"], ["Inside the app", "#app"], ["Hidden orders", "#safety"], ["Questions", "#questions"]];

/** The end of the way: the letter is finished, and drops into the letterbox. The letterbox is the footer. */
export function End({ signedIn, children }: { signedIn: boolean; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (wantsCalm()) return; // the letter just looks out of the letterbox
    return followScroll(box.current!, (at) => box.current!.style.setProperty("--in", part(at, 0.3, 0.97).toFixed(4)));
  }, []);

  return (
    <div className="end" ref={box}>
      <section className="last-field" data-field="sky">
        <div className="in">{children}</div>
        <div className="mailing" aria-hidden="true">
          <div className="posted">
            <p className="address"><b>Suraksha Motor Insurance</b>Why did my premium go up?</p>
            <svg className="waves" viewBox="0 0 150 60"><path d="M2 10q18-12 36 0t36 0 36 0 36 0M2 30q18-12 36 0t36 0 36 0 36 0M2 50q18-12 36 0t36 0 36 0 36 0" /></svg>
            <div className="postage"><b>pwork</b></div>
          </div>
        </div>
      </section>
      <footer className="letterbox" data-field="night">
        <div className="in">
          <div className="about">
            <p className="name">pwork</p>
            <p>Reads your renewal letter, finds what changed, and writes the email that asks why.</p>
          </div>
          <nav aria-label="On this page">
            <h2>On this page</h2>
            <ul>{HERE.map(([name, to]) => <li key={to}><a href={to}>{name}</a></li>)}</ul>
          </nav>
          <nav aria-label="Your letters">
            <h2>Your letters</h2>
            <ul>
              {signedIn
                ? <li><Link href="/">Open your letters</Link></li>
                : <><li><Link href="/login?new">Create an account</Link></li><li><Link href="/login">Sign in</Link></li></>}
            </ul>
          </nav>
          <nav aria-label="The project">
            <h2>The project</h2>
            <ul>
              <li><a href={CODE}>Code on GitHub</a></li>
              <li><a href={`${CODE}#does-it-work-we-measured-it`}>How we tested it</a></li>
            </ul>
          </nav>
          <div className="fine">
            <p>© 2026 pwork</p>
            <p>The letters and the insurance company on this page are made up. pwork does not belong to any insurer.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
