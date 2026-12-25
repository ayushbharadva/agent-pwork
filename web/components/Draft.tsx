"use client";

import type { Task } from "@/lib/api";

type Props = { draft: NonNullable<Task["draft"]>; version: number | null };

/** The email to the insurer. */
export function Draft({ draft, version }: Props) {
  return (
    <div className="draft">
      <h2>The email, version {version}</h2>
      <div className="mail">
        <p className="subject">Subject: {draft.subject}</p>
        <p>{draft.body}</p>
      </div>
    </div>
  );
}
