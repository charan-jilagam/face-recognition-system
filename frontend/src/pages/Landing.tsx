import { motion } from "framer-motion";
import { BarChart3, CalendarOff, CheckCircle2, Mail, MapPin, ScanFace, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { Brand, ThemeToggle } from "@/components/Chrome";
import { buttonClass } from "@/components/ui";
import { homeFor, useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

const POINTS = ["Face recognition sign-in", "Location and radius check", "Login, logout and total hours", "Reports and leave approvals"];

const FEATURES = [
  [ScanFace, "Face verification", "Your face is matched on the college server against your own enrolled template."],
  [MapPin, "Campus geofence", "Check-in and check-out count only inside the radius the college sets."],
  [BarChart3, "Live reports", "Daily, monthly and department views, with CSV export and printing."],
  [CalendarOff, "Leave approvals", "Apply from your phone and get the decision by email."],
  [Mail, "Email updates", "A receipt for every login and logout, and one-time codes for password reset."],
  [ShieldCheck, "Privacy first", "No check-in photos are stored, and location is shared only with consent."],
] as const;

const STEPS = [
  ["Get enrolled", "The administrator records your consent and captures a few views of your face."],
  ["Check in on campus", "Open the app, look at the camera and your login time is saved."],
  ["Check out when you leave", "One more look closes the day and totals your hours."],
];

/** Original campus illustration with the permitted radius drawn around it. */
function Campus() {
  const windows = [0, 1, 2, 3, 4].flatMap((col) => [0, 1, 2].map((row) => [col, row]));
  return (
    <svg viewBox="0 0 440 380" className="w-full" role="img" aria-label="College building inside its attendance radius">
      <defs>
        <linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#dbe6ff" /></linearGradient>
        <linearGradient id="glassPane" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#3f72f5" /><stop offset="1" stopColor="#1b43bd" /></linearGradient>
      </defs>
      <ellipse cx="220" cy="300" rx="196" ry="56" fill="rgb(63 114 245 / 0.14)" />
      <motion.ellipse cx="220" cy="300" rx="196" ry="56" fill="none" stroke="#3f72f5" strokeWidth="2.5" strokeDasharray="8 8"
        initial={{ pathLength: 0, opacity: 0 }} animate={{ pathLength: 1, opacity: 1 }} transition={{ duration: 1.2 }} />
      <path d="M128 132 220 82l92 50Z" fill="#2456e6" />
      <rect x="72" y="150" width="296" height="140" rx="10" fill="url(#wall)" />
      <rect x="150" y="130" width="140" height="160" rx="8" fill="url(#wall)" stroke="#bdd0ff" />
      {windows.filter(([col]) => col !== 2).map(([col, row]) => (
        <rect key={`${col}-${row}`} x={92 + col * 58} y={168 + row * 36} width="26" height="24" rx="4" fill="url(#glassPane)" opacity={0.9} />
      ))}
      <circle cx="220" cy="164" r="17" fill="#fff" stroke="#2456e6" strokeWidth="3" />
      <path d="M220 155v10l7 4" stroke="#2456e6" strokeWidth="3" fill="none" strokeLinecap="round" />
      <rect x="196" y="232" width="48" height="58" rx="24" fill="url(#glassPane)" />
      <motion.g initial={{ y: -14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.7, type: "spring" }}>
        <path d="M352 196c0-20 14-34 32-34s32 14 32 34c0 24-32 52-32 52s-32-28-32-52Z" fill="#2456e6" />
        <circle cx="384" cy="196" r="12" fill="#fff" />
      </motion.g>
    </svg>
  );
}

export default function Landing() {
  const { user } = useAuth();
  const target = user ? homeFor(user.role) : "/login";
  return (
    <div className="mx-auto max-w-6xl px-4 pb-10 sm:px-6">
      <header className="sticky top-0 z-20 py-3">
        <nav className="panel flex items-center gap-3 rounded-2xl px-3 py-2.5 sm:px-4" aria-label="Main">
          <Brand />
          <div className="ml-auto hidden items-center gap-6 text-sm font-medium text-slate-600 md:flex">
            <a href="#features" className="hover:text-brand-600">Features</a>
            <a href="#how" className="hover:text-brand-600">How it works</a>
          </div>
          <div className="ml-auto flex items-center gap-2 md:ml-4">
            <ThemeToggle />
            <Link to={target} className={buttonClass({ size: "sm" })}>{user ? "Dashboard" : "Login"}</Link>
          </div>
        </nav>
      </header>

      <section className="grid items-center gap-8 py-8 lg:grid-cols-2 lg:py-16">
        <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}>
          <h1 className="text-4xl font-bold leading-[1.05] text-navy sm:text-6xl">AI-powered attendance management</h1>
          <p className="mt-5 max-w-md text-lg text-slate-600">Secure, location-based attendance using face recognition for students, faculty and staff.</p>
          <ul className="mt-6 space-y-2.5">
            {POINTS.map((point) => <li key={point} className="flex items-center gap-2.5 font-medium text-slate-700"><CheckCircle2 className="h-5 w-5 text-brand-600" />{point}</li>)}
          </ul>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Link to={target} className={buttonClass({ size: "lg" })}>Get started</Link>
            <a href="#how" className={buttonClass({ size: "lg", variant: "outline" })}>See how it works</a>
          </div>
        </motion.div>
        <div className="panel relative rounded-3xl p-4 sm:p-6">
          <Campus />
          <div className="panel shadow-float absolute left-4 top-4 flex items-center gap-3 rounded-2xl p-3 sm:left-6 sm:top-6">
            <span className="bg-brand-600 grid h-11 w-11 place-items-center rounded-xl text-white"><ScanFace className="h-6 w-6" /></span>
            <p className="text-sm"><b className="block text-navy">Face verified</b><span className="text-slate-500">Within college radius</span></p>
          </div>
        </div>
      </section>

      <section id="features" className="scroll-mt-24 py-8">
        <h2 className="text-3xl font-bold text-navy">Everything the register did, and more</h2>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(([Icon, title, text]) => (
            <article key={title} className="panel rounded-2xl p-5">
              <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand-100 text-brand-600"><Icon className="h-5 w-5" /></span>
              <h3 className="mt-4 text-lg font-bold text-navy">{title}</h3>
              <p className="mt-1 text-sm leading-relaxed text-slate-500">{text}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="how" className="scroll-mt-24 py-8">
        <h2 className="text-3xl font-bold text-navy">How it works</h2>
        <ol className="panel mt-6 grid gap-6 rounded-3xl p-6 md:grid-cols-3">
          {STEPS.map(([title, text], i) => (
            <li key={title}>
              <span className="bg-brand-600 grid h-9 w-9 place-items-center rounded-full font-display font-bold text-white">{i + 1}</span>
              <h3 className="mt-3 text-lg font-bold text-navy">{title}</h3>
              <p className="mt-1 text-sm text-slate-500">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <footer className={cn("mt-6 flex flex-col items-center gap-2 border-t border-slate-200 py-6 text-sm text-slate-500 sm:flex-row sm:justify-between")}>
        <span>CampusPresence</span><span>Face data is used only to verify attendance.</span>
      </footer>
    </div>
  );
}
