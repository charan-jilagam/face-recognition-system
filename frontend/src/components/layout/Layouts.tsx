import { motion } from "framer-motion";
import {
  BarChart3, Building2, CalendarDays, CalendarOff, Radio, Zap, ClipboardCheck, GraduationCap, History, LayoutDashboard, LogOut, MapPin,
  Menu, MapPinOff, ScanFace, ScrollText, Settings, UserCog, UserRound, Users, Briefcase, KeyRound, X, type LucideIcon,
} from "lucide-react";
import { Suspense, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { cn, titleCase } from "@/lib/utils";
import { Avatar, PageSkeleton } from "../ui";
import { Brand, Dropdown, iconButton, menuItem, ThemeToggle } from "../Chrome";
import { NotificationBell } from "../NotificationBell";
import { DutyTracker } from "../DutyTracker";

interface Item { to: string; label: string; icon: LucideIcon; short?: string }

const ADMIN_NAV: Item[] = [
  { to: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "students", label: "Students", icon: GraduationCap },
  { to: "faculty", label: "Faculty", icon: Users },
  { to: "staff", label: "Non-Teaching Staff", icon: Briefcase },
  { to: "departments", label: "Departments", icon: Building2 },
  { to: "enrollment", label: "Face Enrollment", icon: ScanFace },
  { to: "attendance", label: "Attendance Management", icon: ClipboardCheck },
  { to: "leaves", label: "Leave Requests", icon: CalendarOff },
  { to: "live", label: "Live Location", icon: Radio },
  { to: "outside", label: "Outside Campus", icon: MapPinOff },
  { to: "location", label: "Location & Geofence", icon: MapPin },
  { to: "reports", label: "Reports", icon: BarChart3 },
  { to: "users", label: "User Management", icon: UserCog },
  { to: "audit-logs", label: "Audit Logs", icon: ScrollText },
  { to: "settings", label: "Settings", icon: Settings },
];

const portalNav = (profileLabel: string): Item[] => [
  { to: "dashboard", label: "Dashboard", icon: LayoutDashboard, short: "Home" },
  { to: "history", label: "My Attendance", icon: History, short: "History" },
  { to: "attendance", label: "Mark Attendance", icon: ScanFace, short: "Mark" },
  { to: "calendar", label: "Attendance Calendar", icon: CalendarDays, short: "Calendar" },
  { to: "leave", label: "Leave", icon: CalendarOff },
  { to: "profile", label: profileLabel, icon: UserRound, short: "Profile" },
];

const ADMIN_GROUPS: [string, string[]][] = [
  ["", ["dashboard"]],
  ["People", ["students", "faculty", "staff", "departments", "enrollment"]],
  ["Attendance", ["attendance", "leaves", "live", "outside", "location", "reports"]],
  ["System", ["users", "audit-logs", "settings"]],
];

function SideNav({ items, admin, onNavigate }: { items: Item[]; admin: boolean; onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const base = `/${user!.role.toLowerCase()}`;
  const idle = admin ? "text-slate-300 hover:bg-white/10 hover:text-white" : "text-slate-600 hover:bg-brand-50 hover:text-navy";
  const row = "flex items-center gap-3 rounded-[0.7rem] px-3 py-2 text-sm font-medium transition-colors";
  const link = ({ to, label, icon: Icon }: Item) => (
    <NavLink key={to} to={`${base}/${to}`} onClick={onNavigate}
      className={({ isActive }) => cn(row, isActive ? "bg-brand-600 font-semibold text-white" : idle)}>
      <Icon className="h-[18px] w-[18px]" aria-hidden />{label}
    </NavLink>
  );
  return (
    <div className={cn("flex h-full flex-col", admin ? "bg-[#101c3d] text-white" : "border-r border-slate-200/70 bg-surface")}>
      <div className="px-5 py-5"><Brand inverted={admin} /></div>
      <nav className="flex-1 overflow-y-auto px-3 pb-3" aria-label="Main">
        {admin
          ? ADMIN_GROUPS.map(([group, keys]) => (
              <div key={group} className="mb-3 space-y-0.5">
                {group && <p className="px-3 pb-1 pt-1 text-xs text-slate-500">{group}</p>}
                {items.filter((item) => keys.includes(item.to)).map(link)}
              </div>
            ))
          : <div className="space-y-1">{items.map(link)}</div>}
        <NavLink to="/change-password" onClick={onNavigate} className={cn(row, idle)}>
          <KeyRound className="h-[18px] w-[18px]" aria-hidden />Change Password
        </NavLink>
      </nav>
      <div className={cn("flex items-center gap-3 border-t p-4", admin ? "border-white/10" : "border-slate-200/70")}>
        <Avatar name={user!.name} />
        <div className="min-w-0 flex-1">
          <p className={cn("truncate text-sm font-semibold", admin ? "text-white" : "text-navy")}>{user!.name}</p>
          <p className="truncate text-xs text-slate-400">{titleCase(user!.role)}, {user!.code}</p>
        </div>
        <button onClick={logout} aria-label="Sign out" title="Sign out" className={cn("rounded-lg p-2", idle)}><LogOut className="h-[18px] w-[18px]" aria-hidden /></button>
      </div>
    </div>
  );
}

function Shell({ items, bottomNav }: { items: Item[]; bottomNav?: boolean }) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const { user } = useAuth();
  const base = `/${user!.role.toLowerCase()}`;
  const todayLabel = new Intl.DateTimeFormat("en-IN", { weekday: "long", day: "numeric", month: "long", timeZone: "Asia/Kolkata" }).format(new Date());
  return (
    <div className="min-h-dvh lg:pl-64">
      <aside className="no-print fixed inset-y-0 left-0 z-20 hidden w-64 lg:block"><SideNav items={items} admin={!bottomNav} /></aside>

      <header className="no-print sticky top-0 z-30 flex items-center gap-2 border-b border-slate-200/70 bg-surface/95 px-4 py-3 sm:px-6 lg:border-0 lg:bg-canvas/95 lg:px-8">
        <button className={cn(iconButton, "lg:hidden")} aria-label="Open menu" onClick={() => setOpen(true)}><Menu className="h-5 w-5" /></button>
        <div className="min-w-0 lg:hidden [&>div>span:first-child]:hidden [&>div>span:last-child]:block [&>div>span:last-child]:truncate max-[24rem]:[&>div>span:last-child]:text-[15px]"><Brand /></div>
        <p className="hidden text-sm text-slate-500 lg:block">{todayLabel}</p>
        <div className="ml-auto flex items-center gap-2">
          <div className="max-[27rem]:hidden"><QuickActions /></div>
          <NotificationBell />
          <ThemeToggle />
          <ProfileMenu />
        </div>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button className="absolute inset-0 bg-ink/50" aria-label="Close menu" onClick={() => setOpen(false)} />
          <motion.div initial={{ x: -280 }} animate={{ x: 0 }} className="relative h-full w-72 max-w-[85vw]">
            <SideNav items={items} admin={!bottomNav} onNavigate={() => setOpen(false)} />
            <button className="absolute right-3 top-6 rounded-lg p-1 text-slate-400" aria-label="Close menu" onClick={() => setOpen(false)}><X className="h-5 w-5" /></button>
          </motion.div>
        </div>
      )}

      <main className={cn("mx-auto max-w-7xl px-4 pb-8 pt-1 sm:px-6 lg:px-8", bottomNav && "pb-28 lg:pb-8")}>
        <motion.div key={pathname} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
          {bottomNav && user!.role !== "STUDENT" && <DutyTracker />}
          <Suspense fallback={<PageSkeleton />}><Outlet /></Suspense>
        </motion.div>
      </main>

      {bottomNav && (
        <nav aria-label="Quick" className="no-print fixed inset-x-0 bottom-0 panel shadow-float z-20 grid grid-cols-5 rounded-t-2xl px-1 pb-[env(safe-area-inset-bottom)] shadow-[0_-6px_20px_-12px_rgb(15_23_42/0.2)] lg:hidden">
          {items.filter((item) => item.short).map(({ to, short, icon: Icon }) => (
            <NavLink key={to} to={`${base}/${to}`}
              className={({ isActive }) => cn("flex flex-col items-center gap-1 py-2 text-[11px] font-semibold", isActive ? "text-brand-600" : "text-slate-400")}>
              {to === "attendance"
                ? <span className="bg-brand-600 -mt-7 grid h-14 w-14 place-items-center rounded-full text-white ring-4 ring-white dark:ring-ink"><Icon className="h-7 w-7" aria-hidden /></span>
                : <Icon className="h-6 w-6" aria-hidden />}
              {short}
            </NavLink>
          ))}
        </nav>
      )}
    </div>
  );
}

