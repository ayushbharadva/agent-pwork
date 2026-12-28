"use client";

import { useState, type FormEvent } from "react";
import { Icon } from "@/components/Icon";
import { register, signIn } from "@/lib/api";

/** One form for both: sign in, or make an account. */
export function LoginForm({ startNew }: { startNew: boolean }) {
  const [isNew, setIsNew] = useState(startNew);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setSending(true);
    setError("");
    try {
      await (isNew ? register : signIn)(String(form.get("email")).trim(), String(form.get("password")));
      window.location.assign("/"); // a full load, so nothing of another person stays on the page
    } catch (problem) {
      setError((problem as Error).message);
      setSending(false);
    }
  }

  return (
    <main className="entry">
      <section className="example" aria-label="An example">
        <div className="pair">
          <div className="letter">
            <span>Last year</span>
            <b>₹7,800</b>
            <i>20% discount</i>
          </div>
          <div className="letter new">
            <span>This year</span>
            <b>₹9,200</b>
            <i>Discount: not applied</i>
          </div>
          <div className="written">
            <em>
              <Icon name="check" />
            </em>
            <span>
              <b>Email written</b>
              Waiting for your approval
            </span>
          </div>
        </div>
        <p className="big">The premium went up by ₹1,400, and the discount is gone.</p>
        <p>
          The agent reads both letters, shows what changed, and writes the email to your insurer. You approve every word
          before it goes out.
        </p>
      </section>
      <form className="login" onSubmit={send}>
        <h1>{isNew ? "Create your account" : "Sign in to pwork"}</h1>
        <p className="lead">Your paperwork, done. Only you can see your papers.</p>
        <label htmlFor="email">Email</label>
        <input id="email" name="email" type="email" required maxLength={254} autoComplete="username" aria-describedby={isNew ? "no-mail" : undefined} />
        {isNew && <p className="hint" id="no-mail">We never send anything to it.</p>}
        <label htmlFor="password">Password</label>
        <input
          id="password"
          name="password"
          type="password"
          required
          minLength={isNew ? 10 : undefined}
          maxLength={128}
          autoComplete={isNew ? "new-password" : "current-password"}
          aria-describedby={isNew ? "rule" : undefined}
        />
        {isNew && <p className="hint" id="rule">At least 10 letters. A few words together are easy to remember.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="go wide" disabled={sending}>{isNew ? "Create account" : "Sign in"}</button>
        <p className="hint">
          {isNew ? "Already have an account? " : "New here? "}
          <button type="button" className="link" onClick={() => (setIsNew(!isNew), setError(""))}>
            {isNew ? "Sign in" : "Create an account"}
          </button>
        </p>
      </form>
    </main>
  );
}
