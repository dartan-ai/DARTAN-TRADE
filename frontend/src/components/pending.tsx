import Link from "next/link";
import type { ReactNode } from "react";
import { Page, Panel } from "./ui";

export interface PendingInfo {
  title: string;
  phase: number;
  summary: string;
  will: string[];
  rules?: string[];
  today: { text: ReactNode; href: string; link: string };
}

export function Pending({ title, phase, summary, will, rules, today }: PendingInfo) {
  return (
    <Page title={title} intro={summary}>
      <div className="grid max-w-5xl items-start gap-4 md:grid-cols-2">
        <Panel title={`Pendiente: fase ${phase}`}>
          <p className="mb-3 text-sm text-soft">Esta sección aún no funciona. Incluirá:</p>
          <ul className="list-disc space-y-1.5 pl-4 text-sm">{will.map((w) => <li key={w}>{w}</li>)}</ul>
        </Panel>
        <div className="space-y-4">
          {rules && <Panel title="Condiciones que cumplirá"><ul className="list-disc space-y-1.5 pl-4 text-sm">{rules.map((r) => <li key={r}>{r}</li>)}</ul></Panel>}
          <Panel title="Lo que puedes usar hoy">
            <p className="text-sm text-soft">{today.text}</p>
            <Link href={today.href} className="mt-3 inline-block text-sm text-info hover:underline">{today.link}</Link>
          </Panel>
        </div>
      </div>
    </Page>
  );
}
