"use client";

import { useState } from "react";

const SHOTS = [
  ["check", "You check", "pwork was not sure about one fact, so it asks. The paper is right beside the question."],
  ["compare", "It compares", "Every number is a link to the page where it was read."],
  ["approve", "You approve", "The email, ready to send. Change it, reject it or approve it."],
];

/** Real pictures of the app, made with the two made-up papers. */
export function Screens() {
  const [at, setAt] = useState(0);
  return (
    <div className="screens">
      <div className="tabs-row">
        {SHOTS.map(([id, name, text], index) => (
          <button key={id} aria-pressed={index === at} onClick={() => setAt(index)}><b>{name}</b><span>{text}</span></button>
        ))}
      </div>
      <div className="window">
        {["light", "dark"].map((theme) => (
          <picture key={theme} className={`only-${theme}`}>
            <source media="(max-width: 700px)" srcSet={`/screens/${SHOTS[at][0]}-phone-${theme}.webp`} />
            <img key={at} src={`/screens/${SHOTS[at][0]}-${theme}.webp`} alt={`The app: ${SHOTS[at][2]}`} loading="lazy" width={1280} height={800} />
          </picture>
        ))}
      </div>
    </div>
  );
}
