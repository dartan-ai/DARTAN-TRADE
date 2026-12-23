"use client";

import { AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, LoaderCircle } from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef } from "react";
import type { Side, Timeframe, Trend } from "@/lib/types";
import { TIMEFRAMES } from "@/lib/types";

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

export function Page({ title, intro, actions, children }: { title: string; intro?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-[1760px] space-y-4 p-4 lg:p-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{title}</h1>
          {intro && <p className="mt-1 max-w-[75ch] text-sm text-soft">{intro}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

export function Panel({
  title, aside, children, className, flush,
}: { title?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string; flush?: boolean }) {
  return (
    <section className={cx("min-w-0 rounded border border-line bg-panel", className)}>
      {title && (
        <div className="flex min-h-11 flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-line px-4 py-2">
          <h2 className="text-sm font-semibold">{title}</h2>
          {aside && <div className="flex items-center gap-2 text-xs text-faint">{aside}</div>}
        </div>
      )}
      <div className={flush ? "" : "p-4"}>{children}</div>
    </section>
  );
}

const VARIANTS = {
  primary: "bg-info-deep text-white hover:bg-[#2a6fca]",
  buy: "bg-[#12805e] text-white hover:bg-[#169670]",
  danger: "bg-[#b8343c] text-white hover:bg-[#cc4048]",
  outline: "border border-line text-ink hover:bg-raised",
  quiet: "text-soft hover:bg-raised hover:text-ink",
};

export function Button({
  variant = "outline", busy, small, className, children, ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANTS; busy?: boolean; small?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={rest.disabled || busy}
      className={cx(
        "inline-flex items-center justify-center gap-1.5 rounded-sm font-medium transition-colors disabled:opacity-45",
        small ? "h-7 px-2.5 text-xs" : "h-9 px-3.5 text-sm",
        VARIANTS[variant],
        className,
      )}
    >
      {busy && <LoaderCircle className="size-3.5 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Field({ label, hint, error, children }: { label: string; hint?: ReactNode; error?: string | null; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-soft">
        {label}
      </label>
      {children(id)}
      {error ? <p className="mt-1 text-xs text-down">{error}</p> : hint ? <p className="mt-1 text-xs text-faint">{hint}</p> : null}
    </div>
  );
}

export function Notice({ kind = "info", children, action }: { kind?: "info" | "warning" | "error"; children: ReactNode; action?: ReactNode }) {
  const styles = { info: "border-info/40 bg-info/8", warning: "border-caution/45 bg-caution/8", error: "border-down/45 bg-down/8" };
  const tint = { info: "text-info", warning: "text-caution", error: "text-down" };
  return (
    <div role={kind === "error" ? "alert" : undefined} className={cx("flex items-start gap-2.5 rounded border px-3 py-2.5 text-sm", styles[kind])}>
      <AlertTriangle className={cx("mt-0.5 size-4 shrink-0", tint[kind])} aria-hidden />
      <div className="min-w-0 flex-1">{children}</div>
      {action}
    </div>
  );
}

export function Loading({ label = "Cargando" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 p-8 text-sm text-faint">
      <LoaderCircle className="size-4 animate-spin" aria-hidden />
      {label}
    </div>
  );
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-8 text-center text-sm text-soft">
      <p className="max-w-[52ch]">{children}</p>
      {action}
    </div>
  );
}

interface Q<T> {
  data: T | undefined;
  error: Error | null;
  isPending: boolean;
  refetch: () => unknown;
}

/** Los tres estados de cualquier consulta. Un error con datos previos los conserva y avisa. */
export function Result<T>({ of, children }: { of: Q<T>; children: (data: T) => ReactNode }) {
  if (of.data !== undefined)
    return (
      <>
        {of.error && (
          <div className="p-2">
            <Notice kind="warning">Datos sin actualizar. {of.error.message}</Notice>
          </div>
        )}
        {children(of.data)}
      </>
    );
  if (of.error)
    return (
      <div className="p-4">
        <Notice kind="error" action={<Button small onClick={() => of.refetch()}>Reintentar</Button>}>
          {of.error.message}
        </Notice>
      </div>
    );
  return <Loading />;
}

const TREND = {
  up: { icon: ArrowUpRight, cls: "text-up", text: "Alcista" },
  down: { icon: ArrowDownRight, cls: "text-down", text: "Bajista" },
  range: { icon: ArrowRight, cls: "text-soft", text: "Lateral" },
};

export function TrendTag({ direction, children }: { direction: Trend | null; children?: ReactNode }) {
  if (!direction) return <span className="text-faint">Sin datos</span>;
  const t = TREND[direction];
  return (
    <span className={cx("inline-flex items-center gap-1", t.cls)}>
      <t.icon className="size-3.5 shrink-0" aria-hidden />
      {children ?? t.text}
    </span>
  );
}

export function SideTag({ side }: { side: Side }) {
  return <TrendTag direction={side === "long" ? "up" : "down"}>{side === "long" ? "Señal alcista" : "Señal bajista"}</TrendTag>;
}

export function TimeframePicker({ value, onChange, options = TIMEFRAMES }: { value: Timeframe; onChange: (t: Timeframe) => void; options?: Timeframe[] }) {
  return (
    <div role="group" aria-label="Temporalidad" className="flex overflow-x-auto rounded-sm border border-line">
      {options.map((t) => (
        <button
          key={t}
          type="button"
          aria-pressed={t === value}
          onClick={() => onChange(t)}
          className={cx("h-8 min-w-9 px-2 text-xs", t === value ? "bg-info-deep font-semibold text-white" : "text-soft hover:bg-raised hover:text-ink")}
        >
          {t}
        </button>
      ))}
    </div>
  );
}

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cx("relative h-5 w-9 shrink-0 rounded-full border transition-colors disabled:opacity-40", checked ? "border-info-deep bg-info-deep" : "border-line bg-raised")}
    >
      <span className={cx("absolute top-0.5 size-3.5 rounded-full bg-ink transition-[left]", checked ? "left-[1.1rem]" : "left-0.5")} />
    </button>
  );
}

export function Stat({ label, value, sub, className }: { label: string; value: ReactNode; sub?: ReactNode; className?: string }) {
  return (
    <div className={cx("figures min-w-0", className)}>
      <div className="text-xs text-faint">{label}</div>
      <div className="mt-0.5 text-lg font-semibold leading-tight">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-soft">{sub}</div>}
    </div>
  );
}

export function Confirm({
  open, title, children, action, variant = "danger", busy, error, onConfirm, onClose,
}: {
  open: boolean; title: string; children: ReactNode; action: string; variant?: "danger" | "primary"; busy?: boolean; error?: string | null;
  onConfirm: () => void; onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (open && !d?.open) d?.showModal();
    if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} className="m-auto w-[min(92vw,30rem)] rounded border border-line bg-panel p-0 text-ink backdrop:bg-black/65">
      <div className="space-y-4 p-5">
        <h2 className="text-base font-semibold">{title}</h2>
        <div className="space-y-3 text-sm text-soft">{children}</div>
        {error && <Notice kind="error">{error}</Notice>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancelar</Button>
          <Button variant={variant} busy={busy} onClick={onConfirm}>
            {action}
          </Button>
        </div>
      </div>
    </dialog>
  );
}
