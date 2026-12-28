// Every call to our Python API, and the shapes it gives back (see app/main.py).

export type Status =
  | "working"
  | "failed"
  | "waiting_for_answer"
  | "waiting_for_approval"
  | "waiting_for_reply"
  | "replied"
  | "closed"
  | "rejected"
  | "nothing_to_do"
  | "blocked";

export type Task = {
  id: number;
  filename: string;
  insurer: string | null; // empty until the letter is read
  policy_number: string | null;
  status: Status;
  step: string | null;
  error: string | null;
  note: string | null;
  new_document_id: number;
  old_document_id: number | null;
  changes: Change[];
  question: Question | null;
  draft: Email | null;
  draft_version: number | null;
  sent_at: string | null; // the newest email that went out
  follow_up_at: string | null; // when the agent looks for a reply
  reply: { sender: string; subject: string; text: string } | null;
};

export type Email = { to: string; subject: string; body: string }; // "to" is empty when the letter has no clear address

export type Question = {
  id: string;
  text: string;
  options: string[];
  document_id: number | null;
  field: string | null;
};

export type Proof = { document_id: number; filename: string; page: number | null; value: string };

export type Change = { field: string; text: string; old: Proof; new: Proof };

export type TaskRow = Pick<Task, "id" | "filename" | "insurer" | "policy_number" | "status"> & {
  old_premium: string | null; // both are empty when the premium did not change
  new_premium: string | null;
  created_at: string;
};

export type Field = {
  name: string;
  value: string | null;
  page: number | null;
  please_confirm: string | null; // why you should check it. Empty when the field is fine
};

export type Paper = {
  id: number;
  filename: string;
  status: "uploaded" | "read";
  pages: number;
  safe: boolean | null;
  fields: Field[];
};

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
  if (response.status === 401 && path !== "/me" && window.location.pathname !== "/login") window.location.assign("/login");
  if (!data) throw new Error("The API does not answer. Is it running?"); // our API always sends JSON
  throw new Error(typeof data.detail === "string" ? data.detail : "Please check what you typed.");
}

export type Me = { email: string | null }; // no email: a guest
export const getMe = () => call<Me>("GET", "/me");
export const beGuest = () => call<Me>("POST", "/guest");
export const signIn = (email: string, password: string) => call("POST", "/login", { email, password });
export const register = (email: string, password: string) => call("POST", "/register", { email, password });
export const signOut = () => call("POST", "/logout");

export function upload(file: File) {
  const form = new FormData();
  form.append("file", file);
  return call<Paper>("POST", "/documents", form);
}

/** A made-up paper, as if you had chosen the file yourself. */
export async function getSample(name: string) {
  const response = await fetch(`/samples/${name}`);
  if (!response.ok) throw new Error("The sample paper is missing. Please try again.");
  return new File([await response.blob()], name, { type: "application/pdf" });
}

export const listTasks = () => call<TaskRow[]>("GET", "/tasks");
export const getTask = (id: number) => call<Task>("GET", `/tasks/${id}`);
export const startTask = (documentId: number, name: string) =>
  call<Task>("POST", "/tasks", { document_id: documentId, your_name: name || null });
export const continueTask = (id: number) => call<Task>("POST", `/tasks/${id}/continue`);
export const answerTask = (id: number, questionId: string, answer: string) =>
  call<Task>("POST", `/tasks/${id}/answer`, { question_id: questionId, answer });
export const redoTask = (id: number) => call<Task>("POST", `/tasks/${id}/redo`);

export const explainTask = (id: number, language: string) =>
  call<{ language: string; text: string }>("GET", `/tasks/${id}/explain/${language}`);
export const voiceUrl = (id: number, language: string) => `/api/tasks/${id}/explain/${language}/audio`;

export const getPaper = (id: number) => call<Paper>("GET", `/documents/${id}`);
export const saveFields = (id: number, values: Record<string, string>) =>
  call<Paper>("PATCH", `/documents/${id}/fields`, values);
export const pageUrl = (id: number, page: number) => `/api/documents/${id}/pages/${page}`;
export const decideTask = (id: number, version: number, decision: "approved" | "rejected") =>
  call<Task>("POST", `/tasks/${id}/decision`, { draft_version: version, decision });
export const changeDraft = (id: number, version: number, email: Email) =>
  call<Task>("PUT", `/tasks/${id}/draft`, { draft_version: version, ...email });
