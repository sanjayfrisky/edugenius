"use client";

import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";

export type ThemeMode = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";
export type ThemeIntensity = "subtle" | "balanced" | "vivid";

const THEME_STORAGE_KEY = "edugenius_theme_v1";
const INTENSITY_STORAGE_KEY = "edugenius_theme_intensity_v1";

interface ThemeContextValue {
  theme: ThemeMode;
  resolvedTheme: ResolvedTheme;
  intensity: ThemeIntensity;
  setTheme: (nextTheme: ThemeMode) => void;
  setIntensity: (nextIntensity: ThemeIntensity) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function getSystemTheme(): ResolvedTheme {
  if (typeof window === "undefined") return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function applyThemeToDocument(mode: ThemeMode): ResolvedTheme {
  const resolved = mode === "system" ? getSystemTheme() : mode;
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
  return resolved;
}

function applyIntensityToDocument(level: ThemeIntensity) {
  document.documentElement.dataset.themeIntensity = level;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>("dark");
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>("dark");
  const [intensity, setIntensityState] = useState<ThemeIntensity>("balanced");

  // Sync initial theme from localStorage after mount without blocking SSR
  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      let stored: ThemeMode = "dark";
      let storedIntensity: ThemeIntensity = "balanced";
      try {
        const raw = localStorage.getItem(THEME_STORAGE_KEY);
        if (raw === "light" || raw === "dark" || raw === "system") {
          stored = raw;
        }
        const rawIntensity = localStorage.getItem(INTENSITY_STORAGE_KEY);
        if (
          rawIntensity === "subtle" ||
          rawIntensity === "balanced" ||
          rawIntensity === "vivid"
        ) {
          storedIntensity = rawIntensity;
        }
      } catch {
        // Ignore storage errors
      }
      setThemeState(stored);
      setResolvedTheme(applyThemeToDocument(stored));
      setIntensityState(storedIntensity);
      applyIntensityToDocument(storedIntensity);
    });

    return () => {
      active = false;
    };
  }, []);

  // Listen to OS preference changes when theme === "system"
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const handleChange = () => {
      if (theme === "system") {
        setResolvedTheme(applyThemeToDocument("system"));
      }
    };
    media.addEventListener("change", handleChange);
    return () => media.removeEventListener("change", handleChange);
  }, [theme]);

  const setTheme = useCallback((nextTheme: ThemeMode) => {
    setThemeState(nextTheme);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch {
      // Ignore storage quota errors
    }
    setResolvedTheme(applyThemeToDocument(nextTheme));
  }, []);

  const setIntensity = useCallback((nextIntensity: ThemeIntensity) => {
    setIntensityState(nextIntensity);
    try {
      localStorage.setItem(INTENSITY_STORAGE_KEY, nextIntensity);
    } catch {
      // Ignore storage quota errors
    }
    applyIntensityToDocument(nextIntensity);
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme(resolvedTheme === "dark" ? "light" : "dark");
  }, [resolvedTheme, setTheme]);

  return (
    <ThemeContext.Provider
      value={{ theme, resolvedTheme, intensity, setTheme, setIntensity, toggleTheme }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error("useTheme must be used within a ThemeProvider");
  }
  return context;
}
