"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import { Icon } from "@/components/Icon";
import { LANGUAGES } from "@/components/Explain";
import { followScroll } from "@/lib/motion";
import told from "./told.json";

const TEXTS: Record<string, string> = told; // made once by scripts/save_voices.py, so listening here costs nothing
const headline = (text: string) => text.split(/[।.|](?:\s|$)/)[0].trim();

/** The result in all languages, as large as a wall. Tap one, and it speaks. */
export function Voices() {
  const [open, setOpen] = useState("hi-IN");
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const wall = useRef<HTMLUListElement>(null);
  const audio = useRef<HTMLAudioElement>(null);

  useEffect(() => followScroll(wall.current!, (at) => wall.current!.style.setProperty("--at", at.toFixed(4))), []);

  // Light up the words while the voice reads them. The voice is steady, so the time tells us the word.
  useEffect(() => {
    if (!playing) return;
    const player = audio.current!;
    const words = wall.current!.querySelectorAll<HTMLElement>(".open .words span");
    const total = [...words].reduce((sum, word) => sum + word.textContent!.length, 0);
    let frame = requestAnimationFrame(function step() {
      let before = 0;
      const read = (player.currentTime / (player.duration || 1)) * total;
      words.forEach((word) => {
        word.classList.toggle("read", before <= read);
        before += word.textContent!.length;
      });
      frame = requestAnimationFrame(step);
    });
    return () => (cancelAnimationFrame(frame), words.forEach((word) => word.classList.remove("read")));
  }, [playing, open]);

  function speak(code: string) {
    const player = audio.current!;
    if (playing && code === open) return player.pause();
    setOpen(code);
    setError("");
    player.src = `/voices/${code}.mp3`;
    player.play().catch((problem: Error) => {
      if (problem.name !== "AbortError") setError("Your browser could not play the voice. Tap the line again.");
    });
  }

  return (
    <>
      <ul className="wall" ref={wall}>
        {LANGUAGES.map(([code, name, english], at) => {
          const isOpen = code === open;
          const speaks = isOpen && playing;
          return (
            <li key={code} className={`${isOpen ? "open" : ""}${speaks ? " speaks" : ""}`} style={{ "--way": at % 2 ? -1 : 1 } as CSSProperties}>
              <button onClick={() => speak(code)} aria-expanded={isOpen} aria-label={`${speaks ? "Stop" : "Listen in"} ${english}`}>
                <span className="tongue" lang={code}>{name}</span>
                <b lang={code}>{headline(TEXTS[code])}</b>
                <span className="play"><Icon name={speaks ? "stop" : "sound"} /></span>
              </button>
              <div className="whole">
                <p className="words" lang={code}>{TEXTS[code].split(" ").map((word, index) => <span key={index}>{word} </span>)}</p>
              </div>
            </li>
          );
        })}
      </ul>
      {error && <p className="error" role="alert">{error}</p>}
      <audio ref={audio} preload="none" onPlaying={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
    </>
  );
}
