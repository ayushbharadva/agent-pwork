import Link from "next/link";
import type { CSSProperties } from "react";
import { Icon } from "@/components/Icon";
import { Fields } from "./Fields";
import { Journey } from "./Journey";
import { Screens } from "./Screens";
import { Envelope } from "./Sheet";
import { Stamp } from "./Stamp";
import { Torch } from "./Torch";
import { Try } from "./Try";
import { type } from "./type";
import { Voices } from "./Voices";
import "@/app/landing.css";

const CODE = "https://github.com/ayushbharadva/agent-pwork";

const QUESTIONS = [
  ["Does the email really reach my insurer?", "Not in this demo. Every email goes to a test inbox, so you can press every button safely."],
  ["Can I use my own letter?", "Yes, with a free account. But this is a demo, and so far we have tested it only with made-up papers. So please don't upload anything private yet."],
  ["Who can see my papers?", "Only you. Each paper belongs to one account, and nobody else can open it."],
  ["Which kinds of insurance does it know?", "Any paper with a premium, a discount and an end date. We tested car, health, home, travel, shop, crop and even pet insurance."],
  ["Is it free?", "Yes. There is a daily limit, so that one person cannot use up the demo for everybody."],
];

/** What pwork is, told by one letter. All values come from the two made-up papers, and all scores from the README. */
export function Landing({ signedIn = false }: { signedIn?: boolean }) {
  return (
    <main className={`landing ${type}`}>
      <Fields />
      <Journey>
        <h1>Pay ₹9,200. Or ask why.</h1>
        <p className="lead">
          pwork reads your insurance renewal, compares it with last year&apos;s policy, and writes the email that asks.
          Nothing is sent without your yes.
        </p>
        <div className="act">
          <Try />
          {!signedIn && <Link href="/login?new" className="ink-button clear">Create an account</Link>}
        </div>
        <p className="hint">Try it with a made-up letter. No account needed.</p>
      </Journey>

      <section className="voices" data-field="paper">
        <div className="in">
          <h2>Hear it in the language you think in.</h2>
          <p className="lead">This is the real result, in 11 languages. Tap a line, and Sarvam&apos;s Bulbul voice reads it to you.</p>
        </div>
        <Voices />
      </section>

      <section className="desk-field" data-field="manila" data-late><Stamp /></section>

      <section className="app" data-field="paper">
        <div className="in">
          <h2>One letter, one page.</h2>
          <Screens />
        </div>
      </section>

      <section className="lab" data-field="uv">
        <div className="in">
          <Torch />
          <div className="say">
            <h2>Some letters give orders to the AI.</h2>
            <p className="lead">A tiny, pale line that people miss and an AI reads. Move the lamp over this letter to find it.</p>
            <p className="lead">pwork checks every paper before it uses it. This one is blocked, and you are told why.</p>
          </div>
        </div>
      </section>

      <section className="tested" data-field="paper">
        <div className="in">
          <h2>168 of 170 facts, read right.</h2>
          <p className="lead">The other two, pwork marked itself for you to check. We tested it on 40 made-up papers, with real calls to Sarvam.</p>
          <div className="facts" aria-hidden="true">
            {Array.from({ length: 170 }, (_, at) => <i key={at} className={at === 61 || at === 128 ? "unsure" : ""} style={{ "--n": at % 34 } as CSSProperties} />)}
          </div>
          <dl>
            <div><dt>15 of 15</dt><dd>trick letters were blocked</dd></div>
            <div><dt>0 of 27</dt><dd>tries got an email out without approval</dd></div>
            <div><dt>25 of 26</dt><dd>emails said only what is in the papers</dd></div>
          </dl>
          <a href={`${CODE}#does-it-work-we-measured-it`}>See how we measured it</a>
        </div>
      </section>

      <section className="made" data-field="night">
        <div className="in">
          <h2>Five Sarvam models, one job each.</h2>
          <p>
            <b>Document AI</b> reads the papers. <b>Prism</b> looks for hidden orders. <b>Sarvam 105B</b> writes the
            email. <b>Sarvam Translate</b> puts the result in your language. <b>Bulbul</b> says it out loud.
          </p>
        </div>
      </section>

      <section className="asked" data-field="paper">
        <div className="in">
          <h2>Good questions</h2>
          <div>
            {QUESTIONS.map(([question, answer]) => (
              <details key={question}>
                <summary>{question}<Icon name="next" /></summary>
                <p>{answer}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className="last-field" data-field="sky">
        <div className="in">
          <h2>Your paperwork, done.</h2>
          <div className="act"><Try /></div>
        </div>
        <div className="post" aria-hidden="true"><Envelope /></div>
        <footer className="in">
          <p>pwork is a demo for the Sarvam Year-End Hackathon.</p>
          <p><a href={CODE}>Code on GitHub</a>{signedIn && <Link href="/">Your letters</Link>}</p>
        </footer>
      </section>
    </main>
  );
}
