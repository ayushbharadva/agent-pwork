import type { Status } from "@/lib/api";

// The colour has a meaning: "you" = your turn, "run" = the agent works, "good" = done, "bad" = a problem.
const STATUS: Record<Status, [label: string, tone: "you" | "run" | "good" | "bad" | "calm"]> = {
  working: ["Working on it", "run"],
  failed: ["Stopped by an error", "bad"],
  waiting_for_answer: ["Has a question", "you"],
  waiting_for_approval: ["Ready for your approval", "you"],
  waiting_for_reply: ["Sent, waiting for a reply", "run"],
  replied: ["Your insurer replied", "good"],
  closed: ["Closed", "calm"],
  rejected: ["Rejected", "calm"],
  nothing_to_do: ["Nothing to do", "good"],
  blocked: ["Blocked for safety", "bad"],
};

export const needsYou = (status: Status) => STATUS[status][1] === "you" || status === "failed";

export function StatusPill({ status }: { status: Status }) {
  const [label, tone] = STATUS[status];
  return <span className={`pill ${tone}`}>{label}</span>;
}
