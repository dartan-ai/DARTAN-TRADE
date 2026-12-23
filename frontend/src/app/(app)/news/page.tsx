"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AssetLogo, AssetName } from "@/components/asset-logo";
import { cx, Empty, Field, Notice, Page, Panel, Result } from "@/components/ui";
import { useNews, useNewsSummary } from "@/lib/api";
import { ago, fullDateTime, num, pct } from "@/lib/format";
import type { Mood, NewsRow, NewsSummary, Sentiment } from "@/lib/types";

const FEEL: Record<Sentiment, { text: string; cls: string; bar: string }> = {
  positive: { text: "Positiva", cls: "text-up", bar: "bg-up" },
  neutral: { text: "Neutral", cls: "text-soft", bar: "bg-faint" },
  negative: { text: "Negativa", cls: "text-down", bar: "bg-down" },
};
const ORDER: Sentiment[] = ["negative", "neutral", "positive"];

function MoodBar({ m }: { m: Mood }) {
  return (
    <div className="flex h-2 gap-0.5" role="img" aria-label={`${m.negative} negativas, ${m.neutral} neutrales y ${m.positive} positivas`}>
      {ORDER.filter((k) => m[k] > 0).map((k) => <span key={k} className={cx("rounded-sm", FEEL[k].bar)} style={{ flexGrow: m[k] }} title={`${FEEL[k].text}: ${m[k]}`} />)}
    </div>
  );
}

const lean = (b: number) => (b > 0.15 ? "Predominan las positivas" : b < -0.15 ? "Predominan las negativas" : "Equilibrado");

