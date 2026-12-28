"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Avatar } from "@/components/Avatar";
import { Ask } from "@/components/Ask";
import { Changes } from "@/components/Changes";
import { Draft } from "@/components/Draft";
import { Explain } from "@/components/Explain";
import { Icon } from "@/components/Icon";
import { Facts, usePapers, Viewer, type Place } from "@/components/Papers";
import { scrollToPaper } from "@/components/PaperView";
import { StatusPill } from "@/components/StatusPill";
import { Steps } from "@/components/Steps";
import { wantsCalm } from "@/lib/motion";
import { explainTask, voiceUrl, type Paper, type Proof, type Task } from "@/lib/api";
import { useTask } from "@/lib/useTask";

/** "12 Jan 2027" and "in 16 days", or nothing when we are not sure about the date. */
function policyEnd(paper: Paper | undefined) {
  const field = paper?.fields.find((each) => each.name === "expiry_date");
  if (!field?.value || field.please_confirm) return null;
  const [year, month, date] = field.value.split("-").map(Number);
  const end = new Date(year, month - 1, date);
  if (Number.isNaN(end.getTime())) return null;
  const days = Math.round((end.getTime() - new Date().setHours(0, 0, 0, 0)) / 86_400_000);
  const left = days < 0 ? "already over" : days === 0 ? "today" : days === 1 ? "tomorrow" : `in ${days} days`;
  return { day: end.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }), left };
}

export default function TaskPage() {
  const id = Number(useParams<{ id: string }>().id);
  const { task, error, canRetry, busy, act, goOn } = useTask(id);
  const [chosen, setChosen] = useState<Place | null>(null);
  const papers = usePapers(task, busy);
  // Until you choose a paper yourself, show the one that the question is about.
  const place = chosen ?? { paperId: task?.question?.document_id ?? task?.new_document_id ?? 0, page: 1 };

  useEffect(() => {
    if (busy) window.scrollTo({ top: 0, behavior: wantsCalm() ? "auto" : "smooth" }); // so you see the steps, and then the result
  }, [busy]);

  async function run(work: () => Promise<Task>) {
    const done = await act(work);
    if (done) setChosen(null); // after an error, stay at the same paper
    return done;
  }

  function showSource(proof: Proof) {
    setChosen({ paperId: proof.document_id, page: proof.page ?? 1 });
    scrollToPaper();
  }

  const paper = papers[place.paperId];
  const facts = task && <Facts task={task} paper={paper} place={place} onPlace={setChosen} busy={busy} act={run} />;
  const ends = task && policyEnd(papers[task.new_document_id]);
  const askAboutFacts = !!task?.question?.field && !busy;

  return (
    <main className="in">
      <header className="title">
        <Link href="/" className="up">
          <Icon name="back" /> All letters
        </Link>
        <div className="head">
          {task && <Avatar big name={task.insurer ?? task.filename} />}
          <div>
            <h1>{task ? (task.insurer ?? task.filename) : error ? "Something went wrong" : "Loading…"}</h1>
            {task && (
              <p>
                {task.policy_number && <>Policy {task.policy_number} · </>}
                {task.insurer ? task.filename : "Not read yet"}
              </p>
            )}
          </div>
          {task && !busy && <StatusPill status={task.status} />}
          {ends && (
            <p className="ends">
              <Icon name="calendar" />
              <span>
                Policy ends {ends.day}
                <small>{ends.left}</small>
              </span>
            </p>
          )}
        </div>
        {task && <Steps task={task} busy={busy} />}
      </header>
      <div className="desk">
        <div className="work">
          {error && (
            <div className="note bad" role="alert">
              <p>{error}</p>
              {canRetry && <button onClick={goOn}>Try again</button>}
            </div>
          )}
          {task?.question && !busy && <Ask task={task} question={task.question} act={run} />}
          {askAboutFacts && facts}
          {task?.reply && !busy && (
            <section>
              <h2>Your insurer replied</h2>
              <div className="card">
                <dl>
                  <dt>From</dt>
                  <dd>{task.reply.sender}</dd>
                  <dt>Subject</dt>
                  <dd>{task.reply.subject}</dd>
                </dl>
                <p className="mail">{task.reply.text}</p>
              </div>
            </section>
          )}
          {task?.note && !busy && <p className={`note ${task.status === "blocked" ? "bad" : "good"}`}>{task.note}</p>}
          {busy && !task?.changes.length && !error && (
            <div className="card wait" aria-hidden="true">
              <i />
              <i />
              <i />
            </div>
          )}
          {task && <Changes changes={task.changes} onShow={showSource} />}
          {/* A new status means a new text, so start again */}
          {task && !busy && task.changes.length > 0 && (
            <section>
              <h2>In your language</h2>
              <Explain
                key={task.status}
                load={async (language) => (await explainTask(task.id, language)).text}
                voice={(language) => voiceUrl(task.id, language)}
              />
            </section>
          )}
          {task?.draft && (
            <Draft
              key={task.draft_version}
              task={task}
              draft={task.draft}
              version={task.draft_version ?? 1}
              busy={busy}
              act={run}
            />
          )}
          {!askAboutFacts && facts}
        </div>
        {task && (
          <aside>
            <Viewer task={task} paper={paper} place={place} onPlace={setChosen} busy={busy} />
          </aside>
        )}
      </div>
    </main>
  );
}
