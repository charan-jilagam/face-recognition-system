/* shadcn/ui-style primitives: Radix for behaviour, cva + Tailwind for looks. */
import * as Dialog from "@radix-ui/react-dialog";
import { cva, type VariantProps } from "class-variance-authority";
import { AlertTriangle, Inbox, Loader2, X } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type HTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { cn, titleCase } from "@/lib/utils";
import type { Status } from "@/lib/types";

const button = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[0.7rem] font-semibold transition active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary: "bg-brand-600 text-white hover:bg-brand-700",
        outline: "border border-slate-200 bg-surface text-slate-700 shadow-sm backdrop-blur hover:bg-brand-50",
        ghost: "text-slate-600 hover:bg-slate-100",
        danger: "bg-rose-600 text-white hover:bg-rose-700",
      },
      size: { sm: "h-9 px-3 text-sm", md: "h-11 px-4 text-sm", lg: "h-14 px-6 text-base", icon: "h-10 w-10" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button> & { loading?: boolean };

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, loading, disabled, children, type = "button", ...props }, ref) => (
    <button ref={ref} type={type} className={cn(button({ variant, size }), className)} disabled={disabled || loading} {...props}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  ),
);

export const buttonClass = (props: VariantProps<typeof button> = {}) => cn(button(props));

export const Card = ({ className, ...props }: HTMLAttributes<HTMLDivElement>) => (
  <div className={cn("panel rounded-2xl p-5 sm:p-6", className)} {...props} />
);

const control = "h-11 w-full rounded-[0.7rem] border border-slate-200 bg-surface px-3.5 text-base text-slate-800 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100 disabled:bg-slate-50 sm:text-sm";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...props }, ref) => (
  <input ref={ref} className={cn(control, className)} {...props} />
));

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(({ className, ...props }, ref) => (
  <select ref={ref} className={cn(control, "pr-8", className)} {...props} />
));

export const Field = ({ label, error, hint, children, className }: { label: string; error?: string; hint?: string; children: ReactNode; className?: string }) => (
  <div className={cn("block", className)}>
    {/* Hint and error sit outside the label so they are not part of the field's name. */}
    <label className="block">
      <span className="mb-1.5 block text-sm font-semibold text-slate-700">{label}</span>
      {children}
    </label>
    {hint && !error && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    {error && <p role="alert" className="mt-1 text-xs font-medium text-rose-600">{error}</p>}
  </div>
);

const TONES: Record<string, string> = {
  green: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  amber: "bg-amber-50 text-amber-800 ring-amber-600/20",
  red: "bg-rose-50 text-rose-700 ring-rose-600/20",
  blue: "bg-brand-50 text-brand-700 ring-brand-600/20",
  grey: "bg-slate-100 text-slate-600 ring-slate-500/20",
};

export const Badge = ({ tone = "grey", children }: { tone?: keyof typeof TONES; children: ReactNode }) => (
  <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset", TONES[tone])}>{children}</span>
);

export const STATUS_TONE: Record<Status, keyof typeof TONES> = {
  PRESENT: "green", LATE: "amber", ABSENT: "red", REJECTED: "red",
  HOLIDAY: "blue", LEAVE: "blue", WEEKEND: "grey", PENDING: "amber", UPCOMING: "grey", NONE: "grey",
};

export const StatusBadge = ({ status }: { status: Status }) => (
  <Badge tone={STATUS_TONE[status]}>{status === "PENDING" ? "Not marked yet" : status === "NONE" ? "—" : titleCase(status)}</Badge>
);

/** Initials on a colour picked from the name, so people are easy to tell apart. */
export function Avatar({ name, className }: { name: string; className?: string }) {
  const tints = ["bg-brand-100 text-brand-700", "bg-amber-100 text-amber-800", "bg-emerald-100 text-emerald-800", "bg-violet-100 text-violet-800", "bg-sky-100 text-sky-800"];
  const words = name.replace(/^(Dr|Mr|Mrs|Ms|Prof)\.?\s+/i, "").trim().split(/\s+/);
  const initials = (words[0]?.[0] ?? "") + (words.length > 1 ? words[words.length - 1][0] : "");
  const tint = tints[[...name].reduce((sum, c) => sum + c.charCodeAt(0), 0) % tints.length];
  return <span aria-hidden className={cn("grid h-10 w-10 shrink-0 place-items-center rounded-full font-display text-sm font-bold", tint, className)}>{initials.toUpperCase()}</span>;
}

export const Skeleton = ({ className }: { className?: string }) => (
  <div className={cn("animate-pulse rounded-xl bg-slate-200/70", className)} />
);

export const PageSkeleton = () => (
  <div className="space-y-4" role="status" aria-label="Loading">
    <Skeleton className="h-8 w-48" />
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
    <Skeleton className="h-72" />
  </div>
);

export const EmptyState = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="flex flex-col items-center px-6 py-12 text-center">
    <span className="mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-brand-50 text-brand-600"><Inbox className="h-7 w-7" aria-hidden /></span>
    <p className="font-bold text-slate-800">{title}</p>
    {children && <div className="mt-1 max-w-sm text-sm text-slate-500">{children}</div>}
  </div>
);

export const ErrorState = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <Card className="flex flex-col items-center gap-3 py-10 text-center" role="alert">
    <AlertTriangle className="h-8 w-8 text-rose-500" aria-hidden />
    <p className="text-sm text-slate-600">{message}</p>
    {onRetry && <Button variant="outline" size="sm" onClick={onRetry}>Try again</Button>}
  </Card>
);

export const PageHeader = ({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) => (
  <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
    <div>
      <h1 className="text-[1.75rem] font-bold leading-tight text-navy">{title}</h1>
      {subtitle && <p className="mt-0.5 text-sm text-slate-500">{subtitle}</p>}
    </div>
    {actions && <div className="no-print flex flex-wrap gap-2">{actions}</div>}
  </div>
);

/** A dialog that becomes a bottom sheet on phones. */
export function Modal({ open, onClose, title, description, children, wide }: { open: boolean; onClose: () => void; title: string; description?: string; children: ReactNode; wide?: boolean }) {
  return (
    <Dialog.Root open={open} onOpenChange={(value) => !value && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-sm" />
        <Dialog.Content
          aria-describedby={undefined}
          className={cn("fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] overflow-y-auto rounded-t-3xl panel shadow-float p-5 sm:inset-auto sm:left-1/2 sm:top-1/2 sm:w-[calc(100%-2rem)] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-3xl sm:p-6", wide ? "sm:max-w-3xl" : "sm:max-w-lg")}
        >
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <Dialog.Title className="text-lg font-extrabold text-slate-900">{title}</Dialog.Title>
              {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
            </div>
            <Dialog.Close className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100" aria-label="Close"><X className="h-5 w-5" /></Dialog.Close>
          </div>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function ConfirmDialog({ open, title, message, confirmLabel = "Confirm", danger, busy, onConfirm, onClose }: {
  open: boolean; title: string; message: string; confirmLabel?: string; danger?: boolean; busy?: boolean; onConfirm: () => void; onClose: () => void;
}) {
  return (
    <Modal open={open} onClose={onClose} title={title}>
      <p className="text-sm text-slate-600">{message}</p>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="outline" onClick={onClose}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} loading={busy} onClick={onConfirm}>{confirmLabel}</Button>
      </div>
    </Modal>
  );
}
