import type { Change, Proof } from "@/lib/api";
import { Icon } from "./Icon";

const NAMES: Record<string, string> = { premium: "Premium", discount_percent: "Discount" };

/** What changed. Every value is a link to the page where it was read. */
export function Changes({ changes, onShow }: { changes: Change[]; onShow: (proof: Proof) => void }) {
  if (changes.length === 0) return null;

  const source = (when: string, proof: Proof) => (
    <button className="proof" onClick={() => onShow(proof)}>
      <span>{when}</span>
      <b>{proof.value}</b>
      <u>{proof.page ? `See page ${proof.page}` : "See the paper"}</u>
    </button>
  );
  return (
    <section className="changes">
      <h2>What changed</h2>
      <div className="card">
        {changes.map((change) => (
          <article key={change.field}>
            <h3>{NAMES[change.field] ?? change.field}</h3>
            <div className="values">
              {source("Last year", change.old)}
              <Icon name="to" />
              {source("This year", change.new)}
            </div>
            <p>{change.text}.</p>
          </article>
        ))}
      </div>
    </section>
  );
}
