import { pageUrl, type Paper } from "@/lib/api";

/** On a phone the paper is below its facts, so move to it. */
export const scrollToPaper = () => document.getElementById("paper")?.scrollIntoView({ behavior: "smooth" });

/** The paper itself, one page at a time. */
export function PaperView({ paper, page, onPage }: { paper: Paper; page: number; onPage: (page: number) => void }) {
  if (paper.pages === 0) return <p className="box bad">This file is broken, so it cannot be shown.</p>;
  return (
    <figure className="paper" id="paper">
      {/* A plain img: private papers must not go through the image cache of Next.js */}
      <img src={pageUrl(paper.id, page)} alt={`Page ${page} of ${paper.filename}`} />
      <figcaption>
        <a href={pageUrl(paper.id, page)} target="_blank" rel="noreferrer">
          Open page {page} in full size
        </a>
        {paper.pages > 1 && (
          <span>
            <button disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous page</button>
            <button disabled={page >= paper.pages} onClick={() => onPage(page + 1)}>Next page</button>
          </span>
        )}
      </figcaption>
    </figure>
  );
}
