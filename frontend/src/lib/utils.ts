import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));

/** Server timestamps carry +05:30; always show them in college time. */
export const formatTime = (iso?: string | null) =>
  iso ? new Intl.DateTimeFormat("en-IN", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" }).format(new Date(iso)) : "—";

export const formatDate = (day?: string | null) =>
  day
    ? new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(`${day.slice(0, 10)}T00:00:00Z`))
    : "—";

export const todayIST = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

export const percent = (value: number | null | undefined) => (value == null ? "—" : `${value}%`);

export const titleCase = (value: string) =>
  value.toLowerCase().replace(/(^|[_ ])\w/g, (m) => m.toUpperCase()).replace(/_/g, " ");

export const downloadText = (name: string, text: string) => {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: name }).click();
  URL.revokeObjectURL(url);
};

export const formatDuration = (minutes?: number | null) =>
  minutes == null ? "—" : `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;

/** "Dr. Vikram Rao" is greeted as "Vikram", not "Dr.". */
export const firstName = (name: string) => name.split(" ").find((part) => !/^(dr|mr|mrs|ms|prof|shri|smt)\.?$/i.test(part)) ?? name;
