// App-level building blocks. Same API as before; now built on shadcn/ui primitives (MIT, see THIRD_PARTY_NOTICES.md).
import type { ComponentProps, ReactNode } from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { ApiError } from "../services/api";
import { cn } from "../lib/utils";
import { Button as ShButton } from "./ui/button";
import { Card as ShCard } from "./ui/card";
import { Badge as ShBadge } from "./ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { Table, TableCell, TableHead } from "./ui/table";

type Variant = "primary" | "secondary" | "danger" | "ghost";
const VARIANT_MAP = { primary: "default", secondary: "outline", danger: "destructive", ghost: "ghost" } as const;

export function Button({ variant = "primary", ...p }: Omit<ComponentProps<typeof ShButton>, "variant"> & { variant?: Variant }) {
  return <ShButton variant={VARIANT_MAP[variant]} {...p} />;
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  // shadcn's Card adds its own vertical padding and gap; callers here control spacing themselves.
  return <ShCard className={cn("gap-0 rounded-md py-0 shadow-[var(--shadow-sm)]", className)}>{children}</ShCard>;
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
      <h2 className="text-lg font-semibold sm:text-xl">{title}</h2>
      {children && <div className="flex flex-wrap gap-2 [&>*]:flex-1 sm:[&>*]:flex-none">{children}</div>}
    </div>
  );
}

const TONES = {
  neutral: "bg-muted text-foreground",
  success: "bg-[var(--success-bg)] text-success",
  warning: "bg-[var(--warning-bg)] text-warning",
  danger: "bg-[var(--danger-bg)] text-destructive",
};
export function Badge({ tone = "neutral", children }: { tone?: keyof typeof TONES; children: ReactNode }) {
  return <ShBadge variant="secondary" className={cn("rounded font-medium", TONES[tone])}>{children}</ShBadge>;
}
export function StatusBadge({ status }: { status: string }) {
  const tone = status === "completed" ? "success" : status === "failed" ? "danger" : status === "cancelled" || status === "cancelling" ? "warning" : "neutral";
  return <Badge tone={tone}>{status}</Badge>;
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return <div role="status" className="flex items-center gap-2 p-6 text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />{label}</div>;
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <Card className="flex flex-col items-center gap-2 p-6 text-center sm:p-8">
      <Inbox className="h-8 w-8 text-muted-foreground" aria-hidden />
      <h3 className="font-medium">{title}</h3>
      {children && <p className="max-w-md text-sm text-muted-foreground">{children}</p>}
      {action}
    </Card>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const unreachable = error instanceof ApiError && error.status === 0;
  const message = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <Card className="flex flex-wrap items-start gap-3 border-destructive p-4">
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-destructive" aria-hidden />
      <div role="alert" className="min-w-0 flex-1 basis-48 text-sm">
        <p className="font-medium">{unreachable ? "Backend unavailable" : "Request failed"}</p>
        <p className="text-muted-foreground">{message}</p>
      </div>
      {onRetry && <Button variant="secondary" onClick={onRetry}>Retry</Button>}
    </Card>
  );
}

/** Controlled dialog (focus trap, Escape to close, scroll lock come from Radix). */
export function Modal({ open, onClose, title, description, children }: { open: boolean; onClose: () => void; title: string; description?: string; children: ReactNode }) {
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="max-h-[90dvh] w-[calc(100vw-1.5rem)] max-w-3xl overflow-y-auto overflow-x-hidden p-4 sm:max-h-[85dvh] sm:w-[95vw] sm:p-6">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description ? <DialogDescription>{description}</DialogDescription> : <DialogDescription className="sr-only">{title}</DialogDescription>}
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}

export const Th = ({ children, className }: { children?: ReactNode; className?: string }) => <TableHead scope="col" className={cn("px-3 font-medium text-muted-foreground", className)}>{children}</TableHead>;
export const Td = ({ children, className = "" }: { children?: ReactNode; className?: string }) => <TableCell className={cn("px-3 py-2 align-top whitespace-normal", className)}>{children}</TableCell>;
export const TableWrap = ({ children }: { children: ReactNode }) => <Table className="min-w-[560px] sm:min-w-0">{children}</Table>;

/** Tailwind classes for text inputs and selects: full width on phones, natural width from sm up. */
export const FIELD = "w-full rounded-md border border-[var(--border-strong)] bg-card px-3 py-2 text-sm sm:w-auto";

/** Card-per-row list for phones. Pair with a table that carries "hidden md:block" so each row is shown once. */
export const MobileList = ({ children, label }: { children: ReactNode; label: string }) => <ul aria-label={label} className="divide-y divide-border md:hidden">{children}</ul>;
export const DesktopOnly = ({ children }: { children: ReactNode }) => <div className="hidden md:block">{children}</div>;
