"use client";

import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { wantsCalm } from "@/lib/motion";
import { Icon } from "./Icon";

const deviceIsDark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;

/** One button: light or dark. Until you press it, the page looks like the rest of your device. */
export function ThemeSwitch() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const look = () => {
      const saved = document.documentElement.dataset.theme;
      setDark(saved ? saved === "dark" : deviceIsDark());
    };
    look();
    const device = window.matchMedia("(prefers-color-scheme: dark)");
    device.addEventListener("change", look);
    return () => device.removeEventListener("change", look);
  }, []);

  function press() {
    const next = !dark;
    const change = () => {
      flushSync(() => setDark(next));
      if (next === deviceIsDark()) {
        // The same as your device: forget the choice, so the page follows the device again.
        delete document.documentElement.dataset.theme;
        localStorage.removeItem("theme");
      } else {
        document.documentElement.dataset.theme = next ? "dark" : "light";
        localStorage.setItem("theme", next ? "dark" : "light");
      }
    };
    // The browser fades from the old picture of the page to the new one. Older browsers just switch.
    if (document.startViewTransition && !wantsCalm()) document.startViewTransition(change);
    else change();
  }

  return (
    <button className="round quiet theme" aria-label="Dark mode" aria-pressed={dark} title={dark ? "Light mode" : "Dark mode"} onClick={press}>
      {/* CSS shows one of the two, so the right one is there before React starts */}
      <Icon name="moon" />
      <Icon name="sun" />
    </button>
  );
}
