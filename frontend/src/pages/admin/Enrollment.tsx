import { Camera, Check, RotateCcw, ScanFace, Search, Trash2, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CameraView, useFaceGuide } from "@/components/FaceCamera";
import type { Kind } from "@/components/MemberDialogs";
import { Badge, Button, Card, ConfirmDialog, EmptyState, Input, PageHeader, Select } from "@/components/ui";
import { api, errorBody, errorMessage, get } from "@/lib/api";
import { grabFrame, useCamera } from "@/lib/camera";
import type { Member, Page } from "@/lib/types";
import { useQuery } from "@/lib/useQuery";
import { cn } from "@/lib/utils";

interface Step { angle: string; pose: "front" | "left" | "right"; title: string; optional?: boolean }

const STEPS: Step[] = [
  { angle: "front", pose: "front", title: "Look straight" },
  { angle: "left_30", pose: "left", title: "Turn slightly left" },
  { angle: "right_30", pose: "right", title: "Turn slightly right" },
  { angle: "left_45", pose: "left", title: "A bit more to the left", optional: true },
  { angle: "right_45", pose: "right", title: "A bit more to the right", optional: true },
];

export default function Enrollment() {
  const [params] = useSearchParams();
  const [kind, setKind] = useState<Kind>((params.get("kind") as Kind) || "students");
  const [q, setQ] = useState("");
  const [person, setPerson] = useState<Member | null>(null);
  const [consent, setConsent] = useState(false);
  const [shots, setShots] = useState<Record<string, { blob: Blob; url: string }>>({});
  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);
  const camera = useCamera();
  const list = useQuery(() => get<Page<Member>>(`/${kind}`, { q: q || undefined, active: true, page_size: 50 }), [kind, q]);

  const select = (member: Member | null) => {
    camera.stop();
    setPerson(member);
    setShots({});
    setStep(0);
    setConsent(false);
    setProblems([]);
  };

  useEffect(() => {
    const id = params.get("user");
    if (id) get<Member>(`/${params.get("kind") || "students"}/${id}`).then(setPerson).catch(() => {});
  }, [params]);

  const current = STEPS[step];
  const capture = async (angle = current.angle) => {
    const blob = await grabFrame(camera.videoRef.current, 1280);
    if (!blob) return;
    const next = { ...shots, [angle]: { blob, url: URL.createObjectURL(blob) } };
    setShots(next);
    const remaining = STEPS.findIndex((s) => !next[s.angle]);
    if (remaining === -1) camera.stop();
    else setStep(remaining);
  };
  const guide = useFaceGuide(camera.videoRef, camera.ready && Boolean(current) && !shots[current.angle], current.pose, () => void capture());

  const count = Object.keys(shots).length;
  const enough = STEPS.filter((s) => !s.optional).every((s) => shots[s.angle]);

  const addFiles = (files: FileList | null) => {
    const next = { ...shots };
    const free = STEPS.filter((s) => !next[s.angle]);
    Array.from(files ?? []).slice(0, free.length).forEach((file, i) => (next[free[i].angle] = { blob: file, url: URL.createObjectURL(file) }));
    setShots(next);
  };

  const submit = async () => {
    setBusy(true);
    setProblems([]);
    const form = new FormData();
    Object.entries(shots).forEach(([angle, s]) => form.append("files", s.blob, `${angle}.jpg`));
    form.append("consent", String(consent));
    form.append("replace", String(person!.face_enrolled));
    try {
      const { data } = await api.post<{ enrolled: number }>(`/face/enroll/${person!.id}`, form);
      toast.success(`Enrolled ${data.enrolled} images for ${person!.name}`);
      select(null);
      void list.reload();
    } catch (e) {
      setProblems((errorBody(e).results ?? []).filter((r) => r.status !== "SUCCESS").map((r) => `${r.angle}: ${r.reason}`));
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    try {
      await api.delete(`/face/${person!.id}`);
      toast.success("Face data deleted");
      setConfirmDelete(false);
      select(null);
      void list.reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  return (
    <>
      <PageHeader title="Face enrollment" subtitle="Capture front and angled views. Photos are converted to templates and discarded." />
      <div className="grid items-start gap-4 lg:grid-cols-[20rem_1fr]">
        <Card className={cn("space-y-3", person && "hidden lg:block")}>
          <Select aria-label="Member type" value={kind} onChange={(e) => { setKind(e.target.value as Kind); select(null); }}>
            <option value="students">Students</option><option value="faculty">Faculty</option><option value="staff">Non-teaching staff</option>
          </Select>
          <div className="relative">
            <Search className="absolute left-3 top-3.5 h-4 w-4 text-slate-400" aria-hidden />
            <Input className="pl-9" placeholder="Search name or ID" aria-label="Search" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <ul className="max-h-[28rem] space-y-1 overflow-y-auto">
            {list.data?.items.map((m) => (
              <li key={m.id}>
                <button onClick={() => select(m)} className={cn("flex w-full items-center justify-between gap-2 rounded-xl p-3 text-left text-sm", person?.id === m.id ? "bg-brand-50" : "hover:bg-slate-50")}>
                  <span className="min-w-0"><b className="block truncate">{m.name}</b><span className="text-xs text-slate-500">{m.code}</span></span>
                  {m.face_enrolled ? <Badge tone="green">Enrolled</Badge> : <Badge tone="amber">Pending</Badge>}
                </button>
              </li>
            ))}
            {list.data?.items.length === 0 && <li className="p-4 text-center text-sm text-slate-500">No matching members</li>}
          </ul>
        </Card>

        {!person ? (
          <Card><EmptyState title="Select a person">Choose who you are enrolling from the list.</EmptyState></Card>
        ) : (
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div><p className="text-lg font-extrabold">{person.name}</p><p className="text-sm text-slate-500">{person.code}</p></div>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" className="lg:hidden" onClick={() => select(null)}>Change person</Button>
                {person.face_enrolled && <Button variant="outline" size="sm" className="text-rose-600" onClick={() => setConfirmDelete(true)}><Trash2 className="h-4 w-4" />Delete face data</Button>}
              </div>
            </div>
            {person.face_enrolled && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800">Already enrolled. Saving replaces the existing templates.</p>}
            <label className="flex items-start gap-3 rounded-xl border border-slate-200 bg-surface p-3 text-sm">
              <input type="checkbox" className="mt-0.5 h-5 w-5 accent-brand-600" checked={consent} onChange={(e) => { setConsent(e.target.checked); if (!e.target.checked) camera.stop(); }} />
              <span>{person.name} has given informed consent for face templates to be stored and used for attendance, and knows they can withdraw it at any time.</span>
            </label>

            <div className="grid gap-4 xl:grid-cols-[1fr_14rem]">
              <div>
                <div className={camera.ready ? "" : "hidden"}>
                  <CameraView videoRef={camera.videoRef} progress={guide.progress} good={guide.progress > 0}
                    arrow={current.pose === "front" ? undefined : current.pose}
                    hint={guide.guidance?.hint ?? (guide.guidance && guide.guidance.pose !== current.pose ? current.title : guide.progress ? "Hold still…" : current.title)} />
                  <div className="mt-3 flex flex-wrap justify-center gap-2">
                    <Button onClick={() => capture()}><Camera className="h-4 w-4" />Capture</Button>
                    {current.optional && enough && <Button variant="outline" onClick={camera.stop}>Skip extra shots</Button>}
                  </div>
                </div>
                {!camera.ready && (
                  <div className="flex flex-col items-center gap-3 rounded-2xl bg-slate-50 p-8 text-center">
                    <ScanFace className="h-12 w-12 text-brand-600" />
                    {camera.error && <p role="alert" className="text-sm font-medium text-rose-600">{camera.error}</p>}
                    <Button disabled={!consent || count === STEPS.length} onClick={() => void camera.start()}><Camera className="h-4 w-4" />Open camera</Button>
                    <label className={cn("flex cursor-pointer items-center gap-2 text-sm font-semibold text-brand-600", !consent && "pointer-events-none opacity-40")}>
                      <Upload className="h-4 w-4" />Or upload photos (front first)
                      <input type="file" multiple accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={!consent} onChange={(e) => addFiles(e.target.files)} />
                    </label>
                  </div>
                )}
              </div>
              <ol className="grid grid-cols-5 gap-2 xl:grid-cols-1">
                {STEPS.map((s, i) => (
                  <li key={s.angle}>
                    <button onClick={() => { setStep(i); setShots(({ [s.angle]: _, ...rest }) => rest); }} disabled={!camera.ready && !shots[s.angle]}
                      className={cn("flex w-full flex-col items-center gap-2 rounded-xl border p-2 text-center text-xs font-semibold xl:flex-row xl:text-left", i === step && camera.ready ? "border-brand-500 bg-brand-50" : "border-slate-200")}>
                      {shots[s.angle]
                        ? <img src={shots[s.angle].url} alt={s.title} className="h-12 w-12 rounded-lg object-cover" />
                        : <span className="grid h-12 w-12 place-items-center rounded-lg bg-slate-100 text-slate-400">{i + 1}</span>}
                      <span className="hidden xl:block">{s.title}{s.optional && <span className="block font-normal text-slate-400">optional</span>}</span>
                      {shots[s.angle] && <Check className="ml-auto hidden h-4 w-4 text-emerald-600 xl:block" />}
                    </button>
                  </li>
                ))}
              </ol>
            </div>
            {problems.length > 0 && <ul role="alert" className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
            <div className="flex justify-end gap-2">
              {count > 0 && <Button variant="ghost" onClick={() => { setShots({}); setStep(0); }}><RotateCcw className="h-4 w-4" />Retake all</Button>}
              <Button disabled={!consent || !enough} loading={busy} onClick={submit}>Save enrollment ({count})</Button>
            </div>
          </Card>
        )}
      </div>
      <ConfirmDialog open={confirmDelete} danger title="Delete face data?" confirmLabel="Delete"
        message={`${person?.name ?? ""} will not be able to mark attendance until enrolled again.`} onClose={() => setConfirmDelete(false)} onConfirm={remove} />
    </>
  );
}
