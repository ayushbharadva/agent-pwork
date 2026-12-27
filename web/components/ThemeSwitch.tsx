"use client";

import { useEffect, useState } from "react";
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
    setTheme(next);
    if (next === "system") {
      delete document.documentElement.dataset.theme;
      localStorage.removeItem("theme");
    } else {
      document.documentElement.dataset.theme = next;
      localStorage.setItem("theme", next);
    }
  }

  return (
    <span className="themes" role="group" aria-label="Colours">
      {THEMES.map(({ name, icon, label }) => (
        <button key={name} aria-pressed={theme === name} aria-label={label} title={label} onClick={() => choose(name)}>
          <Icon name={icon} />
        </button>
      ))}
    </span>
  );
}
