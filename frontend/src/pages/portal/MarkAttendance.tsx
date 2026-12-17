import { AnimatePresence, motion } from "framer-motion";
import { Camera, Check, CircleAlert, Loader2, MapPin, ScanFace, ShieldCheck, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { RetakeNotice } from "@/components/outside";
import { CameraView, useFaceGuide } from "@/components/FaceCamera";
import { Badge, Button, buttonClass, Card, ErrorState, PageHeader, PageSkeleton, StatusBadge } from "@/components/ui";
import { DayWindow } from "@/components/ui/widgets";
import { api, errorBody, errorMessage, get } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { grabFrame, useCamera } from "@/lib/camera";
import { useLocationFix } from "@/lib/geo";
import type { AttendanceRecord, CampusLocation, Status } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { cn, formatDuration, formatTime, firstName } from "@/lib/utils";
import { TRACKING_EVENT } from "@/components/DutyTracker";

interface Today { status: Status; record: AttendanceRecord | null; opens_at: string; late_after: string; closes_at: string }
interface Geo { ok: boolean; allowed: boolean; code: string; message: string; distance_m: number | null }
type Phase = "intro" | "live" | "sending" | "success" | "failed";

const TIPS: Record<string, string> = {
  OUTSIDE_GEOFENCE: "Move onto the college campus, then try again.",
  GPS_ACCURACY: "Step outdoors or near a window and wait a few seconds.",
  LOCATION_DENIED: "Allow location in your browser's site settings, then retry.",
  FACE_NOT_DETECTED: "Hold the phone at eye level with light on your face.",
  MULTIPLE_FACES: "Make sure only you are in the frame.",
  FACE_NOT_RECOGNIZED: "Remove masks or caps. If it keeps failing, ask to be re-enrolled.",
  LOW_SIMILARITY: "Face a light source and look straight at the camera.",
  FACE_NOT_ENROLLED: "Visit the administrator to enrol your face.",
};

function Chip({ state, icon: Icon, label, detail }: { state: "wait" | "ok" | "bad" | "warn"; icon: typeof MapPin; label: string; detail: string }) {
  return (
    <div className={cn("flex items-center gap-3 rounded-2xl border p-3", state === "ok" ? "border-emerald-200 bg-emerald-50" : state === "bad" ? "border-rose-200 bg-rose-50" : state === "warn" ? "border-amber-200 bg-amber-50" : "border-slate-200 bg-surface")}>
      <span className={cn("grid h-9 w-9 shrink-0 place-items-center rounded-full", state === "ok" ? "bg-emerald-500 text-white" : state === "bad" ? "bg-rose-500 text-white" : state === "warn" ? "bg-marigold text-ink" : "bg-slate-100 text-slate-500")}>
        {state === "ok" ? <Check className="h-4 w-4" /> : state === "bad" ? <X className="h-4 w-4" /> : <Icon className="h-4 w-4" />}
      </span>
      <div className="min-w-0">
        <p className="text-sm font-bold">{label}</p>
        <p className="text-xs text-slate-500">{detail}</p>
      </div>
      {state === "wait" && <Loader2 className="ml-auto h-4 w-4 shrink-0 animate-spin text-slate-400" aria-hidden />}
    </div>
  );
}

function Result({ success, title, children }: { success: boolean; title: string; children: ReactNode }) {
  return (
    <motion.div initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: "spring", damping: 18 }}>
      <Card className="mx-auto max-w-md p-8 text-center" role={success ? "status" : "alert"}>
        <div className="relative mx-auto mb-5 grid h-24 w-24 place-items-center">
          {success && [0, 1, 2].map((i) => (
            <motion.span key={i} className="absolute inset-0 rounded-full border-2 border-emerald-400" initial={{ scale: 0.8, opacity: 0.8 }} animate={{ scale: 2, opacity: 0 }} transition={{ delay: i * 0.25, duration: 1.2 }} />
          ))}
          <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 260, damping: 14 }}
            className={cn("grid h-24 w-24 place-items-center rounded-full text-white shadow-lg", success ? "bg-emerald-500 shadow-emerald-500/40" : "bg-rose-500 shadow-rose-500/30")}>
            {success ? <Check className="h-12 w-12" strokeWidth={3.5} /> : <CircleAlert className="h-12 w-12" />}
          </motion.span>
        </div>
        <h2 className="text-2xl font-bold text-navy">{title}</h2>
        {children}
      </Card>
    </motion.div>
  );
}

