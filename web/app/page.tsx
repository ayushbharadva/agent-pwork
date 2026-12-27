"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { needsYou, StatusPill } from "@/components/StatusPill";
import { Upload } from "@/components/Upload";
import { listTasks, startTask, type TaskRow } from "@/lib/api";

const day = (time: string) => new Date(time).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

export default function Home() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [tasks, setTasks] = useState<TaskRow[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setName(localStorage.getItem("name") ?? "");
    listTasks().then(setTasks, (problem: Error) => setError(problem.message));
  }, []);

  const yours = tasks?.filter((task) => needsYou(task.status)) ?? [];
  const others = tasks?.filter((task) => !needsYou(task.status)) ?? [];

  return (
    <main className="in">
      <section className="start">
        <div>
          <h1>Got a renewal letter?</h1>
          <p className="lead">
            The agent compares it with last year&apos;s policy and writes the email to your insurer. Nothing goes out
            without your approval.
          </p>
          <label className="input" htmlFor="name">
            Your name
            <input
              id="name"
              value={name}
              maxLength={100}
              autoComplete="name"
              aria-describedby="name-hint"
              onChange={(event) => {
                setName(event.target.value);
                localStorage.setItem("name", event.target.value);
              }}
            />
          </label>
          <p className="hint" id="name-hint">It goes at the end of the email.</p>
        </div>
        <Upload
          label="Upload the renewal letter"
          onUploaded={async (paper) => {
            const task = await startTask(paper.id, name.trim());
            router.push(`/tasks/${task.id}`);
          }}
        />
      </section>
      {error && <p className="error" role="alert">{error}</p>}
      {yours.length > 0 && <Letters title="Needs you" tasks={yours} />}
      {others.length > 0 && <Letters title={yours.length ? "Other letters" : "Your letters"} tasks={others} />}
      {tasks?.length === 0 && <p className="empty">Your letters will show up here.</p>}
    </main>
  );
}

function Letters({ title, tasks }: { title: string; tasks: TaskRow[] }) {
  return (
    <section className="letters">
      <h2>{title}</h2>
      <ul className="card">
        {tasks.map((task) => (
          <li key={task.id}>
            <Link href={`/tasks/${task.id}`}>
              <Icon name="file" />
              <span className="what">
                <b>{task.insurer ?? task.filename}</b>
                <span>
                  {task.policy_number && <>Policy {task.policy_number} · </>}
                  {day(task.created_at)}
                </span>
              </span>
              <StatusPill status={task.status} />
              <Icon name="next" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
