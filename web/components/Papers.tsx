"use client";

import { useEffect, useState } from "react";
import { getPaper, redoTask, saveFields, type Paper, type Task } from "@/lib/api";
import { Fields } from "./Fields";
import { PaperView, scrollToPaper } from "./PaperView";

export type Place = { paperId: number; page: number };

type Shown = { task: Task; paper: Paper | undefined; place: Place; onPlace: (place: Place) => void };

/** Both papers of a task, always with the newest facts. */
export function usePapers(task: Task | null, busy: boolean): Record<number, Paper> {
  const [papers, setPapers] = useState<Record<number, Paper>>({});
  const newId = task?.new_document_id;
  const oldId = task?.old_document_id;

  useEffect(() => {
    // Look again whenever the agent stops or moves to another step: the facts may be new.
    for (const id of [newId, oldId]) {
      if (id) getPaper(id).then((paper) => setPapers((all) => ({ ...all, [id]: paper })), () => {});
    }
  }, [newId, oldId, task?.step, task?.status, busy]);
  return papers;
}

/** The paper, with a switch between this year and last year. */
export function Viewer({ task, paper, place, onPlace, busy }: Shown & { busy: boolean }) {
  const { new_document_id: newId, old_document_id: oldId } = task;
  return (
    <>
      {oldId ? (
        <div className="switch tabs" role="group" aria-label="Which paper to show" data-at={place.paperId === newId ? 0 : 1}>
          <button aria-pressed={place.paperId === newId} onClick={() => onPlace({ paperId: newId, page: 1 })}>
            This year&apos;s letter
          </button>
          <button aria-pressed={place.paperId === oldId} onClick={() => onPlace({ paperId: oldId, page: 1 })}>
            Last year&apos;s paper
          </button>
        </div>
      ) : (
        <h2>The letter</h2>
      )}
      {paper && (
        <PaperView
          paper={paper}
          page={place.page}
          reading={busy && place.paperId === newId && ["read", "check_safety"].includes(task.step ?? "read")}
          onPage={(page) => onPlace({ ...place, page })}
        />
      )}
    </>
  );
}

/** The five facts of the paper that is shown. */
export function Facts({
  task,
  paper,
  place,
  onPlace,
  busy,
  act,
}: Shown & { busy: boolean; act: (work: () => Promise<Task>) => Promise<boolean> }) {
  if (!paper || paper.fields.length === 0) return null;
  // After your decision, or after an email went out, the facts cannot change.
  const locked = busy || !!task.sent_at || !["waiting_for_answer", "waiting_for_approval"].includes(task.status);
  return (
    <section>
      <h2>{paper.id === task.new_document_id ? "What this year's letter says" : "What last year's paper says"}</h2>
      <Fields
        // A new key starts the form again with the newest values.
        key={`${paper.id}:${paper.fields.map((field) => `${field.value}${field.please_confirm}`)}`}
        paper={paper}
        locked={locked}
        rewrites={!!task.draft}
        onPage={(page) => {
          onPlace({ ...place, page });
          scrollToPaper();
        }}
        onSave={async (values) => {
          await saveFields(paper.id, values);
          await act(() => redoTask(task.id));
        }}
      />
    </section>
  );
}
