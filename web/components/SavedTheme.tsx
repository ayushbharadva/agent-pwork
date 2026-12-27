"use client";

const script = `try{const t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch{}`;

/** Runs before the page is painted, so a dark page never flashes white. */
export function SavedTheme() {
  return (
    <script
      // Only the first load needs it. In the browser, React must not see a script that can run.
      type={typeof window === "undefined" ? "text/javascript" : "text/plain"}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: script }}
    />
  );
}
