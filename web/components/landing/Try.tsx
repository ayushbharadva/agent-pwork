"use client";

import { useState } from "react";
import { beGuest, getMe, getSample, startTask, upload } from "@/lib/api";

/** Starts a real run with the made-up letter. Without an account, you become a guest first. */
export function Try() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function start() {
    setBusy(true);
    setError("");
    try {
      if (!(await getMe().catch(() => null))) await beGuest();
      const paper = await upload(await getSample("motor_new.pdf"));
      const task = await startTask(paper.id, "R. Mehta"); // the name in the made-up letter
      window.location.assign(`/tasks/${task.id}`); // a full load, so the header knows you
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <button className="ink-button" disabled={busy} onClick={start}>{busy ? "Opening the letter…" : "Try it now"}</button>
      {error && <p className="error" role="alert">{error}</p>}
    </>
  );
}
