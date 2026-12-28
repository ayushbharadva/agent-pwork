"use client";

import told from "@/lib/told.json";
import { Explain } from "./Explain";

const TEXTS: Record<string, string> = told; // made once by scripts/save_voices.py, so listening here costs nothing

/** The same part as in the app, with the saved result of the made-up papers. */
export function LandingVoices() {
  return <Explain first="hi-IN" firstText={TEXTS["hi-IN"]} load={async (language) => TEXTS[language]} voice={(language) => `/voices/${language}.mp3`} />;
}
