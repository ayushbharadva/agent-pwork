"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { continueTask, getTask, type Task } from "./api";

/** One task, kept fresh. While the worker works we look again and again, so you see each step. */
export function useTask(id: number) {
  const [task, setTask] = useState<Task | null>(null);
  const [error, setError] = useState(""); // your last click was refused
  const [lost, setLost] = useState(""); // we cannot see the task at the moment
  const [slow, setSlow] = useState(false);
  const [sending, setSending] = useState(false);
  const running = useRef(false);
  const loaded = task !== null;
  const working = task?.status === "working";
  const waiting = task?.status === "waiting_for_reply"; // the timer can change it at any moment

  useEffect(() => {
    if (loaded && !working && !waiting) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function look() {
      try {
        const now = await getTask(id);
        if (stopped) return;
        setTask(now);
        setLost("");
      } catch (problem) {
        if (stopped) return;
        setLost((problem as Error).message);
      }
      timer = setTimeout(look, waiting ? 10_000 : 500);
    }
    look();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id, loaded, working, waiting]);

  useEffect(() => {
    setSlow(false);
    if (!working) return;
    const timer = setTimeout(() => setSlow(true), 30_000); // the same step for 30 seconds
    return () => clearTimeout(timer);
  }, [working, task?.step]);

  /** Send one click to the API. It answers at once, and the slow work goes on without us. */
  const act = useCallback(
    async (work: () => Promise<Task>): Promise<boolean> => {
      if (running.current) return false; // a second click does nothing
      running.current = true;
      setSending(true);
      setError("");
      try {
        setTask(await work());
        return true;
      } catch (problem) {
        setError((problem as Error).message);
        const now = await getTask(id).catch(() => null);
        if (now) setTask(now);
        return false;
      } finally {
        running.current = false;
        setSending(false);
      }
    },
    [id],
  );

  const goOn = useCallback(() => act(() => continueTask(id)), [act, id]);
  const late = slow ? "This takes longer than usual. Is the worker running?" : "";

  return {
    task,
    error: error || lost || task?.error || late,
    canRetry: task?.status === "failed" || slow,
    busy: working || sending,
    act,
    goOn,
  };
}
