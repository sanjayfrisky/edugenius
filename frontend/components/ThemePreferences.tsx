"use client";

import { Palette } from "lucide-react";
import ThemeToggle from "@/components/ThemeToggle";
import { ThemeIntensity, useTheme } from "@/components/ThemeProvider";

export default function ThemePreferences() {
  const { intensity, setIntensity } = useTheme();
  return (
    <section className="saas-card space-y-5 p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-tint text-highlight">
            <Palette className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-ink">Appearance &amp; Theme</h2>
            <p className="text-sm text-muted">Choose Light, Dark, or follow your system preference.</p>
          </div>
        </div>
        <ThemeToggle variant="segmented" />
      </div>
      <div className="flex flex-col gap-3 border-t border-line pt-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm font-medium text-ink">Theme Intensity</p>
          <p className="text-xs text-muted">Adjust ambient aubergine glow and perspective grid contrast.</p>
        </div>
        <div role="radiogroup" aria-label="Theme intensity" className="inline-flex gap-1 rounded-xl border border-line bg-secondary p-1">
          {(["subtle", "balanced", "vivid"] as ThemeIntensity[]).map((level) => (
            <button
              key={level}
              type="button"
              role="radio"
              aria-checked={intensity === level}
              onClick={() => setIntensity(level)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold capitalize transition ${intensity === level ? "bg-card text-ink shadow-xs" : "text-muted hover:text-ink"}`}
            >
              {level}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
