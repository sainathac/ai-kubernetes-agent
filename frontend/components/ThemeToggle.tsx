"use client";

import { useEffect, useState } from "react";

type Theme = "light" | "dark" | "eye-care";

const THEMES: { id: Theme; icon: React.ReactNode; label: string }[] = [
  {
    id: "light",
    label: "Light",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="h-4 w-4" aria-hidden>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
      </svg>
    ),
  },
  {
    id: "dark",
    label: "Dark",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden>
        <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
      </svg>
    ),
  },
  {
    id: "eye-care",
    label: "Eye care",
    icon: (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4" aria-hidden>
        <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z" />
        <circle cx="12" cy="12" r="3" />
      </svg>
    ),
  },
];

function applyTheme(theme: Theme) {
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.classList.toggle("dark", theme !== "light");
  root.classList.toggle("eye-care", theme === "eye-care");
  try {
    localStorage.setItem("theme", theme);
  } catch {
    // storage unavailable — theme still applies for this page view
  }
}

/** Cycles Light → Dark → Eye care. Icon reflects the active theme. */
export default function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("dark");

  useEffect(() => {
    const stored = document.documentElement.dataset.theme as Theme | undefined;
    if (stored === "light" || stored === "dark" || stored === "eye-care") {
      setTheme(stored);
    }
  }, []);

  function cycle() {
    const next =
      theme === "light" ? "dark" : theme === "dark" ? "eye-care" : "light";
    setTheme(next);
    applyTheme(next);
  }

  const current = THEMES.find((t) => t.id === theme) ?? THEMES[1];

  return (
    <button
      type="button"
      onClick={cycle}
      title={`Theme: ${current.label} — click to switch`}
      aria-label={`Switch theme (current: ${current.label})`}
      className="flex h-8 w-8 items-center justify-center rounded-md border border-zinc-300 text-base transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-900"
    >
      <span aria-hidden className="flex items-center justify-center">{current.icon}</span>
    </button>
  );
}
