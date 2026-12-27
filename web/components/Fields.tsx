"use client";

import { useState, type FormEvent } from "react";
import type { Paper } from "@/lib/api";

export const LABELS: Record<string, string> = {
  insurer: "Insurance company",
  policy_number: "Policy number",
  premium: "Premium in rupees",
  discount_percent: "Discount in percent",
  expiry_date: "Policy ends on",
};
const HINTS: Record<string, string> = { discount_percent: "0 if there is none", expiry_date: "Year-month-day" };

type Props = {
  paper: Paper;
  locked: boolean; // after your decision, nothing can change
  rewrites: boolean; // an email exists already, and it would be written again
  onPage: (page: number) => void;
  onSave: (values: Record<string, string>) => Promise<void>; // fails when a value is not possible
};

/** The five facts. The ones we are not sure about are marked, and you can correct every one. */
export function Fields({ paper, locked, rewrites, onPage, onSave }: Props) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(paper.fields.map((field) => [field.name, field.value ?? ""])),
  );
  const [error, setError] = useState("");
  const unsure = paper.fields.filter((field) => field.please_confirm);
  const changed = paper.fields.filter((field) => values[field.name] !== (field.value ?? ""));
  // Saving means "I checked these": the ones you changed, and the ones we asked about.
  const toSave = [...new Set([...unsure, ...changed])];

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await onSave(Object.fromEntries(toSave.map((field) => [field.name, values[field.name]])));
    } catch (problem) {
      // The API says "Not a valid value: premium". Show the label that you see on the screen.
      setError((problem as Error).message.replace(/\b[a-z_]+\b/g, (word) => LABELS[word] ?? word));
    }
  }

  return (
    <form className="card facts" onSubmit={save}>
      {paper.fields.map((field) => (
        <div key={field.name} className={field.please_confirm && !locked ? "fact unsure" : "fact"}>
          <label htmlFor={`${paper.id}-${field.name}`}>
            {LABELS[field.name] ?? field.name}
            {HINTS[field.name] && !locked && <small>{HINTS[field.name]}</small>}
          </label>
          <input
            id={`${paper.id}-${field.name}`}
            value={values[field.name]}
            readOnly={locked}
            autoComplete="off"
            onChange={(event) => setValues({ ...values, [field.name]: event.target.value })}
          />
          {field.page && (
            <button type="button" className="link" onClick={() => onPage(field.page!)}>
              Page {field.page}
            </button>
          )}
          {field.please_confirm && !locked && <p>Please check: {field.please_confirm}.</p>}
        </div>
      ))}
      {toSave.length > 0 && !locked && (
        <div className="foot">
          {error && <p className="error" role="alert">{error}</p>}
          <button className="go">{changed.length ? "Save and go on" : "This is right, go on"}</button>
          {rewrites && <p className="hint">The email will be written again.</p>}
        </div>
      )}
    </form>
  );
}
