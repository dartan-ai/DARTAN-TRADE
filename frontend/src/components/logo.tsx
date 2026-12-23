import { cx } from "./ui";

/** Marca: una vela que rompe hacia arriba dentro de la D. */
export function Mark({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cx("shrink-0", className)} aria-hidden>
      <rect width="32" height="32" rx="9" fill="var(--color-brand)" />
      <path d="M9 7.5h6.5a8.5 8.5 0 0 1 0 17H9z" fill="none" stroke="var(--color-on-brand)" strokeWidth="3" strokeLinejoin="round" />
      <path d="M15.5 11.5v9" stroke="var(--color-on-brand)" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ mark, className }: { mark?: boolean; className?: string }) {
  return (
    <span className={cx("flex shrink-0 items-center gap-2.5", className)}>
      <Mark />
      <span className={cx("text-lg font-bold tracking-tight [font-stretch:112%]", mark && "sr-only")}>
        Dartan <span className="font-medium text-soft">Trade</span>
      </span>
    </span>
  );
}
