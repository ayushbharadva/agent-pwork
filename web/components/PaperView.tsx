import { pageUrl, type Paper } from "@/lib/api";
import { Icon } from "./Icon";

/** On a phone the paper is further down, so move to it. Beside the facts it is already in view. */
export const scrollToPaper = () =>
  document.getElementById("paper")?.scrollIntoView({ behavior: "smooth", block: "nearest" });

/** The paper itself, one page at a time. */
export function PaperView({ paper, page, onPage }: { paper: Paper; page: number; onPage: (page: number) => void }) {
  if (paper.pages === 0) return <p className="note bad">This file is broken, so it cannot be shown.</p>;
  return (
    <figure className="paper" id="paper">
      <div className="sheet">
        {/* A plain img: private papers must not go through the image cache of Next.js */}
        <img src={pageUrl(paper.id, page)} alt={`Page ${page} of ${paper.filename}`} />
      </div>
      <figcaption>
        <a href={pageUrl(paper.id, page)} target="_blank" rel="noreferrer">
          Open in full size <Icon name="open" />
        </a>
        {paper.pages > 1 && (
          <span className="pager">
            <button className="round" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>
              <Icon name="back" />
            </button>
            Page {page} of {paper.pages}
            <button className="round" aria-label="Next page" disabled={page >= paper.pages} onClick={() => onPage(page + 1)}>
              <Icon name="next" />
            </button>
          </span>
        )}
      </figcaption>
    </figure>
  );
}
