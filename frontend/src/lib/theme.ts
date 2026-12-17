import { useEffect, useState } from "react";

const KEY = "theme";

function initial(): boolean {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) return saved === "dark";
  } catch { /* storage can be unavailable */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
}

let dark = initial();
const listeners = new Set<(value: boolean) => void>();
const apply = () => document.documentElement.classList.toggle("dark", dark);
apply();

export function useTheme() {
  const [value, setValue] = useState(dark);
  useEffect(() => { listeners.add(setValue); return () => void listeners.delete(setValue); }, []);
  const toggle = () => {
    dark = !dark;
    apply();
    try { localStorage.setItem(KEY, dark ? "dark" : "light"); } catch { /* ignore */ }
    listeners.forEach((listener) => listener(dark));
  };
  return { dark: value, toggle };
}
