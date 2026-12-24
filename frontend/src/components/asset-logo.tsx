"use client";

import { useState } from "react";
import { useLogos } from "@/lib/api";
import { base, label } from "@/lib/format";
import { BUNDLED } from "@/lib/logos";
import { cx } from "./ui";

const FIAT: Record<string, string> = { USD: "$", EUR: "€", GBP: "£", AUD: "A$", CAD: "C$", CHF: "Fr", JPY: "¥" };

/** Logotipo de un activo. Si no hay uno comprobado, muestra sus siglas: nunca el de otra moneda. */
export function AssetLogo({ symbol, size = 20, className }: { symbol: string; size?: number; className?: string }) {
  // Con la «x» de las acciones: sin ella, V o NET tomarían el logotipo de una criptomoneda con esas siglas.
  const name = symbol.split("/")[0] ?? symbol;
  const remote = useLogos();
  const [failed, setFailed] = useState("");
  const src = BUNDLED.has(name) ? `/logos/${name}.svg` : remote.data?.has(name) ? `/api/market/logos/${name}` : null;
  const box = cx("inline-block shrink-0 rounded-full align-middle ring-1 ring-line", className);
  if (src && failed !== src)
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt="" width={size} height={size} loading="lazy" decoding="async" className={cx(box, "bg-line object-cover")} style={{ width: size, height: size }} onError={() => setFailed(src)} />;
  const text = FIAT[name] ?? base(symbol).slice(0, size < 18 ? 1 : 2);
  return (
    <span aria-hidden className={cx(box, "text-center font-semibold leading-none text-soft")} style={{ width: size, height: size, lineHeight: `${size}px`, fontSize: size * 0.42, background: "var(--color-line)" }}>
      {text}
    </span>
  );
}

/** Logotipo y nombre alineados, para tablas y listas. */
export function AssetName({ symbol, short, size, className }: { symbol: string; short?: boolean; size?: number; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2 whitespace-nowrap align-middle font-semibold", className)}>
      <AssetLogo symbol={symbol} size={size} />
      {short ? base(symbol) : label(symbol)}
    </span>
  );
}
