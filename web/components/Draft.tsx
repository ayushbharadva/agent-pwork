"use client";

import { useState, type FormEvent } from "react";
import { changeDraft, decideTask, type Email, type Task } from "@/lib/api";

type Props = {
  task: Task;
  draft: Email;
  version: number;
  busy: boolean;
  act: (work: () => Promise<Task>) => Promise<boolean>;
};

/** The email, and your decision about it. You always decide about the exact version on the screen. */
export function Draft({ task, draft, version, busy, act }: Props) {
  const waiting = task.status === "waiting_for_approval";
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
      </form>
    );
  }
  return (
    <div className="draft">
      <h2>The email, version {version}</h2>
      <div className="mail">
        <p className="subject">
          To: {draft.to || "?"}
          {"\n"}Subject: {draft.subject}
        </p>
        <p>{draft.body}</p>
        {!waiting && !busy && task.status !== "failed" && <span className={`stamp ${task.status}`}>{task.status}</span>}
      </div>
      {waiting && mode === "look" && (
        <>
          <p className="hint">
            {draft.to
              ? "The address comes from the letter. Check that it is really your insurer."
              : "The letter has no clear email address. Add it with “Change the email”."}
          </p>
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
            <button disabled={busy} onClick={() => setMode("reject")}>Reject</button>
          </div>
        </>
      )}
      {waiting && mode === "reject" && (
        <div className="box bad">
          <p>Reject this email? The task ends here, and you cannot undo it.</p>
          <div className="row">
            <button disabled={busy} onClick={() => decide("rejected")}>Yes, reject it</button>
            <button disabled={busy} onClick={() => setMode("look")}>No, go back</button>
          </div>
        </div>
      )}
      {(waiting || task.status === "sent") && (
        <p className="hint">
          For now, every email goes to a <a href="http://127.0.0.1:8025" target="_blank" rel="noreferrer">test inbox</a> on
          this computer. Your insurer gets nothing.
        </p>
      )}
    </div>
  );
}
