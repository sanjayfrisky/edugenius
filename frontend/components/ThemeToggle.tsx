"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { ThemeMode, useTheme } from "@/components/ThemeProvider";

interface ThemeToggleProps {
  variant?: "icon" | "segmented";
  onPrimary?: boolean;
}

export default function ThemeToggle({
  variant = "icon",
  onPrimary = false,
}: ThemeToggleProps) {
  const { theme, resolvedTheme, setTheme, toggleTheme } = useTheme();

  if (variant === "icon") {
    const isDark = resolvedTheme === "dark";
    return (
      <button
        type="button"
        onClick={toggleTheme}
        aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
        title={isDark ? "Switch to light mode" : "Switch to dark mode"}
        className={
          onPrimary
            ? "inline-flex h-9 w-9 items-center justify-center rounded-xl bg-on-primary/15 text-on-primary transition duration-150 hover:bg-on-primary/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-on-primary"
            : "inline-flex h-9 w-9 items-center justify-center rounded-xl border border-line bg-card text-muted transition duration-150 hover:bg-secondary hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        }
      >
        {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
      </button>
    );
  }

  const options: { id: ThemeMode; label: string; icon: typeof Sun }[] = [
    { id: "light", label: "Light", icon: Sun },
    { id: "dark", label: "Dark", icon: Moon },
    { id: "system", label: "System", icon: Monitor },
  ];

  return (
    <div
      role="radiogroup"
      aria-label="Theme preference"
      className="inline-flex flex-wrap gap-1.5 rounded-xl border border-line bg-secondary p-1"
    >
      {options.map((option) => {
        const Icon = option.icon;
        const active = theme === option.id;
        return (
          <button
            key={option.id}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => setTheme(option.id)}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              active
                ? "bg-card text-accent-ink shadow-xs"
                : "text-muted hover:text-ink"
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
