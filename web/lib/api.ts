// Every call to our Python API, and the shapes it gives back (see app/main.py).

export type Status =
  | "new"
  | "unfinished"
  | "waiting_for_answer"
  | "waiting_for_approval"
  | "approved"
  | "rejected"
  | "nothing_to_do"
  | "blocked";

export type Task = {
  id: number;
  filename: string;
  status: Status;
  step: string | null;
  note: string | null;
  new_document_id: number;
  old_document_id: number | null;
  changes: string[];
  question: { id: string; text: string; options: string[] } | null;
  draft: { subject: string; body: string } | null;
  draft_version: number | null;
};

export type TaskRow = Pick<Task, "id" | "filename" | "status">;

export type Paper = { id: number; filename: string };

async function call<T>(method: string, path: string, body?: object | FormData): Promise<T> {
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && !isForm ? { "content-type": "application/json" } : undefined,
      body: isForm ? body : body && JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new Error("The web app does not answer. Is it still running?");
  }
  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;
  if (!data) throw new Error("The API does not answer. Is it running?"); // our API always sends JSON
  throw new Error(typeof data.detail === "string" ? data.detail : "Please check what you typed.");
}

export function upload(file: File) {
  const form = new FormData();
  form.append("file", file);
  return call<Paper>("POST", "/documents", form);
}

export const listTasks = () => call<TaskRow[]>("GET", "/tasks");
export const getTask = (id: number) => call<Task>("GET", `/tasks/${id}`);
export const startTask = (documentId: number, name: string) =>
  call<Task>("POST", "/tasks", { document_id: documentId, your_name: name || null });
export const continueTask = (id: number) => call<Task>("POST", `/tasks/${id}/continue`);
