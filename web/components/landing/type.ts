import { Anek_Bangla, Anek_Devanagari, Anek_Gujarati, Anek_Gurmukhi, Anek_Kannada, Anek_Latin, Anek_Malayalam, Anek_Odia, Anek_Tamil, Anek_Telugu } from "next/font/google";

// Anek is one family for all Indian scripts, so every language on the page has the same voice.
// Only the Latin one loads at once. The browser fetches the others when it draws their letters.
const latin = Anek_Latin({ subsets: ["latin", "latin-ext"], axes: ["wdth"], variable: "--anek" });
const hi = Anek_Devanagari({ axes: ["wdth"], preload: false, variable: "--anek-hi" });
const bn = Anek_Bangla({ axes: ["wdth"], preload: false, variable: "--anek-bn" });
const gu = Anek_Gujarati({ axes: ["wdth"], preload: false, variable: "--anek-gu" });
const pa = Anek_Gurmukhi({ axes: ["wdth"], preload: false, variable: "--anek-pa" });
const kn = Anek_Kannada({ axes: ["wdth"], preload: false, variable: "--anek-kn" });
const ml = Anek_Malayalam({ axes: ["wdth"], preload: false, variable: "--anek-ml" });
const or = Anek_Odia({ axes: ["wdth"], preload: false, variable: "--anek-od" });
const ta = Anek_Tamil({ axes: ["wdth"], preload: false, variable: "--anek-ta" });
const te = Anek_Telugu({ axes: ["wdth"], preload: false, variable: "--anek-te" });

export const type = [latin, hi, bn, gu, pa, kn, ml, or, ta, te].map((font) => font.variable).join(" ");
