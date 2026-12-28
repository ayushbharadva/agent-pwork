"use client";

import { useEffect, useState } from "react";
import { answerTask, getPaper, type Question, type Task } from "@/lib/api";
import { Upload } from "./Upload";

type Props = { task: Task; question: Question; act: (work: () => Promise<Task>) => Promise<boolean> };

/** The agent's question, with the fastest way to answer it. */
export function Ask({ task, question, act }: Props) {
  const [names, setNames] = useState<Record<string, string>>({});
  const isPaper = question.id === "old_paper";
  const answer = (text: string) => act(() => answerTask(task.id, question.id, text));

  useEffect(() => {
    if (!isPaper) return;
    for (const id of question.options) {
      getPaper(Number(id)).then((paper) => setNames((all) => ({ ...all, [id]: paper.filename })), () => {});
    }
  }, [isPaper, question]);

  if (question.field) {
    return (
      <div className="note you">
        <h2>Please check the marked facts</h2>
        <p>I am not sure about them. Compare them with the paper, and correct them if they are wrong.</p>
      </div>
    );
  }
  return (
    <div className="note you">
      <h2>{question.text}</h2>
      {question.options.length > 0 && (
        <div className="row">
          {question.options.map((option) => (
            <button key={option} onClick={() => answer(option)}>
              {isPaper ? `${names[option] ?? "Paper"} (number ${option})` : option === "yes" ? "Yes" : option === "no" ? "No" : option}
            </button>
          ))}
        </div>
      )}
      {isPaper && (
        <Upload
          small
          label="Upload last year's paper"
          sample={task.filename === "motor_new.pdf" ? { file: "motor_old.pdf", text: "Use the made-up one" } : undefined}
          onUploaded={(paper) => answer(String(paper.id))}
        />
      )}
    </div>
  );
}
