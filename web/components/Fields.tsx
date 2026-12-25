"use client";

import { useState, type FormEvent } from "react";
import type { Paper } from "@/lib/api";

export const LABELS: Record<string, string> = {
  insurer: "Insurance company",
  policy_number: "Policy number",
  premium: "Premium in rupees",
  discount_percent: "Discount in percent (0 if there is none)",
  expiry_date: "Policy ends on (year-month-day)",
};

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

  if (paper.fields.length === 0) return <p className="lead">The facts will show up here after reading.</p>;
  return (
    <form onSubmit={save}>
      {paper.fields.map((field) => (
        <div key={field.name} className={field.please_confirm && !locked ? "fact unsure" : "fact"}>
          <label htmlFor={`${paper.id}-${field.name}`}>{LABELS[field.name] ?? field.name}</label>
          <input
            id={`${paper.id}-${field.name}`}
            value={values[field.name]}
            readOnly={locked}
            autoComplete="off"
            onChange={(event) => setValues({ ...values, [field.name]: event.target.value })}
          />
          <p>
            {field.please_confirm && !locked && <b>Please check: {field.please_confirm}. </b>}
            {field.page && (
              <button type="button" className="link" onClick={() => onPage(field.page!)}>
                Page {field.page}
              </button>
            )}
          </p>
        </div>
      ))}
      {toSave.length > 0 && !locked && (
        <>
          <button className="go">{changed.length ? "Save and go on" : "This is right, go on"}</button>
          {error && <p className="error" role="alert">{error}</p>}
          {rewrites && <p className="hint">The email will be written again.</p>}
        </>
      )}
    </form>
  );
}
