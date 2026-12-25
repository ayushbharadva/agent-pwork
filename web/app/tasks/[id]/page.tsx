"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Ask } from "@/components/Ask";
import { Changes } from "@/components/Changes";
import { Draft } from "@/components/Draft";
import { Papers, type Place } from "@/components/Papers";
import { scrollToPaper } from "@/components/PaperView";
import { Steps } from "@/components/Steps";
import type { Proof, Task } from "@/lib/api";
import { useTask } from "@/lib/useTask";

export default function TaskPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { task, error, canRetry, busy, act, goOn } = useTask(id);
  const [chosen, setChosen] = useState<Place | null>(null);
  // Until you choose a paper yourself, show the one that the question is about.
  const place = chosen ?? { paperId: task?.question?.document_id ?? task?.new_document_id ?? 0, page: 1 };

  useEffect(() => {
    if (busy) window.scrollTo({ top: 0, behavior: "smooth" }); // so you see the steps, and then the result
  }, [busy]);

  async function run(work: () => Promise<Task>) {
    const done = await act(work);
    if (done) setChosen(null); // after an error, stay at the same paper
    return done;
  }

  function showSource(proof: Proof) {
    setChosen({ paperId: proof.document_id, page: proof.page ?? 1 });
    scrollToPaper();
  }

  return (
    <main>
      <header className="band field">
        <div className="in">
          <h1>{task?.filename ?? (error ? "Something went wrong" : "Loading…")}</h1>
          {task && <Steps task={task} busy={busy} />}
        </div>
      </header>
      {(error || (task && (!busy || task.changes.length > 0))) && (
        <section className="band work">
          <div className="in">
            {error && (
              <div className="box bad" role="alert">
                <p>{error}</p>
                {canRetry && <button onClick={goOn}>Try again</button>}
              </div>
            )}
            {task?.question && !busy && <Ask task={task} question={task.question} act={run} />}
            {task?.reply && !busy && (
              <div className="box">
                <h2>Your insurer replied</h2>
                <p>
                  From {task.reply.sender}: {task.reply.subject}
                </p>
                <p className="mail">{task.reply.text}</p>
              </div>
            )}
            {task?.note && !busy && <div className="box"><h2>{task.note}</h2></div>}
            {task && <Changes changes={task.changes} onShow={showSource} />}
            {task?.draft && (
              <Draft
                key={task.draft_version}
                task={task}
                draft={task.draft}
                version={task.draft_version ?? 1}
                busy={busy}
                act={run}
              />
            )}
          </div>
        </section>
      )}
      {task && <Papers task={task} busy={busy} place={place} onPlace={setChosen} act={run} />}
    </main>
  );
}
