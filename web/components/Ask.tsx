"use client";

import { useEffect, useState } from "react";
import { answerTask, getPaper, type Question, type Task } from "@/lib/api";
import { Upload } from "./Upload";

type Props = { task: Task; question: Question; act: (work: () => Promise<Task>) => Promise<void> };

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
      <div className="box ask">
        <h2>I am not sure about one or more facts</h2>
        <p>Compare the marked ones with the paper below. Correct them if they are wrong.</p>
      </div>
    );
  }
  return (
    <div className="box ask">
      <h2>{isPaper && question.options.length ? "Which one is last year's paper?" : question.text}</h2>
      {question.options.map((option) => (
        <button key={option} onClick={() => answer(option)}>
          {isPaper ? `${names[option] ?? "Paper"} (number ${option})` : option === "yes" ? "Yes" : option === "no" ? "No" : option}
        </button>
      ))}
      {isPaper && (
        <Upload label="Upload last year's paper" onUploaded={(paper) => answer(String(paper.id))} />
      )}
    </div>
  );
}
