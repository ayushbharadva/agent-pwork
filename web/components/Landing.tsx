import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";
import { Icon } from "./Icon";
import { LandingVoices } from "./LandingVoices";
import { Try } from "./Try";
import "@/app/landing.css";

const CODE = "https://github.com/ayushbharadva/agent-pwork";

const ROWS = [
  ["Policy number", "MH-4471", "MH-4471"],
  ["Insured value", "₹4,50,000", "₹4,50,000"],
  ["Premium", "₹7,800", "₹9,200"],
  ["No-claim discount", "20%", "Not applied"],
];

const SARVAM = [
  ["Document AI", "reads the papers, also photos"],
  ["Prism", "looks for hidden orders in the text"],
  ["Sarvam 105B", "writes the email"],
  ["Sarvam Translate", "explains the result in 10 Indian languages"],
  ["Bulbul", "reads it aloud"],
];

const QUESTIONS = [
  ["Does the email really reach my insurer?", "Not in this demo. Every email goes to a test inbox, so you can press every button safely."],
  ["Can I use my own letter?", "You can upload one with a free account. But this is a demo, and so far we have tested it only with made-up papers. So please don't upload anything private yet."],
  ["Which kinds of insurance does it know?", "Any paper with a premium, a discount and an end date. We tested car, health, home, travel, shop, crop and even pet insurance."],
  ["Is it free?", "Yes. There is a daily limit, so that one person cannot use up the demo for everybody."],
];