function MoodPanel({ d, asset, onAsset }: { d: NewsSummary; asset: string; onAsset: (a: string) => void }) {
  const { overall: o, assets, hours, min_stories } = d.mood;
  return (
    <Panel title="Sentimiento de la prensa cripto" aside={`Últimas ${hours} horas`}>
      {o.stories === 0 ? <p className="text-sm text-soft">Aún no hay noticias valoradas de las últimas {hours} horas.</p> : (
        <>
          <p className="text-lg font-semibold">{o.balance === null ? "Pocas noticias para resumir" : lean(o.balance)}</p>
          <div className="mt-3"><MoodBar m={o} /></div>
          <p className="figures mt-2 flex justify-between text-xs text-soft">{ORDER.map((k) => <span key={k}><span className={FEEL[k].cls}>{o[k]}</span> {FEEL[k].text.toLowerCase()}{o[k] !== 1 && (k === "neutral" ? "es" : "s")}</span>)}</p>
          {assets.length > 0 && (
            <ul className="mt-4 border-t border-line pt-2">
              {assets.slice(0, 8).map((a) => (
                <li key={a.asset}>
                  <button type="button" aria-pressed={a.asset === asset} onClick={() => onAsset(a.asset === asset ? "" : a.asset)} className={cx("grid w-full grid-cols-[4.5rem_minmax(0,1fr)_5.5rem] items-center gap-3 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-raised", a.asset === asset && "bg-raised")}>
                    <AssetName symbol={a.asset} size={18} /><MoodBar m={a} /><span className="text-right text-xs text-faint">{a.stories} {a.stories === 1 ? "historia" : "historias"}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-faint">Una historia publicada por varios medios cuenta una vez. Hacen falta {min_stories} para dar un resumen. No interviene en las señales ni en las estrategias.</p>
        </>
      )}
    </Panel>
  );
}

function Calendar({ d }: { d: NewsSummary }) {
  const { events, checked } = d.calendar;
  return (
    <Panel title="Próximas decisiones de tipos">
      {events.length ? (
        <ul className="space-y-3 text-sm">
          {events.map((e) => (
            <li key={`${e.date}${e.bank}`} className="flex items-baseline justify-between gap-3">
              <span><a href={e.url} target="_blank" rel="noopener noreferrer" className="font-medium hover:text-info">{new Date(`${e.date}T12:00:00Z`).toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })}</a><span className="block text-xs text-faint">{e.bank}</span></span>
              <span className={cx("shrink-0 text-xs", e.days <= 2 ? "text-caution" : "text-soft")}>{e.days === 0 ? "Hoy" : e.days === 1 ? "Mañana" : `En ${e.days} días`}</span>
            </li>
          ))}
        </ul>
      ) : <p className="text-sm text-soft">Aún no están las fechas del próximo año.</p>}
      <p className="mt-3 text-xs text-faint">Esos días el precio suele moverse más de lo normal, hacia cualquier lado. Fechas oficiales consultadas el {new Date(`${checked}T12:00:00Z`).toLocaleDateString("es-ES")}; pueden cambiar.</p>
    </Panel>
  );
}

function Sources({ d }: { d: NewsSummary }) {
  return (
    <Panel title="Fuentes">
      <ul className="space-y-2 text-sm">
        {d.sources.map((s) => (
          <li key={s.key} className="flex items-start gap-2.5">
            <span className={cx("mt-1.5 size-2 shrink-0 rounded-full", s.ok ? "bg-up" : s.ok === false ? "bg-down" : "bg-caution")} aria-hidden />
            <div className="min-w-0">
              <p>{s.name}</p>
              <p className="text-xs text-faint">{s.ok ? `Consultada ${ago(s.last_success!)}` : s.ok === false ? `${s.error}. Se reintenta sola.${s.last_success ? ` Última vez: ${ago(s.last_success)}` : ""}` : d.disabled ? "Desactivada" : "Conectando"}</p>
            </div>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Method({ d }: { d: NewsSummary }) {
  const t = d.model.test;
  return (
    <Panel title="Cómo se valora">
      <div className="space-y-2 text-sm text-soft">
        <p>Una regresión logística suma el peso de cada palabra del titular. Aprendió de {d.model.train_headlines.toLocaleString("es-ES")} titulares cripto en inglés.</p>
        <p>Con {t.headlines.toLocaleString("es-ES")} titulares posteriores acierta el {pct(t.accuracy * 100, false, 0)}; responder siempre lo más frecuente acertaría el {pct(t.baseline_accuracy * 100, false, 0)}. En el {pct(t.opposite * 100, false, 0)} confunde positivo con negativo.</p>
        <p>Las etiquetas de referencia las puso otro modelo ({d.model.labels_by}), no personas. No entiende la ironía ni las negaciones largas.</p>
        <p>Los comunicados oficiales no se valoran, porque su lenguaje no se parece al de esos titulares.</p>
      </div>
    </Panel>
  );
}

function Row({ n, topics }: { n: NewsRow; topics: Record<string, string> }) {
  return (
    <li className="border-b border-line/60 px-4 py-3 last:border-b-0">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-faint">
        <span className="font-medium text-soft">{n.source}</span>
        <time dateTime={n.published_at} title={fullDateTime(n.published_at)}>{n.old ? fullDateTime(n.published_at) : ago(n.published_at)}</time>
        {n.old && <span className="text-caution">Antigua</span>}
        <span>{topics[n.topic] ?? n.topic}</span>
        {n.assets.length > 0 && <span className="font-medium text-soft">{n.assets.map((a) => <span key={a} className="mr-2 inline-flex items-center gap-1 whitespace-nowrap"><AssetLogo symbol={a} size={14} />{a}</span>)}</span>}
        {n.event && <span className="rounded-sm bg-caution/12 px-1.5 py-0.5 font-medium text-caution" title="Este tipo de suceso suele mover el mercado">{n.event}</span>}
        {n.repeated && <span>También en otro medio</span>}
      </div>
      <div className="mt-1 flex items-start justify-between gap-4">
        <a href={n.url} target="_blank" rel="noopener noreferrer" className="min-w-0 font-medium hover:text-info">{n.title} <ExternalLink className="inline size-3 text-faint" aria-label="(se abre en otra pestaña)" /></a>
        {n.sentiment ? (
          <details className="shrink-0 text-right text-xs">
            <summary className={cx("list-none font-medium [&::-webkit-details-marker]:hidden", FEEL[n.sentiment].cls)} title="Ver por qué">{FEEL[n.sentiment].text}</summary>
            {n.words.length ? <ul className="figures mt-1 text-faint">{n.words.map((w) => <li key={w.text}>{w.text.replace("#pct", "%").replace("#money", "$").replace("#num", "nº")} <span className={w.weight > 0 ? "text-up" : "text-down"}>{w.weight > 0 ? "+" : ""}{num(w.weight, 1)}</span></li>)}</ul> : <p className="mt-1 text-faint">Sin palabras con peso</p>}
          </details>
        ) : <span className="shrink-0 text-xs text-faint">Oficial, sin valorar</span>}
      </div>
      {n.summary && <p className="mt-1 max-w-[95ch] text-xs text-soft">{n.summary}</p>}
    </li>
  );
}

export default function NewsPage() {
  const [hours, setHours] = useState(24);
  const [topic, setTopic] = useState("");
  const [asset, setAsset] = useState("");
  const [feel, setFeel] = useState("");
  const [events, setEvents] = useState(false);
  const summary = useNewsSummary();
  const news = useNews({ hours, topic, asset, sentiment: feel, events: events ? "true" : "", limit: 200 });
  const filtered = !!(topic || asset || feel || events);
  return (
    <Page title="Noticias" intro="Prensa cripto, bancos centrales y reguladores, con su fuente, su fecha y el enlace original.">
      <Result of={summary}>
        {(d) => (
          <>
            {d.disabled && <Notice>{d.disabled}</Notice>}
            <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
              <Panel title="Noticias" flush aside={<Link href="/alerts" className="text-info hover:underline">Avisarme de las importantes</Link>}>
                <div className="flex flex-wrap items-end gap-3 border-b border-line p-4">
                  <div className="w-36"><Field label="Periodo">{(id) => <select id={id} className="field" value={hours} onChange={(e) => setHours(Number(e.target.value))}><option value={24}>24 horas</option><option value={168}>7 días</option><option value={720}>30 días</option></select>}</Field></div>
                  <div className="w-44"><Field label="Tema">{(id) => <select id={id} className="field" value={topic} onChange={(e) => setTopic(e.target.value)}><option value="">Todos</option>{Object.entries(d.topics).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}</Field></div>
                  <div className="w-36"><Field label="Sentimiento">{(id) => <select id={id} className="field" value={feel} onChange={(e) => setFeel(e.target.value)}><option value="">Todos</option>{ORDER.map((k) => <option key={k} value={k}>{FEEL[k].text}</option>)}</select>}</Field></div>
                  <label className="flex h-10 items-center gap-2 text-sm pointer-coarse:h-12"><input type="checkbox" className="size-4 accent-brand" checked={events} onChange={(e) => setEvents(e.target.checked)} /> Solo las que pueden mover el mercado</label>
                  {asset && <button type="button" className="h-9 text-sm text-info hover:underline" onClick={() => setAsset("")}>Quitar filtro de {asset}</button>}
                </div>
                <Result of={news}>
                  {(rows) => rows.length ? <ul>{rows.map((n) => <Row key={n.id} n={n} topics={d.topics} />)}</ul> : <Empty>{filtered ? "Ninguna noticia cumple estos filtros." : d.disabled ? "No se consultan noticias." : "No hay noticias en este periodo. Se consultan las fuentes cada diez minutos."}</Empty>}
                </Result>
              </Panel>
              <div className="space-y-4">
                <MoodPanel d={d} asset={asset} onAsset={setAsset} />
                <Calendar d={d} />
                <Sources d={d} />
                <Method d={d} />
              </div>
            </div>
          </>
        )}
      </Result>
    </Page>
  );
}
