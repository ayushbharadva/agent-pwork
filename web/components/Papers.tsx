"use client";

import { useEffect, useState } from "react";
import { getPaper, redoTask, saveFields, type Paper, type Task } from "@/lib/api";
import { Fields } from "./Fields";
import { PaperView, scrollToPaper } from "./PaperView";

export type Place = { paperId: number; page: number };

type Props = {
  task: Task;
  busy: boolean;
  place: Place;
  onPlace: (place: Place) => void;
  act: (work: () => Promise<Task>) => Promise<boolean>;
};

/** Both papers, each beside its facts. */
export function Papers({ task, busy, place, onPlace, act }: Props) {
  const [papers, setPapers] = useState<Record<number, Paper>>({});
  const { new_document_id: newId, old_document_id: oldId } = task;

  useEffect(() => {
    // Look again whenever the agent stops or moves to another step: the facts may be new.
    for (const id of oldId ? [newId, oldId] : [newId]) {
      getPaper(id).then((paper) => setPapers((all) => ({ ...all, [id]: paper })), () => {});
    }
  }, [newId, oldId, task.step, task.status, busy]);

  const paper = papers[place.paperId];
  // After your decision, or after an email went out, the facts cannot change.
  const locked = busy || !!task.sent_at || !["waiting_for_answer", "waiting_for_approval"].includes(task.status);
  return (
    <section className="band">
      <div className="in">
        <div className="tabs" role="group" aria-label="Which paper to show">
          <button aria-pressed={place.paperId === newId} onClick={() => onPlace({ paperId: newId, page: 1 })}>
            This year&apos;s letter
          </button>
          {oldId && (
            <button aria-pressed={place.paperId === oldId} onClick={() => onPlace({ paperId: oldId, page: 1 })}>
              Last year&apos;s paper
            </button>
          )}
        </div>
        {paper && (
          <div className="side">
            <PaperView paper={paper} page={place.page} onPage={(page) => onPlace({ ...place, page })} />
            <div>
              <h2>What I read in {paper.filename}</h2>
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
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
