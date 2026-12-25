"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Upload } from "@/components/Upload";
import { listTasks, startTask, type Status, type TaskRow } from "@/lib/api";

const STATUS: Record<Status, string> = {
  working: "Working on it",
  failed: "Stopped by an error",
  waiting_for_answer: "Has a question for you",
  waiting_for_approval: "Waiting for your approval",
  waiting_for_reply: "Sent, waiting for a reply",
  replied: "Your insurer replied",
  closed: "Closed",
  rejected: "Rejected",
  nothing_to_do: "Nothing to do",
  blocked: "Blocked",
};

export default function Home() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [tasks, setTasks] = useState<TaskRow[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setName(localStorage.getItem("name") ?? "");
    listTasks().then(setTasks, (problem: Error) => setError(problem.message));
  }, []);

  return (
    <main>
      <header className="band field">
        <div className="in start">
          <div>
            <h1>Got a renewal letter?</h1>
            <p className="lead">
              The agent compares it with last year&apos;s policy and writes the email to your insurer. Nothing goes out
              without your approval.
            </p>
            <label className="input" htmlFor="name">
              Your name, for the end of the email
              <input
                id="name"
                value={name}
                maxLength={100}
                autoComplete="name"
                onChange={(event) => {
                  setName(event.target.value);
                  localStorage.setItem("name", event.target.value);
                }}
              />
            </label>
          </div>
          <Upload
            label="Upload the renewal letter"
            onUploaded={async (paper) => {
              const task = await startTask(paper.id, name.trim());
              router.push(`/tasks/${task.id}`);
            }}
          />
        </div>
      </header>
      <section className="band">
        <div className="in">
          <h2>Your letters</h2>
          {error && <p className="error" role="alert">{error}</p>}
          {tasks?.length === 0 && <p className="lead">No letters yet. Your first one will show up here.</p>}
          <ul className="letters">
            {tasks?.map((task) => (
              <li key={task.id}>
                <Link href={`/tasks/${task.id}`}>
                  <b>{task.filename}</b>
                  <span className={task.status}>{STATUS[task.status]}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </main>
  );
}
