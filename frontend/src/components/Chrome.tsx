/* Top-of-screen controls shared by the signed-in layouts and the public pages. */
import { AnimatePresence, motion } from "framer-motion";
import { Moon, ScanFace, Sun } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

export const iconButton = "panel grid h-10 w-10 shrink-0 place-items-center rounded-xl text-slate-600 transition hover:text-brand-600";

export function Brand({ inverted }: { inverted?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="bg-brand-600 grid h-9 w-9 place-items-center rounded-xl text-white"><ScanFace className="h-5 w-5" aria-hidden /></span>
      <span className={cn("font-display text-lg font-bold tracking-tight", inverted ? "text-white" : "text-navy")}>CampusPresence</span>
    </div>
  );
}

export function ThemeToggle() {
  const { dark, toggle } = useTheme();
  return (
    <button className={iconButton} onClick={toggle} aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}>
      {dark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
    </button>
  );
}

export function Dropdown({ label, trigger, triggerClass = iconButton, panelClass = "absolute right-0 top-[calc(100%+0.5rem)] w-60", children }: {
  label: string; trigger: ReactNode; triggerClass?: string; panelClass?: string; children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => !holder.current?.contains(e.target as Node) && setOpen(false);
    const escape = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);
  return (
    <div ref={holder} className="relative">
      <button className={triggerClass} aria-label={label} aria-expanded={open} onClick={() => setOpen(!open)}>{trigger}</button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -6, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.14 }}
            className={cn("panel shadow-float z-50 rounded-2xl p-2", panelClass)}>
            {children(() => setOpen(false))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export const menuItem = "flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-medium text-slate-700 hover:bg-brand-50 hover:text-brand-700";
