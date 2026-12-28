"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { Icon } from "@/components/Icon";
import { needsYou, StatusPill } from "@/components/StatusPill";
import { Upload } from "@/components/Upload";
import { listTasks, startTask, type TaskRow } from "@/lib/api";

const day = (time: string) => new Date(time).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

/** Your letters, and the place for a new one. */
export function Home() {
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
        <div className="intro">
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
          <p className="promise">
            <Icon name="shield" /> Only you can see your papers. <Link href="/about">How it works</Link>
          </p>
        </div>
        <Upload
          label="Upload the renewal letter"
          sample={{ file: "motor_new.pdf", text: "No letter? Try a made-up one" }}
          onUploaded={async (paper) => {
            const task = await startTask(paper.id, name.trim());
            router.push(`/tasks/${task.id}`);
          }}
        />
      </section>
      {error && <p className="error" role="alert">{error}</p>}
      {yours.length > 0 && <Letters title="Needs you" tasks={yours} />}
      {others.length > 0 && <Letters title={yours.length ? "Other letters" : "Your letters"} tasks={others} />}
      {tasks?.length === 0 && (
        <ol className="how">
          <li><b>You upload the letter</b>A PDF or a photo is fine.</li>
          <li><b>The agent compares</b>It reads both papers and shows what changed.</li>
          <li><b>You approve the email</b>Only then does it go out.</li>
        </ol>
      )}
    </main>
  );
}

function Letters({ title, tasks }: { title: string; tasks: TaskRow[] }) {
  return (
    <section className="letters">
      <h2>
        {title} <span className="count">{tasks.length}</span>
      </h2>
      <ul className="card">
        {tasks.map((task) => (
          <li key={task.id}>
            <Link href={`/tasks/${task.id}`}>
              <Avatar name={task.insurer ?? task.filename} />
              <span className="what">
                <b>{task.insurer ?? task.filename}</b>
                <span>
                  {task.policy_number && <>Policy {task.policy_number} · </>}
                  {day(task.created_at)}
                </span>
              </span>
              {task.new_premium && (
                <span className="price">
                  <s>{task.old_premium}</s> <Icon name="to" /> <b>{task.new_premium}</b>
                </span>
              )}
              <StatusPill status={task.status} />
              <Icon name="next" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
