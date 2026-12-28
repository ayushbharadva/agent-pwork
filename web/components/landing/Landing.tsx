import Link from "next/link";
import type { CSSProperties } from "react";
import { Icon } from "@/components/Icon";
import { End } from "./End";
import { Fields } from "./Fields";
import { Journey } from "./Journey";
import { Screens } from "./Screens";
import { Stamp } from "./Stamp";
import { Torch } from "./Torch";
import { Try } from "./Try";
import { type } from "./type";
import { Voices } from "./Voices";
import "@/app/landing.css";

const CODE = "https://github.com/ayushbharadva/agent-pwork";

const QUESTIONS = [
  ["Does the email really reach my insurer?", "Not yet. For now, every email goes to a test inbox, so you can press every button safely."],
  ["Can I use my own letter?", "Yes, with a free account. But pwork is new, and so far we have tested it only with made-up papers. So please don't upload anything private yet."],
  ["Who can see my papers?", "Only your account can open them. To read a paper, pwork sends it to an AI service."],
  ["Which kinds of insurance does it know?", "Any paper with a premium, a discount and an end date. We tested car, health, home, travel, shop, crop and even pet insurance."],
  ["Is it free?", "Yes. There is a daily limit, so that everybody gets a turn."],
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

      <section id="languages" className="voices" data-field="paper">
        <div className="in">
          <h2>Hear it in the language you think in.</h2>
          <p className="lead">This is the real result, in 11 languages. Tap a line to hear it.</p>
        </div>
        <Voices />
      </section>

      <section id="stamp" className="desk-field" data-field="manila" data-late><Stamp /></section>

      <section id="app" className="app" data-field="paper">
        <div className="in">
          <h2>One letter, one page.</h2>
          <Screens />
        </div>
      </section>

      <section id="safety" className="lab" data-field="uv">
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
          <p className="lead">The other two, pwork marked itself for you to check. We tested it on 40 made-up papers.</p>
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

      <section id="questions" className="asked" data-field="paper">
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

      <End signedIn={signedIn}>
        <h2>Your paperwork, done.</h2>
        <div className="act"><Try /></div>
      </End>
    </main>
  );
}
