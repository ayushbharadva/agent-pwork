"use client";

import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { wantsCalm } from "@/lib/motion";
import { Icon } from "./Icon";

const THEMES = [
  { name: "light", icon: "sun", label: "Light" },
  { name: "dark", icon: "moon", label: "Dark" },
  { name: "system", icon: "screen", label: "Same as my device" },
] as const;
type Theme = (typeof THEMES)[number]["name"];

export function ThemeSwitch() {
  const [theme, setTheme] = useState<Theme>();
  useEffect(() => {
    setTheme((document.documentElement.dataset.theme as Theme) ?? "system");
  }, []);

  function choose(next: Theme) {
    const change = () => {
      flushSync(() => setTheme(next));
      if (next === "system") {
        delete document.documentElement.dataset.theme;
        localStorage.removeItem("theme");
      } else {
        document.documentElement.dataset.theme = next;
        localStorage.setItem("theme", next);
      }
    };
    // The browser fades from the old picture of the page to the new one. Older browsers just switch.
    if (document.startViewTransition && !wantsCalm()) document.startViewTransition(change);
    else change();
  }

  return (
    <span className="switch themes" role="group" aria-label="Colours" data-at={THEMES.findIndex(({ name }) => name === theme)}>
      {THEMES.map(({ name, icon, label }) => (
        <button key={name} aria-pressed={theme === name} aria-label={label} title={label} onClick={() => choose(name)}>
          <Icon name={icon} />
        </button>
      ))}
    </span>
  );
}
