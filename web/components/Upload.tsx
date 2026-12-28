"use client";

import { useId, useState, type DragEvent } from "react";
import { getSample, upload, type Paper } from "@/lib/api";
import { Sheets } from "./Sheets";

type Props = {
  label: string;
  small?: boolean;
  sample?: { file: string; text: string }; // a made-up paper from public/samples, for visitors without a letter
  onUploaded: (paper: Paper) => Promise<unknown>;
};

/** Choose or drop one file. It is uploaded, and the parent decides what happens next. */
export function Upload({ label, small, sample, onUploaded }: Props) {
  const id = useId();
  const [over, setOver] = useState(false);
  const [sending, setSending] = useState("");
  const [error, setError] = useState("");

  async function send(name: string | undefined, get: () => File | Promise<File>) {
    if (!name || sending) return;
    setSending(name);
    setError("");
    try {
      await onUploaded(await upload(await get()));
    } catch (problem) {
      setError((problem as Error).message);
    }
    setSending("");
  }

  const sendFile = (file: File | undefined) => send(file?.name, () => file!);

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    sendFile(event.dataTransfer.files[0]);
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
            sendFile(event.target.files?.[0]);
            event.target.value = ""; // so you can choose the same file again after an error
          }}
        />
      </label>
      {sample && (
        <button className="sample" disabled={!!sending} onClick={() => send(sample.file, () => getSample(sample.file))}>
          {sample.text}
        </button>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
