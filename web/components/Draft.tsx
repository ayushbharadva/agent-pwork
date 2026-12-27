"use client";

import { useState, type FormEvent } from "react";
import { changeDraft, decideTask, type Email, type Status, type Task } from "@/lib/api";

// What happened to this email, for every status after your decision.
const ENDS: Partial<Record<Status, "sent" | "rejected">> = {
  waiting_for_reply: "sent",
  replied: "sent",
  rejected: "rejected",
  closed: "rejected", // a rejected reminder
};

type Props = {
  task: Task;
  draft: Email;
  version: number;
  busy: boolean;
  act: (work: () => Promise<Task>) => Promise<boolean>;
};

const day = (time: string) => new Date(time).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

// On the public server nobody may look into the test inbox: it has the emails of all people.
const atHome = typeof window !== "undefined" && ["127.0.0.1", "localhost"].includes(window.location.hostname);

/** The email, and your decision about it. You always decide about the exact version on the screen. */
export function Draft({ task, draft, version, busy, act }: Props) {
  const waiting = task.status === "waiting_for_approval";
  const end = busy ? undefined : ENDS[task.status];
  const [mode, setMode] = useState<"look" | "edit" | "reject">("look");
  const [email, setEmail] = useState(draft);

  const decide = (decision: "approved" | "rejected") => act(() => decideTask(task.id, version, decision));
  const change = (part: Partial<Email>) => setEmail({ ...email, ...part });

  async function save(event: FormEvent) {
    event.preventDefault();
    // After an error your text stays here, so you can try again.
    if (await act(() => changeDraft(task.id, version, email))) setMode("look");
  }

  if (mode === "edit" && waiting) {
    return (
      <form className="draft" onSubmit={save}>
        <h2>Change the email</h2>
        <div className="card edit">
          <label htmlFor="to">To</label>
          <input id="to" type="email" value={email.to} required onChange={(event) => change({ to: event.target.value })} />
          <label htmlFor="subject">Subject</label>
          <input id="subject" value={email.subject} required onChange={(event) => change({ subject: event.target.value })} />
          <label htmlFor="body">Text</label>
          <textarea id="body" rows={14} value={email.body} required onChange={(event) => change({ body: event.target.value })} />
          <div className="row">
            <button className="go" disabled={busy}>Save as version {version + 1}</button>
            <button type="button" disabled={busy} onClick={() => setMode("look")}>Cancel</button>
          </div>
          <p className="hint">Saving does not send it. You decide about the new version next.</p>
        </div>
      </form>
    );
  }
  return (
    <section className="draft">
      <h2>
        The email <span className="version">version {version}</span>
      </h2>
      <div className="card">
        <dl>
          <dt>To</dt>
          <dd>{draft.to || "No address yet"}</dd>
          <dt>Subject</dt>
          <dd>{draft.subject}</dd>
          {end && <dd className={`pill ${end === "sent" ? "good" : "calm"}`}>{end === "sent" ? "Sent" : "Rejected"}</dd>}
        </dl>
        <p className="mail">{draft.body}</p>
        {waiting && mode === "look" && (
          <div className="foot">
            <div className="row">
              <button className="go" disabled={busy || !draft.to} onClick={() => decide("approved")}>
                Approve and send version {version}
              </button>
              <button
                disabled={busy}
                onClick={() => {
                  setEmail(draft);
                  setMode("edit");
                }}
              >
                Change the email
              </button>
              <button className="quiet" disabled={busy} onClick={() => setMode("reject")}>Reject</button>
            </div>
            <p className="hint">
              {task.sent_at && `No reply came to your email of ${day(task.sent_at)}, so I wrote a reminder. `}
              {draft.to
                ? "The address comes from the letter. Check that it is really your insurer."
                : "The letter has no clear email address. Add it with “Change the email”."}
            </p>
          </div>
        )}
        {waiting && mode === "reject" && (
          <div className="foot">
            <p>Reject this email? The task ends here, and you cannot undo it.</p>
            <div className="row">
              <button className="stop" disabled={busy} onClick={() => decide("rejected")}>Yes, reject it</button>
              <button disabled={busy} onClick={() => setMode("look")}>No, go back</button>
            </div>
          </div>
        )}
        {task.status === "waiting_for_reply" && task.sent_at && task.follow_up_at && !busy && (
          <p className="foot">
            Sent on {day(task.sent_at)}. If there is no reply by {day(task.follow_up_at)}, I will write a reminder and ask
            you again.
          </p>
        )}
      </div>
      {(waiting || end === "sent") && (
        <p className="hint">
          For now, every email goes to a{" "}
          {atHome ? <a href="http://127.0.0.1:8025" target="_blank" rel="noreferrer">test inbox</a> : "test inbox"}. Your
          insurer gets nothing.
        </p>
      )}
    </section>
  );
}
