"use client";

import { useParams } from "next/navigation";
import { Steps } from "@/components/Steps";
import { useTask } from "@/lib/useTask";

export default function TaskPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { task, error, busy, goOn } = useTask(id);

  return (
    <main>
      <header className="band field">
        <div className="in">
          <h1>{task?.filename ?? (error ? "Something went wrong" : "Loading…")}</h1>
          {task && <Steps task={task} busy={busy} />}
        </div>
      </header>
      <section className="band">
        <div className="in">
          {error && (
            <div className="box bad" role="alert">
              <p>{error}</p>
              <button onClick={goOn}>Try again</button>
            </div>
          )}
          {task && !busy && !error && (
            <div className="box">
              {task.question && <h2>{task.question.text}</h2>}
              {task.note && <h2>{task.note}</h2>}
              {task.draft && <p className="mail">{task.draft.body}</p>}
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
