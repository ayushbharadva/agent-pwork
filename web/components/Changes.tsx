import type { CSSProperties } from "react";
import type { Change, Proof } from "@/lib/api";
import { Icon } from "./Icon";

const NAMES: Record<string, string> = { premium: "Premium", discount_percent: "Discount" };

/** Only for the length of a bar. All the maths that you read comes from Python. */
const size = (value: string) => Number(value.replace(/[^\d.]/g, "")) || 0;

/** What changed. Every value is a link to the page where it was read. */
export function Changes({ changes, onShow }: { changes: Change[]; onShow: (proof: Proof) => void }) {
  if (changes.length === 0) return null;
  return (
    <section className="changes">
      <h2>What changed</h2>
      <div className="card">
        {changes.map((change) => {
          const [was, is] = [size(change.old.value), size(change.new.value)];
          const worse = change.field === "premium" ? is > was : is < was;
          const bar = (when: string, proof: Proof, value: number, tone: string) => (
            <button className="proof" onClick={() => onShow(proof)}>
              <span>{when}</span>
              <i className={`meter ${tone}`} style={{ "--size": value / Math.max(was, is, 1) } as CSSProperties} />
              <b>{proof.value}</b>
              <u>
                {proof.page ? `Page ${proof.page}` : "Paper"} <Icon name="next" />
              </u>
            </button>
          );
          return (
            <article key={change.field}>
              <h3>{NAMES[change.field] ?? change.field}</h3>
              <p className="finding">{change.text.split(": from")[0]}.</p>
              {bar("Last year", change.old, was, "")}
              {bar("This year", change.new, is, worse ? "worse" : "better")}
            </article>
          );
        })}
      </div>
    </section>
  );
}
