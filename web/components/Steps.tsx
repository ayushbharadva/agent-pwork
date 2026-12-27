import type { Task } from "@/lib/api";

const STEPS = [
  { name: "read", label: "Read", now: "Reading the paper" },
  { name: "check_safety", label: "Check", now: "Looking for hidden orders to an AI" },
  { name: "search", label: "Find", now: "Finding last year's paper" },
  { name: "plan", label: "Compare", now: "Comparing the two papers" },
  { name: "prepare", label: "Write", now: "Writing the email" },
  { name: "approval", label: "You decide", now: "Saving your decision" },
  { name: "send", label: "Send", now: "Sending the email" },
  { name: "check_reply", label: "Follow up", now: "Looking for a reply" },
];

/** Where the agent is. The API tells us the name of the step that runs now. */
export function Steps({ task, busy }: { task: Task; busy: boolean }) {
  const at = position(task);
  const ended = ["replied", "closed", "rejected", "nothing_to_do", "blocked"].includes(task.status);
  return (
    <>
      <ol className="steps">
        {STEPS.map((step, index) => {
          const state = index < at || (ended && index === at) ? "done" : index === at ? "now" : "later";
          return (
            <li key={step.name} className={state} aria-current={state === "now" ? "step" : undefined}>
              <span>{step.label}</span>
            </li>
          );
        })}
      </ol>
      <p className="where">
        Step {at + 1} of {STEPS.length}: {STEPS[at].label}
      </p>
      <p className="working" role="status">
        {busy ? `${STEPS[at].now}…` : ""}
      </p>
    </>
  );
}

function position(task: Task): number {
  if (task.status === "blocked") return 1;
  if (task.status === "nothing_to_do" || task.step === "ask_you") return 3;
  if (task.status === "rejected" || task.step === "save_decision") return 5;
  if (task.step === "set_reminder") return 6;
  if (["waiting_for_reply", "replied", "closed"].includes(task.status)) return 7;
  return Math.max(
    0,
    STEPS.findIndex((step) => step.name === task.step),
  );
}
