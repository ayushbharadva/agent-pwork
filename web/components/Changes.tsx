import type { Change, Proof } from "@/lib/api";

const NAMES: Record<string, string> = { premium: "Premium", discount_percent: "Discount" };

/** What changed. Every value is a link to the page where it was read. */
export function Changes({ changes, onShow }: { changes: Change[]; onShow: (proof: Proof) => void }) {
  if (changes.length === 0) return null;

  const source = (when: string, proof: Proof) => (
    <button className="proof" onClick={() => onShow(proof)}>
      <span>{when}</span>
      <b>{proof.value}</b>
      <u>
        {proof.filename}
        {proof.page && `, page ${proof.page}`}
      </u>
    </button>
  );
  return (
    <div className="changes">
      <h2>What changed</h2>
      {changes.map((change) => (
        <article key={change.field}>
          <h3>{NAMES[change.field] ?? change.field}</h3>
          {source("Last year", change.old)}
          {source("Now", change.new)}
          <p>{change.text}.</p>
        </article>
      ))}
    </div>
  );
}
