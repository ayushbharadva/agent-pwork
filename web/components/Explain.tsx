"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";

// Each name in its own script, so you find yours without reading English.
const LANGUAGES = [
  ["hi-IN", "हिन्दी", "Hindi"],
  ["bn-IN", "বাংলা", "Bengali"],
  ["gu-IN", "ગુજરાતી", "Gujarati"],
  ["kn-IN", "ಕನ್ನಡ", "Kannada"],
  ["ml-IN", "മലയാളം", "Malayalam"],
  ["mr-IN", "मराठी", "Marathi"],
  ["od-IN", "ଓଡ଼ିଆ", "Odia"],
  ["pa-IN", "ਪੰਜਾਬੀ", "Punjabi"],
  ["ta-IN", "தமிழ்", "Tamil"],
  ["te-IN", "తెలుగు", "Telugu"],
  ["en-IN", "English", "English"],
];

type Props = {
  load: (language: string) => Promise<string>;
  voice: (language: string) => string; // the address of the mp3
  first?: string; // a language that is already open, with its text
  firstText?: string;
};

/** The result in your language, to read or to hear. Nothing is translated before you choose. */
export function Explain({ load, voice: voiceUrl, first = "", firstText = "" }: Props) {
  const [language, setLanguage] = useState(first);
  const [text, setText] = useState(firstText);
  const [error, setError] = useState("");
  const [voice, setVoice] = useState<"off" | "loading" | "on">("off");
  const audio = useRef<HTMLAudioElement>(null);
  const newest = useRef(""); // the answer for an earlier click may come later

  useEffect(() => () => audio.current?.pause(), []);

  async function choose(code: string) {
    audio.current?.pause();
    newest.current = code;
    setLanguage(code);
    setText("");
    setError("");
    setVoice("off");
    try {
      const result = await load(code);
      if (newest.current === code) setText(result);
    } catch (problem) {
      if (newest.current === code) setError((problem as Error).message);
    }
  }

  function listen() {
    const player = audio.current;
    if (!player) return;
    if (voice !== "off") return player.pause();
    setError("");
    setVoice("loading");
    const url = voiceUrl(language);
    if (player.getAttribute("src") !== url) player.src = url;
    player.currentTime = 0;
    player.play().catch((problem: Error) => {
      if (problem.name === "AbortError") return; // you stopped it, or chose another language
      player.removeAttribute("src"); // so the next click asks again
      setVoice("off");
      setError("Could not read it aloud. Please try again.");
    });
  }

  return (
    <div className="card explain">
        <div className="languages">
          {LANGUAGES.map(([code, name, english]) => (
            <button key={code} lang={code} title={english} aria-pressed={code === language} onClick={() => choose(code)}>
              {name}
            </button>
          ))}
        </div>
        {language && (
          <div className="told" aria-live="polite" aria-busy={!text && !error}>
            {text ? <p lang={language}>{text}</p> : !error && <div className="wait"><i /><i /></div>}
            {error && <p className="error" role="alert">{error}</p>}
            {error && !text && <button onClick={() => choose(language)}>Try again</button>}
            {text && (
              <button onClick={listen} className={voice === "on" ? "listen on" : "listen"}>
                <Icon name={voice === "off" ? "sound" : "stop"} />
                {voice === "off" ? "Listen" : voice === "loading" ? "Getting the voice…" : "Stop"}
              </button>
            )}
          </div>
        )}
        <audio ref={audio} preload="none" onPlaying={() => setVoice("on")} onPause={() => setVoice("off")} onEnded={() => setVoice("off")} />
    </div>
  );
}
