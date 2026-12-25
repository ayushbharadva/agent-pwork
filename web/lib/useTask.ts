"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { continueTask, getTask, type Task } from "./api";

/** One task, kept fresh. While the agent works we look at it again and again, so you see each step. */
export function useTask(id: number) {
  const [task, setTask] = useState<Task | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const running = useRef(false);

  const act = useCallback(
    async (work: () => Promise<Task>): Promise<boolean> => {
      if (running.current) return false; // a second click does nothing
      running.current = true;
      setBusy(true);
      setError("");
      const timer = setInterval(async () => {
        const now = await getTask(id).catch(() => null);
        if (now && running.current) setTask(now);
      }, 500);
      try {
        const done = await work();
        running.current = false;
        setTask(done);
        return true;
      } catch (problem) {
        running.current = false;
        setError((problem as Error).message);
        const now = await getTask(id).catch(() => null);
        if (now) setTask(now);
        return false;
      } finally {
        clearInterval(timer);
        setBusy(false);
      }
    },
    [id],
  );

  const goOn = useCallback(() => act(() => continueTask(id)), [act, id]);

  useEffect(() => {
    // Opening the page starts a new task. It also picks up a task that a restart left unfinished.
    getTask(id).then(
      (now) => {
        setTask(now);
        if (now.status === "new" || now.status === "unfinished") goOn();
      },
      (problem: Error) => setError(problem.message),
    );
  }, [id, goOn]);

  return { task, error, busy, act, goOn };
}
