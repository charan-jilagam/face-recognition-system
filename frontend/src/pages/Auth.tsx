import { zodResolver } from "@hookform/resolvers/zod";
import { motion } from "framer-motion";
import { Check, Eye, EyeOff, ScanFace } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";
import { ThemeToggle } from "@/components/Chrome";
import { Button, Field, Input } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import type { Member } from "@/lib/types";

const password = z.string().min(8, "At least 8 characters").max(128).regex(/[A-Za-z]/, "Include a letter").regex(/\d/, "Include a number");

/** A month of the register, with today picked out. Decorative only. */
function Register() {
  return (
    <div className="grid w-full max-w-sm grid-cols-7 gap-2.5" aria-hidden>
      {Array.from({ length: 35 }, (_, i) => {
        const off = i % 7 === 6;
        const today = i === 23;
        return (
          <motion.span key={i} initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.15 + i * 0.018 }}
            className={`grid aspect-square place-items-center rounded-full ${today ? "bg-marigold text-ink ring-4 ring-marigold/30" : off || i > 23 ? "border border-white/20" : "bg-white/15 text-white"}`}>
            {today ? <ScanFace className="h-5 w-5" /> : !off && i < 23 ? <Check className="h-4 w-4" strokeWidth={3} /> : null}
          </motion.span>
        );
      })}
    </div>
  );
}

function Frame({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  const brand = (
    <div className="flex items-center gap-2.5 font-display text-xl font-bold text-white">
      <span className="grid h-10 w-10 place-items-center rounded-[0.7rem] bg-white text-ink"><ScanFace className="h-6 w-6" aria-hidden /></span>CampusPresence
    </div>
  );
  return (
    <div className="relative min-h-dvh bg-surface lg:grid lg:grid-cols-[1.1fr_1fr]">
      <div className="absolute right-4 top-4 z-10"><ThemeToggle /></div>
      <aside className="hidden bg-brand-700 p-12 text-white lg:flex lg:flex-col lg:justify-between xl:p-16">
        {brand}
        <div>
          <Register />
          <h2 className="mt-10 max-w-md text-4xl font-bold leading-[1.1] xl:text-5xl">Your attendance, marked in one look.</h2>
          <p className="mt-4 max-w-sm text-brand-100">Open the app on campus, look at your camera and you're in.</p>
        </div>
        <p className="text-sm text-brand-200">Face data is used only to verify attendance.</p>
      </aside>
      <div className="bg-brand-700 px-6 pb-16 pt-10 lg:hidden">
        {brand}
        <p className="mt-6 max-w-xs font-display text-2xl font-bold leading-snug text-white">Your attendance, marked in one look.</p>
      </div>
      <main className="relative -mt-7 flex justify-center rounded-t-[1.75rem] bg-surface px-6 py-8 lg:mt-0 lg:items-center lg:rounded-none">
        <div className="w-full max-w-sm">
          <h1 className="text-3xl font-bold text-navy">{title}</h1>
          <p className="mb-7 mt-1.5 text-slate-500">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  );
}

export function ForgotPassword() {
  const navigate = useNavigate();
  const [options, setOptions] = useState<{ email_otp: boolean } | null>(null);
  const [identifier, setIdentifier] = useState("");
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { api.get<{ email_otp: boolean }>("/auth/options").then((r) => setOptions(r.data)).catch(() => {}); }, []);

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try { await work(); } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };
  const request = () => run(async () => {
    const { data } = await api.post<{ message: string }>("/auth/otp/request", { identifier });
    setSent(true);
    toast.success(data.message);
  });
  const reset = () => run(async () => {
    const check = password.safeParse(next);
    if (!check.success) return setError(check.error.issues[0].message);
    await api.post("/auth/otp/reset", { identifier, code, new_password: next });
    toast.success("Password updated. Sign in with it now.");
    navigate("/login", { replace: true });
  });

  return (
    <Frame title="Forgot password" subtitle={sent ? "Enter the 6-digit code we emailed you." : "We'll email a one-time code to your registered address."}>
      {options && !options.email_otp ? (
        <p className="rounded-xl bg-amber-50 p-4 text-sm text-amber-800">Email isn't set up on this server. Ask the administrator for a reset link.</p>
      ) : (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void (sent ? reset() : request()); }}>
          <Field label="ID or email"><Input required autoCapitalize="none" autoComplete="username" value={identifier} disabled={sent} onChange={(e) => setIdentifier(e.target.value)} /></Field>
          {sent && <>
            <Field label="Code"><Input required inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} className="text-center font-display text-2xl tracking-[0.5em]" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} /></Field>
            <Field label="New password" hint="8+ characters with a letter and a number"><Input required type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></Field>
          </>}
          {error && <p role="alert" className="rounded-xl bg-rose-50 p-3 text-sm font-medium text-rose-700">{error}</p>}
          <Button type="submit" size="lg" className="w-full" loading={busy}>{sent ? "Set new password" : "Email me a code"}</Button>
          {sent && <button type="button" className="block w-full text-center text-sm font-semibold text-brand-600" onClick={() => { setSent(false); setCode(""); }}>Send a new code</button>}
        </form>
      )}
      <Link to="/login" className="mt-4 block text-center text-sm font-semibold text-brand-600">Back to sign in</Link>
    </Frame>
  );
}