export default function MarkAttendance() {
  const { user } = useAuth();
  const base = `/${user!.role.toLowerCase()}`;
  const home = `${base}/dashboard`;
  const first = firstName(user!.name);
  const today = useQuery(() => get<Today>("/attendance/today"), []);
  const campus = useQuery(() => get<CampusLocation>("/location"), []);
  const camera = useCamera();
  const [params, setParams] = useSearchParams();
  const retake = params.get("retake");
  const location = useLocationFix();

  const [phase, setPhase] = useState<Phase>("intro");
  const [geo, setGeo] = useState<Geo | null>(null);
  const [record, setRecord] = useState<AttendanceRecord | null>(null);
  const [failure, setFailure] = useState({ code: "", message: "" });
  const [frozen, setFrozen] = useState("");
  const sending = useRef(false);

  useEffect(() => { if (retake) setPhase("intro"); }, [retake]);

  const needsLocation = campus.data?.is_enabled !== false;
  const fix = location.fix;

  // Live geofence preview; the server repeats the check when marking.
  useEffect(() => {
    if (!fix || phase !== "live") return;
    let stale = false;
    get<Geo>("/location/validate", { latitude: fix.latitude, longitude: fix.longitude, accuracy: fix.accuracy })
      .then((result) => !stale && setGeo(result))
      .catch(() => {});
    return () => { stale = true; };
  }, [fix, phase]);

  useEffect(() => () => { if (frozen) URL.revokeObjectURL(frozen); }, [frozen]);

  const begin = () => {
    sending.current = false;
    setFrozen("");
    setGeo(null);
    setPhase("live");
    void camera.start();
    location.start();
  };

  // Once the preview has a verdict, submit even a bad one so the server explains and logs the
  // rejection. Weak GPS is the exception: it usually improves within a few seconds.
  const locationReady = !needsLocation || Boolean(geo && (geo.ok ? location.settled : location.settled && geo.code !== "GPS_ACCURACY"));
  const locationBlocked = needsLocation && Boolean(location.error && !fix);

  // Checked in but not out: the same camera flow closes the day. A retake repeats a flagged step.
  const current = today.data?.record;
  const retakingIn = retake === "in" && Boolean(current?.can_retake_check_in);
  const retakingOut = retake === "out" && Boolean(current?.can_retake_check_out);
  const leaving = retakingOut || (!retakingIn && Boolean(current?.check_in_at && !current.check_out_at));
  const flagged = needsLocation && location.settled && Boolean(geo && !geo.ok && geo.allowed);
  const refining = needsLocation && Boolean(fix) && !location.settled;

  const submit = useCallback(async () => {
    if (sending.current) return;
    sending.current = true;
    const blob = await grabFrame(camera.videoRef.current, 1280);
    if (!blob) { sending.current = false; return; }
    setFrozen(URL.createObjectURL(blob));
    setPhase("sending");
    const form = new FormData();
    form.append("file", blob, "live.jpg");
    if (location.fix) {
      form.append("latitude", String(location.fix.latitude));
      form.append("longitude", String(location.fix.longitude));
      form.append("accuracy", String(location.fix.accuracy));
    }
    try {
      const { data } = await api.post<AttendanceRecord>(leaving ? "/attendance/checkout" : "/attendance/mark", form);
      setRecord(data);
      setParams({}, { replace: true });
      void today.reload();
      setPhase("success");
      window.dispatchEvent(new Event(TRACKING_EVENT));
      navigator.vibrate?.([60, 40, 90]);
    } catch (e) {
      const code = errorBody(e).code ?? "";
      if (code === "ALREADY_MARKED" || code === "ALREADY_CHECKED_OUT") {
        await today.reload();
        setPhase("intro");
      } else {
        setFailure({ code, message: errorMessage(e) });
        setPhase("failed");
        navigator.vibrate?.(200);
      }
    } finally {
      camera.stop();
      location.stop();
    }
  }, [camera, location, today, leaving, setParams]);

  // A face held steady is remembered until location is also ready.
  const [faceSteady, setFaceSteady] = useState(false);
  const guide = useFaceGuide(camera.videoRef, phase === "live" && camera.ready && !faceSteady, "front", () => setFaceSteady(true));
  useEffect(() => {
    // Off-campus is never sent automatically: the person confirms it with the button.
    if (phase === "live" && faceSteady && locationReady && !flagged) void submit();
  }, [phase, faceSteady, locationReady, flagged, submit]);
  useEffect(() => { if (phase !== "live") setFaceSteady(false); }, [phase]);

  if (today.loading && !today.data && phase === "intro") return <PageSkeleton />;
  if (today.error) return <ErrorState message={today.error} onRetry={today.reload} />;

  const done = today.data?.record;
  if (done && !leaving && !retakingIn && phase === "intro") {
    return (
      <Result success title={done.check_out_at ? "You're done for today" : "Attendance recorded"}>
        <p className="mt-2 text-slate-500">{done.check_in_at ? <>In <b className="text-slate-800">{formatTime(done.check_in_at)}</b></> : "No login time"}{done.check_out_at && <>, out <b className="text-slate-800">{formatTime(done.check_out_at)}</b>, total <b className="text-slate-800">{formatDuration(done.worked_minutes)}</b></>}</p>
        <div className="mt-3"><StatusBadge status={done.status} /></div>
        <div className="mt-4"><RetakeNotice record={done} base={base} /></div>
        <Link to={home} className={cn(buttonClass({ size: "lg" }), "mt-6 w-full")}>Back to dashboard</Link>
      </Result>
    );
  }

  const faceState = faceSteady || phase === "sending" ? "ok" : camera.error ? "bad" : "wait";
  const hint = camera.error ? undefined
    : phase === "sending" ? "Verifying it's you…"
    : !camera.ready ? "Starting camera…"
    : faceSteady ? (locationReady ? "Got it!" : geo ? "Improving GPS accuracy…" : "Face ready. Waiting for location…")
    : guide.unavailable ? "Look at the camera and tap Capture"
    : guide.guidance?.ready && guide.guidance.pose !== "front" ? "Look straight ahead"
    : guide.guidance?.hint ?? (guide.progress ? "Hold still…" : "Place your face in the oval");

  return (
    <>
      <PageHeader title={(phase === "success" ? record?.check_out_at : leaving) ? "Check out" : "Mark attendance"} subtitle={leaving && !retakingOut && phase === "intro" ? `You checked in at ${formatTime(done!.check_in_at)}` : undefined} />
      <AnimatePresence mode="wait">
        {phase === "intro" && (
          <motion.div key="intro" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <Card className="mx-auto max-w-md p-6 text-center sm:p-8">
              <span className="relative mx-auto grid h-28 w-28 place-items-center text-brand-600" aria-hidden>
                {["left-0 top-0 rounded-tl-3xl border-l-4 border-t-4", "right-0 top-0 rounded-tr-3xl border-r-4 border-t-4", "bottom-0 left-0 rounded-bl-3xl border-b-4 border-l-4", "bottom-0 right-0 rounded-br-3xl border-b-4 border-r-4"].map((corner) => (
                  <span key={corner} className={cn("absolute h-8 w-8 border-brand-600", corner)} />
                ))}
                <ScanFace className="h-14 w-14" strokeWidth={1.5} />
              </span>
              <h2 className="mt-5 text-2xl font-bold text-navy">{leaving ? `Leaving, ${first}?` : `Ready, ${first}?`}</h2>
              <p className="mt-1.5 text-slate-500">Hold your phone at eye level. The photo is taken for you.</p>
              <ul className="my-6 divide-y divide-slate-100 border-y border-slate-100 text-left text-sm">
                <li className="flex items-center gap-3 py-3"><Camera className="h-5 w-5 text-brand-600" />Allow camera access when asked</li>
                <li className="flex items-center gap-3 py-3"><MapPin className="h-5 w-5 text-brand-600" />{needsLocation ? "Turn location on. Outside campus is flagged for review" : "Location check is off"}</li>
                <li className="flex items-center gap-3 py-3"><ShieldCheck className="h-5 w-5 text-brand-600" />Your photo is checked and then discarded</li>
              </ul>
              {leaving && !retakingOut && done && <div className="mb-4"><RetakeNotice record={done} base={base} /></div>}
              <DayWindow opens={today.data!.opens_at} late={today.data!.late_after} closes={today.data!.closes_at} />
              <Button size="lg" className="mt-6 w-full" onClick={begin}><ScanFace className="h-5 w-5" />{leaving ? "Start check-out" : "Start check-in"}</Button>
            </Card>
          </motion.div>
        )}

        {(phase === "live" || phase === "sending") && (
          <motion.div key="live" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="grid items-start gap-4 lg:grid-cols-[1fr_20rem]">
            <CameraView videoRef={camera.videoRef} frozen={frozen} scanning={phase === "sending"} progress={faceState === "ok" ? 1 : guide.progress} good={faceState === "ok"} hint={hint} />
            <div className="mx-auto w-full max-w-md space-y-3">
              {camera.error && <p role="alert" className="rounded-2xl bg-rose-50 p-4 text-sm font-medium text-rose-700">{camera.error}</p>}
              <Chip icon={ScanFace} state={faceState} label="Face detection" detail={faceState === "ok" ? "Face captured" : guide.guidance?.faces === 1 ? "Face found" : "Looking for your face"} />
              {needsLocation ? (
                <Chip icon={MapPin} label="Campus geofence"
                  state={refining ? "wait" : geo?.ok ? "ok" : flagged ? "warn" : locationBlocked || (geo && !geo.ok && !geo.allowed) ? "bad" : "wait"}
                  detail={locationBlocked ? location.error
                    : !fix ? "Getting your location…"
                    : geo?.code === "GPS_ACCURACY" ? `Position too rough to verify, ±${Math.round(fix.accuracy)} m`
                    : geo?.distance_m != null ? `${geo.ok ? "Inside" : flagged ? "Outside" : "Not verified"}: ${Math.round(geo.distance_m)} m from college, accurate to ${Math.round(fix.accuracy)} m`
                    : geo?.message ?? "Checking…"} />
              ) : <Badge>Location restriction is off</Badge>}
              {fix && needsLocation && phase === "live" && (
                <div className="flex items-center justify-between gap-3 text-xs text-slate-500">
                  <span>{fix.accuracy > 500 ? "This device only gives a rough position. Use a phone with location set to precise." : refining ? `Getting a sharper fix, now ±${Math.round(fix.accuracy)} m` : `Position accurate to ±${Math.round(fix.accuracy)} m`}</span>
                  <button type="button" className="shrink-0 font-semibold text-brand-600" onClick={() => { setGeo(null); location.start(); }}>Refresh</button>
                </div>
              )}
              {geo && !geo.ok && !geo.allowed && <p className="text-sm text-rose-700">{geo.message}</p>}
              {flagged && <p role="status" className="rounded-2xl border border-amber-200 bg-amber-50 p-3 text-sm font-medium text-amber-800">{geo!.message} You can still record it. It will be marked as outside campus and you can retake it today.</p>}
              {phase === "sending" ? (
                <Button size="lg" className="w-full" loading>Verifying</Button>
              ) : camera.error || locationBlocked ? (
                <>
                  <Button size="lg" className="w-full" onClick={begin}>Retry permissions</Button>
                  {locationBlocked && !camera.error && <Button variant="outline" className="w-full" onClick={submit}>Submit without location</Button>}
                </>
              ) : (
                <Button size="lg" variant={guide.unavailable || flagged ? "primary" : "outline"} className="w-full" disabled={!camera.ready || (needsLocation && (!fix || refining))} onClick={submit}>
                  <Camera className="h-5 w-5" />{refining ? "Improving location…" : flagged ? "Record from outside campus" : "Capture now"}
                </Button>
              )}
              <Button variant="ghost" className="w-full" disabled={phase === "sending"} onClick={() => { camera.stop(); location.stop(); setPhase("intro"); }}>Cancel</Button>
            </div>
          </motion.div>
        )}

        {phase === "success" && record && (
          <motion.div key="success">
            <Result success title={record.check_out_at ? `See you, ${first}!` : `You're in, ${first}!`}>
              <p className="mt-2 font-display text-5xl font-bold tabular-nums text-brand-700">{formatTime(record.check_out_at ?? record.check_in_at)}</p>
              {record.check_out_at && <p className="mt-1 text-slate-500">Total time today <b className="text-navy">{formatDuration(record.worked_minutes)}</b></p>}
              <div className="mt-3"><StatusBadge status={record.status} /></div>
              <dl className="mt-6 grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-xl bg-slate-50 p-3"><dt className="text-slate-500">Distance</dt><dd className="font-bold">{record.distance_m != null ? `${Math.round(record.distance_m)} m` : "—"}</dd></div>
                <div className="rounded-xl bg-slate-50 p-3"><dt className="text-slate-500">Face match</dt><dd className="font-bold">Verified</dd></div>
              </dl>
              <div className="mt-4"><RetakeNotice record={record} base={base} /></div>
              <Link to={home} onClick={() => setPhase("intro")} className={cn(buttonClass({ size: "lg" }), "mt-6 w-full")}>Done</Link>
            </Result>
          </motion.div>
        )}

        {phase === "failed" && (
          <motion.div key="failed">
            <Result success={false} title="Not marked yet">
              <p className="mt-2 font-medium text-slate-700">{failure.message}</p>
              {TIPS[failure.code] && <p className="mt-2 text-sm text-slate-500">{TIPS[failure.code]}</p>}
              <Button size="lg" className="mt-6 w-full" onClick={begin}>Try again</Button>
              <Link to={home} className={cn(buttonClass({ variant: "ghost" }), "mt-2 w-full")}>Back to dashboard</Link>
            </Result>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
