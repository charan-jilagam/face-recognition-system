import { motion } from "framer-motion";
import { useEffect, useRef, useState, type RefObject } from "react";
import { api } from "@/lib/api";
import { grabFrame } from "@/lib/camera";
import { cn } from "@/lib/utils";

export interface Guidance { faces: number; ready: boolean; pose: string | null; hint: string | null }

const HOLD_FRAMES = 2;

/**
 * Asks the server's own detector where the face is, and calls onSteady after a
 * few good frames in a row. Guidance only; verification happens on submit.
 */
export function useFaceGuide(videoRef: RefObject<HTMLVideoElement | null>, active: boolean, pose: "front" | "left" | "right", onSteady: () => void) {
  const [guidance, setGuidance] = useState<Guidance | null>(null);
  const [progress, setProgress] = useState(0);
  const [unavailable, setUnavailable] = useState(false);
  const steady = useRef(onSteady);
  steady.current = onSteady;

  useEffect(() => {
    if (!active) return;
    let stopped = false;
    let good = 0;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    setProgress(0);
    const tick = async () => {
      const blob = await grabFrame(videoRef.current, 480, 0.7);
      if (stopped) return;
      if (blob) {
        try {
          const form = new FormData();
          form.append("file", blob, "frame.jpg");
          const { data } = await api.post<Guidance>("/face/precheck", form);
          if (stopped) return;
          failures = 0;
          const matches = data.ready && data.pose === pose;
          good = matches ? good + 1 : 0;
          setGuidance(data);
          setUnavailable(false);
          setProgress(Math.min(1, good / HOLD_FRAMES));
          if (good >= HOLD_FRAMES) return steady.current();
        } catch {
          if (++failures >= 3) setUnavailable(true); // manual capture still works
        }
      }
      timer = setTimeout(tick, failures ? 2000 : 550);
    };
    timer = setTimeout(tick, 400);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [active, pose, videoRef]);

  return { guidance, progress, unavailable };
}

export function CameraView({ videoRef, progress = 0, hint, good, scanning, frozen, arrow }: {
  videoRef: RefObject<HTMLVideoElement | null>; progress?: number; hint?: string; good?: boolean; scanning?: boolean; frozen?: string; arrow?: "left" | "right";
}) {
  return (
    <div className="relative mx-auto aspect-[3/4] max-h-[48dvh] w-full max-w-sm overflow-hidden rounded-[2rem] bg-ink shadow-xl sm:max-h-[65dvh] sm:max-w-md">
      {/* Mirrored for the user; captured frames are not mirrored. */}
      <video ref={videoRef} playsInline muted autoPlay className="absolute inset-0 h-full w-full -scale-x-100 object-cover" aria-label="Camera preview" />
      {frozen && <img src={frozen} alt="" className="absolute inset-0 h-full w-full -scale-x-100 object-cover" />}
      <svg viewBox="0 0 300 400" className="pointer-events-none absolute inset-0 h-full w-full overflow-visible" aria-hidden>
        <defs>
          <mask id="face-hole" maskUnits="userSpaceOnUse" x="-300" y="-100" width="900" height="600"><rect x="-300" y="-100" width="900" height="600" fill="white" /><ellipse cx="150" cy="185" rx="105" ry="138" fill="black" /></mask>
        </defs>
        <rect x="-300" y="-100" width="900" height="600" fill="rgb(11 16 48 / 0.55)" mask="url(#face-hole)" />
        <ellipse cx="150" cy="185" rx="105" ry="138" fill="none" stroke="rgb(255 255 255 / 0.5)" strokeWidth="3" strokeDasharray={good ? "0" : "6 8"} />
        <motion.ellipse cx="150" cy="185" rx="105" ry="138" fill="none" stroke="#34d399" strokeWidth="6" strokeLinecap="round"
          initial={false} animate={{ pathLength: progress, opacity: progress ? 1 : 0 }} transition={{ duration: 0.4 }} />
      </svg>
      {scanning && <div className="scanline absolute left-[12%] right-[12%] h-0.5 rounded bg-emerald-400 shadow-[0_0_18px_4px_rgb(52_211_153/0.7)]" />}
      {arrow && (
        <motion.span className="absolute top-[44%] text-5xl font-black text-white drop-shadow" style={{ [arrow]: 12 }}
          animate={{ x: arrow === "left" ? [0, -8, 0] : [0, 8, 0] }} transition={{ repeat: Infinity, duration: 1.2 }} aria-hidden>
          {arrow === "left" ? "‹" : "›"}
        </motion.span>
      )}
      {hint && (
        <p role="status" className={cn("absolute inset-x-4 bottom-4 rounded-full px-4 py-2.5 text-center text-sm font-bold backdrop-blur", good ? "bg-emerald-500 text-white" : "bg-white/90 text-slate-800")}>
          {hint}
        </p>
      )}
    </div>
  );
}
