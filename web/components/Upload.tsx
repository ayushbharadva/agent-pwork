"use client";

import { useId, useState, type DragEvent } from "react";
import { upload, type Paper } from "@/lib/api";
import { Sheets } from "./Sheets";

type Props = { label: string; small?: boolean; onUploaded: (paper: Paper) => Promise<unknown> };

/** Choose or drop one file. It is uploaded, and the parent decides what happens next. */
export function Upload({ label, small, onUploaded }: Props) {
  const id = useId();
  const [over, setOver] = useState(false);
  const [sending, setSending] = useState("");
  const [error, setError] = useState("");

  async function send(file: File | undefined) {
    if (!file || sending) return;
    setSending(file.name);
    setError("");
    try {
      await onUploaded(await upload(file));
    } catch (problem) {
      setError((problem as Error).message);
    }
    setSending("");
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    send(event.dataTransfer.files[0]);
  }

  return (
    <div>
      <label
        htmlFor={id}
        className={`drop${small ? " small" : ""}${over ? " over" : ""}${sending ? " sending" : ""}`}
        onDragOver={(event) => (event.preventDefault(), setOver(true))}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        {!small && <Sheets />}
        <b>{sending ? `Uploading ${sending}…` : label}</b>
        <span>Drop the file here, or click to choose it. PDF, JPG or PNG, up to 10 MB.</span>
        <input
          id={id}
          type="file"
          accept=".pdf,.jpg,.jpeg,.png"
          disabled={!!sending}
          onChange={(event) => {
            send(event.target.files?.[0]);
            event.target.value = ""; // so you can choose the same file again after an error
          }}
        />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