/** What pwork is, shown with real parts of the app. All values come from the two made-up papers. */
export function Landing({ signedIn = false }: { signedIn?: boolean }) {
  return (
    <main className="landing">
      <section className="hero">
        <div className="in">
          <div className="say">
            <h1>See what changed before you renew</h1>
            <p className="lead">
              pwork compares your renewal letter with last year&apos;s policy, shows what got worse, and writes the email
              asking why. Nothing is sent without your yes.
            </p>
            <div className="act">
              <Try />
              {!signedIn && <Link href="/login?new" className="button clear">Create an account</Link>}
            </div>
            <p className="hint">No account, no letter. A real run with two made-up papers.</p>
          </div>
          <Compare />
        </div>
      </section>

      <section className="in story">
        <h2>From the letter to the answer</h2>
        <ol>
          <Stage icon="file" title="It reads both papers" text="A PDF or a photo is fine. When pwork is not sure about a fact, it asks you and does not guess.">
            <div className="card">
              <div className="read"><span>Premium</span><b>₹9,200</b><small>Page 1</small></div>
              <div className="read unsure">
                <span>Discount</span><b>0%</b><small>Page 1</small>
                <p>Sarvam was only 79% sure. Is this right?</p>
              </div>
              <div className="read"><span>Policy ends</span><b>12 Jan 2027</b><small>Page 1</small></div>
            </div>
          </Stage>
          <Stage icon="compare" title="It shows what got worse" text="Plain code does the maths, not AI. In the app, every number takes you to the page where it was read.">
            <div className="card bars">
              <h4>Premium went up by ₹1,400</h4>
              <Bar when="Last year" value="₹7,800" size={7800 / 9200} />
              <Bar when="This year" value="₹9,200" size={1} worse />
              <h4>The 20% discount is missing</h4>
              <Bar when="Last year" value="20%" size={1} />
              <Bar when="This year" value="0%" size={0} worse />
            </div>
          </Stage>
          <Stage icon="sound" title="It tells you in your language" text="Not everybody reads English letters. Choose a language, read it, or press Listen. Your parents can do this too.">
            <LandingVoices />
          </Stage>
          <Stage icon="mail" title="It writes the email, you decide" text="Approve it, change it or reject it. If a single word changes, pwork asks you again.">
            <div className="card">
              <dl>
                <dt>To</dt><dd>help@suraksha-motor.example</dd>
                <dt>Subject</dt><dd>Policy Update</dd>
              </dl>
              <p className="mail">
                {"Dear Suraksha Motor Insurance team,\n\nMy policy MH-4471 had a premium change from ₹7,800 to ₹9,200, which is an increase of ₹1,400 (17.9%). My policy also had a discount change from 20% to not applied. Why did the premium go up? Why did the discount change? If it is a mistake, please correct the premium.\n\nI did not make a claim last year.\n\nRegards,\nR. Mehta"}
              </p>
              <p className="foot"><span className="pill you">Waiting for your approval</span></p>
            </div>
          </Stage>
          <Stage icon="calendar" title="It does not forget" text="No answer after 3 days? pwork writes a reminder. And again, it goes out only after your yes.">
            <ol className="card days">
              <li className="done"><b>Day 1</b>The email is sent, exactly once</li>
              <li><b>Day 4</b>No answer. A reminder is written</li>
              <li className="yours"><b>Day 4</b>Your turn: send it or stop</li>
            </ol>
          </Stage>
        </ol>
      </section>

      <section className="in rules">
        <h2>You stay in control</h2>
        <ul>
          <li><Icon name="check" /><h3>Nothing goes out without you</h3><p>Your approval counts only for the exact text on your screen.</p></li>
          <li><Icon name="compare" /><h3>No invented numbers</h3><p>An email with an amount that is not in your papers is thrown away and written again.</p></li>
          <li><Icon name="shield" /><h3>Tricks are blocked</h3><p>Some papers hide orders for an AI. Every paper is checked first, and a suspicious one is never used.</p></li>
          <li><Icon name="lock" /><h3>Only you see your papers</h3><p>Each paper belongs to one account. Nobody else can open it.</p></li>
        </ul>
      </section>

      <section className="in made">
        <div>
          <h2>Built with Sarvam AI</h2>
          <p>
            Five Indian models, each for the one thing it does well. We measured all parts with 40 made-up papers.{" "}
            <a href={`${CODE}#readme`}>See the results on GitHub</a>
          </p>
        </div>
        <dl>
          {SARVAM.map(([name, job]) => (
            <div key={name}><dt>{name}</dt><dd>{job}</dd></div>
          ))}
        </dl>
      </section>

      <section className="in asked">
        <h2>Good questions</h2>
        <div>
          {QUESTIONS.map(([question, answer]) => (
            <details key={question}>
              <summary>{question}<Icon name="next" /></summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </section>

      <section className="hero last">
        <div className="in">
          <h2>Your paperwork, done</h2>
          <p className="lead">See it with the made-up letter. It takes less than a minute.</p>
          <div className="act"><Try /></div>
        </div>
      </section>

      <footer className="in end">
        <p>pwork is a demo for the Sarvam Year-End Hackathon.</p>
        <p><a href={CODE}>Code on GitHub</a>{signedIn && <Link href="/">Your letters</Link>}</p>
      </footer>
    </main>
  );
}

/** Both papers, line by line. The lines that changed light up across both of them. */
function Compare() {
  return (
    <figure className="compare" aria-label="Last year's policy and the renewal letter, side by side">
      {["Last year", "This year"].map((year, at) => (
        <div key={year} className={at ? "leaf new" : "leaf"}>
          <p className="year">{year}<span>Suraksha Motor Insurance</span></p>
          {ROWS.map(([name, was, is]) => (
            <p key={name} className={was === is ? "line" : "line hit"}>
              <span>{name}</span>
              <b>{at ? is : was}</b>
            </p>
          ))}
        </div>
      ))}
      <figcaption><Icon name="check" /><span><b>Email written</b>Waiting for your approval</span></figcaption>
    </figure>
  );
}

function Stage({ icon, title, text, children }: { icon: Parameters<typeof Icon>[0]["name"]; title: string; text: string; children: ReactNode }) {
  return (
    <li className="stage">
      <i><Icon name={icon} /></i>
      <div className="words"><h3>{title}</h3><p>{text}</p></div>
      <div className="part">{children}</div>
    </li>
  );
}

function Bar({ when, value, size, worse }: { when: string; value: string; size: number; worse?: boolean }) {
  return (
    <p className="bar-line">
      <span>{when}</span>
      <i className={worse ? "meter worse" : "meter"} style={{ "--size": size } as CSSProperties} />
      <b>{value}</b>
    </p>
  );
}