const quickLinks = (role: string): [string, string, LucideIcon][] => role === "ADMIN"
    ? [["students", "Add a student", GraduationCap], ["attendance?manual=1", "Add attendance", ClipboardCheck], ["leaves", "Review leave", CalendarOff], ["location", "Location settings", MapPin], ["reports", "View reports", BarChart3]]
    : [["attendance", "Check in or out", ScanFace], ["leave", "Apply for leave", CalendarOff], ["history", "My attendance", History]];

function QuickActions() {
  const { user } = useAuth();
  const base = `/${user!.role.toLowerCase()}`;
  const actions = quickLinks(user!.role);
  return (
    <Dropdown label="Quick actions" trigger={<Zap className="h-[18px] w-[18px]" />}>
      {(close) => actions.map(([to, label, Icon]) => (
        <Link key={to} to={`${base}/${to}`} onClick={close} className={menuItem}><Icon className="h-4 w-4" />{label}</Link>
      ))}
    </Dropdown>
  );
}

function ProfileMenu() {
  const { user, logout } = useAuth();
  const base = `/${user!.role.toLowerCase()}`;
  return (
    <Dropdown label="Your account" triggerClass="rounded-full" trigger={<Avatar name={user!.name} />}>
      {(close) => (
        <>
          <div className="border-b border-slate-100 px-3 pb-3 pt-1">
            <p className="truncate text-sm font-semibold text-navy">{user!.name}</p>
            <p className="truncate text-xs text-slate-500">{user!.email}</p>
          </div>
          {user!.role !== "ADMIN" && <Link to={`${base}/profile`} onClick={close} className={menuItem}><UserRound className="h-4 w-4" />My profile</Link>}
          {quickLinks(user!.role).map(([to, label, Icon]) => <Link key={to} to={`${base}/${to}`} onClick={close} className={cn(menuItem, "min-[27rem]:hidden")}><Icon className="h-4 w-4" />{label}</Link>)}
          <Link to="/change-password" onClick={close} className={menuItem}><KeyRound className="h-4 w-4" />Change password</Link>
          <button onClick={logout} className={menuItem}><LogOut className="h-4 w-4" />Sign out</button>
        </>
      )}
    </Dropdown>
  );
}

export const AdminLayout = () => <Shell items={ADMIN_NAV} />;
export const StudentLayout = () => <Shell items={portalNav("Profile")} bottomNav />;
export const EmployeeLayout = () => <Shell items={portalNav("My Profile")} bottomNav />;
export const FacultyLayout = () => <Shell items={[...portalNav("My Profile"), { to: "outside", label: "Outside Campus", icon: MapPinOff }]} bottomNav />;
