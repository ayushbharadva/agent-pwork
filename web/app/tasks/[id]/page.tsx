"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Ask } from "@/components/Ask";
import { Papers, type Place } from "@/components/Papers";
import { Steps } from "@/components/Steps";
import type { Task } from "@/lib/api";
import { useTask } from "@/lib/useTask";

export default function TaskPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { task, error, busy, act, goOn } = useTask(id);
  const [chosen, setChosen] = useState<Place | null>(null);
  // Until you choose a paper yourself, show the one that the question is about.
  const place = chosen ?? { paperId: task?.question?.document_id ?? task?.new_document_id ?? 0, page: 1 };

  useEffect(() => {
    if (busy) window.scrollTo({ top: 0, behavior: "smooth" }); // so you see the steps, and then the result
  }, [busy]);

  async function run(work: () => Promise<Task>) {
    if (await act(work)) setChosen(null); // after an error, stay at the same paper
  }

  return (
    <main>
      <header className="band field">
        <div className="in">
          <h1>{task?.filename ?? (error ? "Something went wrong" : "Loading…")}</h1>
          {task && <Steps task={task} busy={busy} />}
        </div>
      </header>
      {(error || (task && !busy)) && (
        <section className="band now">
          <div className="in">
            {error && (
              <div className="box bad" role="alert">
                <p>{error}</p>
                {task?.status === "unfinished" && <button onClick={goOn}>Try again</button>}
              </div>
            )}
            {task?.question && !busy && <Ask task={task} question={task.question} act={run} />}
            {task?.note && !busy && <div className="box"><h2>{task.note}</h2></div>}
            {task?.draft && !busy && <p className="mail">{task.draft.body}</p>}
          </div>
        </section>
      )}
      {task && <Papers task={task} busy={busy} place={place} onPlace={setChosen} act={run} />}
    </main>
  );
}
