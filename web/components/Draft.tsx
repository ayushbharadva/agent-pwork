"use client";

import { useState, type FormEvent } from "react";
import { changeDraft, decideTask, type Task } from "@/lib/api";

type Props = {
  task: Task;
  draft: NonNullable<Task["draft"]>;
  version: number;
  busy: boolean;
  act: (work: () => Promise<Task>) => Promise<boolean>;
};

/** The email, and your decision about it. You always decide about the exact version on the screen. */
export function Draft({ task, draft, version, busy, act }: Props) {
  const [mode, setMode] = useState<"look" | "edit" | "reject">("look");
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [copied, setCopied] = useState("");
  const waiting = task.status === "waiting_for_approval";

  const decide = (decision: "approved" | "rejected") => act(() => decideTask(task.id, version, decision));

  async function save(event: FormEvent) {
    event.preventDefault();
    // After an error your text stays here, so you can try again.
    if (await act(() => changeDraft(task.id, version, subject, body))) setMode("look");
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`);
      setCopied("Copied.");
    } catch {
      setCopied("Your browser did not allow it. Please select the text yourself.");
    }
  }

  if (mode === "edit" && waiting) {
    return (
      <form className="draft" onSubmit={save}>
        <h2>Change the email</h2>
        <label htmlFor="subject">Subject</label>
        <input id="subject" value={subject} required onChange={(event) => setSubject(event.target.value)} />
        <label htmlFor="body">Text</label>
        <textarea id="body" rows={14} value={body} required onChange={(event) => setBody(event.target.value)} />
        <div className="row">
          <button className="go" disabled={busy}>Save as version {version + 1}</button>
          <button type="button" disabled={busy} onClick={() => setMode("look")}>Cancel</button>
        </div>
        <p className="hint">Saving does not approve it. You decide about the new version next.</p>
      </form>
    );
  }
  return (
    <div className="draft">
      <h2>The email, version {version}</h2>
      <div className="mail">
        <p className="subject">Subject: {draft.subject}</p>
        <p>{draft.body}</p>
        {!waiting && !busy && <span className={`stamp ${task.status}`}>{task.status}</span>}
      </div>
      {waiting && mode === "look" && (
        <div className="row">
          <button className="go" disabled={busy} onClick={() => decide("approved")}>Approve version {version}</button>
          <button
            disabled={busy}
            onClick={() => {
              setSubject(draft.subject);
              setBody(draft.body);
              setMode("edit");
            }}
          >
            Change the text
          </button>
          <button disabled={busy} onClick={() => setMode("reject")}>Reject</button>
        </div>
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
      {task.status === "approved" && (
        <div className="row">
          <button onClick={copy}>Copy the email</button>
          <p role="status">{copied || "The agent has not sent it: it cannot send emails yet. Copy it and send it yourself."}</p>
        </div>
      )}
    </div>
  );
}