const loginSchema = z.object({ identifier: z.string().trim().min(1, "Enter your ID or email"), password: z.string().min(1, "Enter your password") });

export function Login() {
  const { user, login } = useAuth();
  const location = useLocation();
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const form = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema), defaultValues: { identifier: "", password: "" } });

  if (user) {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from?.startsWith(`/${user.role.toLowerCase()}/`) ? from : homeFor(user.role)} replace />;
  }

  const submit = form.handleSubmit(async (values) => {
    setError("");
    try {
      await login(values.identifier, values.password);
    } catch (e) {
      setError(errorMessage(e));
    }
  });

  return (
    <Frame title="Welcome back" subtitle="Sign in with your college ID or email.">
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field label="ID or email" error={form.formState.errors.identifier?.message}>
          <Input autoComplete="username" autoCapitalize="none" {...form.register("identifier")} />
        </Field>
        <Field label="Password" error={form.formState.errors.password?.message}>
          <span className="relative block">
            <Input type={show ? "text" : "password"} autoComplete="current-password" className="pr-12" {...form.register("password")} />
            <button type="button" className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-slate-400" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}>
              {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </span>
        </Field>
        {error && <p role="alert" className="rounded-xl bg-rose-50 p-3 text-sm font-medium text-rose-700">{error}</p>}
        <Button type="submit" size="lg" className="w-full" loading={form.formState.isSubmitting}>Sign in</Button>
        <Link to="/forgot-password" className="block text-center text-sm font-semibold text-brand-600">Forgot password?</Link>
      </form>
    </Frame>
  );
}

const changeSchema = z
  .object({ current_password: z.string().min(1, "Enter your current password"), new_password: password, confirm: z.string() })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match" });

export function ChangePassword() {
  const { user, setUser, logout } = useAuth();
  const navigate = useNavigate();
  const form = useForm<z.infer<typeof changeSchema>>({ resolver: zodResolver(changeSchema), defaultValues: { current_password: "", new_password: "", confirm: "" } });
  const errors = form.formState.errors;

  const submit = form.handleSubmit(async ({ current_password, new_password }) => {
    try {
      const { data } = await api.post<Member>("/auth/change-password", { current_password, new_password });
      setUser(data);
      toast.success("Password changed.");
      navigate(homeFor(data.role), { replace: true });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  });

  return (
    <Frame title="Change password" subtitle={user?.must_change_password ? "Replace your temporary password to continue." : "Other signed-in devices will be signed out."}>
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field label="Current password" error={errors.current_password?.message}><Input type="password" autoComplete="current-password" {...form.register("current_password")} /></Field>
        <Field label="New password" hint="8+ characters with a letter and a number" error={errors.new_password?.message}><Input type="password" autoComplete="new-password" {...form.register("new_password")} /></Field>
        <Field label="Confirm new password" error={errors.confirm?.message}><Input type="password" autoComplete="new-password" {...form.register("confirm")} /></Field>
        <Button type="submit" size="lg" className="w-full" loading={form.formState.isSubmitting}>Update password</Button>
        <div className="flex justify-between text-sm font-semibold text-brand-600">
          {!user?.must_change_password ? <button type="button" onClick={() => navigate(-1)}>Back</button> : <span />}
          <button type="button" onClick={logout}>Sign out</button>
        </div>
      </form>
    </Frame>
  );
}

const resetSchema = z.object({ new_password: password, confirm: z.string() }).refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match" });

export function ResetPassword() {
  const navigate = useNavigate();
  // The token travels in the URL fragment so it never reaches server logs.
  const token = window.location.hash.slice(1);
  const form = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema), defaultValues: { new_password: "", confirm: "" } });
  const submit = form.handleSubmit(async ({ new_password }) => {
    try {
      await api.post("/auth/reset-password", { token, new_password });
      toast.success("Password updated. Sign in with it now.");
      navigate("/login", { replace: true });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  });
  return (
    <Frame title="Set a new password" subtitle="This link works once and expires after 30 minutes.">
      <form onSubmit={submit} noValidate className="space-y-4">
        <Field label="New password" error={form.formState.errors.new_password?.message}><Input type="password" autoComplete="new-password" {...form.register("new_password")} /></Field>
        <Field label="Confirm new password" error={form.formState.errors.confirm?.message}><Input type="password" autoComplete="new-password" {...form.register("confirm")} /></Field>
        <Button type="submit" size="lg" className="w-full" loading={form.formState.isSubmitting}>Save password</Button>
        <Link to="/login" className="block text-center text-sm font-semibold text-brand-600">Back to sign in</Link>
      </form>
    </Frame>
  );
}
