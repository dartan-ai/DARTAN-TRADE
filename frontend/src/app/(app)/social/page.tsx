"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { AssetLogo } from "@/components/asset-logo";
import { cx, Empty, Field, Notice, Page, Panel, Result } from "@/components/ui";
import { useSocial, useSocialPosts } from "@/lib/api";
import { ago, fullDateTime, num, pct } from "@/lib/format";
import type { DayFacts, Sentiment, SocialPost, SocialReview, SocialView } from "@/lib/types";

const TONE: Record<Sentiment, { text: string; many: string; cls: string; bar: string }> = {
  positive: { text: "Optimista", many: "optimistas", cls: "text-up", bar: "bg-up" },
  neutral: { text: "Sin opinión clara", many: "sin opinión clara", cls: "text-soft", bar: "bg-faint" },
  negative: { text: "Pesimista", many: "pesimistas", cls: "text-down", bar: "bg-down" },
};
const ORDER: Sentiment[] = ["negative", "neutral", "positive"];
const dayName = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });

const hour = (s: number) => new Date(s * 1000).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
const block = (r: SocialReview) => `${new Date(r.until * 1000 - 1).toLocaleDateString("es-ES", { weekday: "long", day: "numeric" })}, de ${hour(r.from)} a ${hour(r.until)}`;
const until = (s: number) => {
  const h = (s * 1000 - Date.now()) / 3.6e6;
  return h < 1 ? "En menos de 1 h" : h < 48 ? `En ${Math.round(h)} h` : `En ${Math.round(h / 24)} días`;
};

function Ahead({ d }: { d: SocialView }) {
  return (
    <Panel title="Lo que viene">
      {d.agenda.length ? (
        <ul className="space-y-3 text-sm">
          {d.agenda.map((e) => (
            <li key={`${e.at}${e.title}`} className="flex items-baseline justify-between gap-3">
              <span>
                {e.url ? <a href={e.url} target="_blank" rel="noopener noreferrer" className="font-medium hover:text-info">{e.title}</a> : <span className="font-medium">{e.title}</span>}
                <span className="block text-xs text-faint">{new Date(e.at * 1000).toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })}{e.sure ? `, ${hour(e.at)}` : ". Fecha sin confirmar"}</span>
              </span>
              <span className={cx("shrink-0 text-xs", e.at * 1000 - Date.now() < 1.728e8 ? "text-caution" : "text-soft")}>{until(e.at)}</span>
            </li>
          ))}
        </ul>
      ) : <p className="text-sm text-soft">No hay nada con fecha en los próximos 30 días.</p>}
    </Panel>
  );
}

function Rising({ d }: { d: SocialView }) {
  return (
    <Panel title="Empieza a comentarse">
      {d.growing.length ? (
        <ul className="space-y-3 text-sm">
          {d.growing.map((g) => (
            <li key={g.kind + g.name}>
              <p className="flex items-baseline justify-between gap-3"><span className="font-medium" lang={g.kind === "word" ? "en" : undefined}>{g.kind === "word" ? `«${g.name}»` : g.name}</span><span className="figures shrink-0 text-xs text-soft">{num(g.times, 1)} veces lo normal</span></p>
              {g.example && <p className="mt-0.5 line-clamp-2 text-xs text-faint [overflow-wrap:anywhere]" lang="en">{g.example}</p>}
            </li>
          ))}
        </ul>
      ) : <p className="text-sm text-soft">Ahora no hay nada que crezca de golpe. Hacen falta al menos 3 días leyendo para poder comparar.</p>}
      <p className="mt-4 border-t border-line pt-3 text-xs text-faint">Lo que crece en las últimas 24 horas, contando cuentas distintas. Crecer no es una señal de compra: también crecen las estafas.</p>
    </Panel>
  );
}

function Conclusions({ d }: { d: SocialView }) {
  const [day, setDay] = useState("");
  const review = d.reviews.find((x) => x.day === day) ?? (day ? undefined : d.reviews[0]);
  const f: DayFacts = review ?? d.days.find((x) => x.day === day) ?? d.days.find((x) => x.complete) ?? d.days[0]!;
  const today = d.days[0]!.day;
  const s = f.social;
  return (
    <Panel
      title={review ? "Conclusiones de 4 horas" : "Conclusiones del día"}
      aside={
        <select aria-label="Periodo" className="field h-9 w-auto" value={f.day} onChange={(e) => setDay(e.target.value)}>
          {d.reviews.length > 0 && <optgroup label="Cada 4 horas">{d.reviews.map((x) => <option key={x.day} value={x.day}>{block(x)}</option>)}</optgroup>}
          <optgroup label="Días enteros">{d.days.map((x) => <option key={x.day} value={x.day}>{x.day === today ? "Hoy, hasta ahora" : dayName(x.day)}</option>)}</optgroup>
        </select>
      }
    >
      {!f.complete && <p className="mb-4 text-sm text-caution">{f.day === today ? "El día no ha terminado: estas conclusiones pueden cambiar." : "En ese tiempo la aplicación no estuvo leyendo todo el tiempo, así que faltan comentarios."}</p>}
      {s.balance !== null && (
        <div className="mb-5">
          <div className="flex h-2.5 gap-0.5" aria-hidden>{ORDER.filter((k) => s[k] > 0).map((k) => <span key={k} className={cx("rounded-sm", TONE[k].bar)} style={{ flexGrow: s[k] }} />)}</div>
          <p className="figures mt-2 flex flex-wrap justify-between gap-x-4 text-xs text-soft">{ORDER.map((k) => <span key={k}><span className={TONE[k].cls}>{s[k]}</span> {TONE[k].many}</span>)}</p>
        </div>
      )}
      <dl className="space-y-4">
        {f.conclusions.map((c) => (
          <div key={c.kind}>
            <dt className={cx("font-semibold", c.kind === "campaign" && "text-caution")}>{c.title}</dt>
            <dd className="mt-0.5 max-w-[75ch] text-sm text-soft lg:text-base">{c.text}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-5 border-t border-line pt-3 text-xs text-faint">{review ? "Se revisa cada 4 horas, con el PC y la aplicación encendidos." : "Los días van de medianoche a medianoche en hora UTC."} Son un resumen de lo que se dice, no un consejo de compra.</p>
    </Panel>
  );
}

function Worth({ d }: { d: SocialView }) {
  const t = d.track;
  const r = d.review_track;
  return (
    <Panel title="¿Sirve para acertar?">
      <div className="space-y-2 text-sm text-soft">
        <p><strong className="font-semibold text-ink">Con el pasado, no.</strong> Se probó con comentarios y noticias de 2020 a 2025: ni aciertan hacia dónde irá el precio la semana siguiente ni hacen que el bot gane más. Por eso el bot no los usa.</p>
        <p>También se probó si los acontecimientos avisan antes: decisiones de tipos, datos de inflación y empleo, robos, juicios y temas que crecen de golpe, de 2018 a 2026. En las 61 pruebas, ninguno se adelantó de forma fiable. Lo que crece de golpe suele hacerlo el mismo día que se mueve el precio.</p>
        <p>Los bots apuntan en cada operación qué se decía y qué venía, para comprobar con el tiempo si les sirve.</p>
        <p>
          {t.enough
            ? `Desde que lo usas, el ánimo de un día acertó hacia dónde fue Bitcoin al siguiente ${t.hits} de ${t.days} veces (${pct((t.hits / t.days) * 100, false, 0)}). Una moneda al aire acierta el 50 %.`
            : `La aplicación también lo comprueba cada día con lo que va leyendo. Lleva ${t.days} de los ${t.needed} días que hacen falta para decir algo.`}
        </p>
        {r.enough && <p>{`Con las revisiones de 4 horas acertó ${r.hits} de ${r.days} veces (${pct((r.hits / r.days) * 100, false, 0)}).`}</p>}
      </div>
    </Panel>
  );
}

function Sources({ d }: { d: SocialView }) {
  const m = d.model.test;
  return (
    <Panel title="Qué se lee">
      <ul className="space-y-2 text-sm">
        {d.sources.map((s) => (
          <li key={s.key} className="flex items-start gap-2.5">
            <span className={cx("mt-1.5 size-2 shrink-0 rounded-full", s.ok ? "bg-up" : s.ok === false ? "bg-down" : "bg-caution")} aria-hidden />
            <div className="min-w-0">
              <p>{s.name}</p>
              <p className="text-xs text-faint">{s.ok ? `Consultada ${ago(s.last_success!)}` : s.ok === false ? `${s.error}. Se reintenta sola.` : d.disabled ? "Desactivada" : "Conectando"}</p>
            </div>
          </li>
        ))}
      </ul>
      <div className="mt-4 space-y-2 border-t border-line pt-3 text-xs text-faint">
        <p>Solo comentarios públicos en inglés que nombran criptomonedas. X cobra por leerlos y Reddit exige un permiso, así que no están.</p>
        <p>No cuentan la publicidad, los mensajes copiados ni más de tres comentarios al día de la misma cuenta. Una campaña bien hecha puede colarse.</p>
        <p>El tono lo decide un clasificador propio que acierta el {pct(m.accuracy * 100, false, 0)} en comentarios que no había visto; responder siempre lo más frecuente acertaría el {pct(m.baseline_accuracy * 100, false, 0)}. Falla a menudo en uno suelto y con la ironía: mira el conjunto.</p>
        <p>Los comentarios se borran a los {d.keep_days} días y no se guarda quién los escribió.</p>
      </div>
    </Panel>
  );
}

function Row({ p }: { p: SocialPost }) {
  return (
    <li className="border-b border-line/60 px-4 py-3 last:border-b-0">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-faint">
        <span className="font-medium text-soft">{p.source}</span>
        <time dateTime={p.published_at} title={fullDateTime(p.published_at)}>{ago(p.published_at)}</time>
        {p.assets.map((a) => <span key={a} className="inline-flex items-center gap-1 font-medium text-soft"><AssetLogo symbol={a} size={14} />{a}</span>)}
        <span className={cx("ml-auto font-medium", p.skipped ? "text-caution" : TONE[p.tone].cls)}>{p.skipped ? `No cuenta: ${p.skipped.toLowerCase()}` : TONE[p.tone].text}</span>
      </div>
      <p className="mt-1 max-w-[95ch] text-sm [overflow-wrap:anywhere]" lang="en">{p.text}</p>
      {!p.skipped && <a href={p.url} target="_blank" rel="noopener noreferrer nofollow" className="mt-1 inline-flex min-h-6 items-center gap-1 text-xs text-info hover:underline">Ver el original <ExternalLink className="size-3" aria-label="(se abre en otra pestaña)" /></a>}
    </li>
  );
}

function Comments({ today }: { today: DayFacts }) {
  const [asset, setAsset] = useState("");
  const [tone, setTone] = useState("");
  const [skipped, setSkipped] = useState(false);
  const posts = useSocialPosts({ asset, tone, skipped: skipped ? "true" : "", limit: 60 });
  return (
    <Panel title="Comentarios" flush>
      <div className="flex flex-wrap items-end gap-3 border-b border-line p-4">
        <div className="w-40"><Field label="Criptomoneda">{(id) => <select id={id} className="field" value={asset} onChange={(e) => setAsset(e.target.value)}><option value="">Todas</option>{today.social.assets.map((a) => <option key={a.asset}>{a.asset}</option>)}</select>}</Field></div>
        <div className="w-44"><Field label="Tono">{(id) => <select id={id} className="field" value={tone} onChange={(e) => setTone(e.target.value)}><option value="">Todos</option>{ORDER.map((k) => <option key={k} value={k}>{TONE[k].text}</option>)}</select>}</Field></div>
        <label className="flex h-10 items-center gap-2 text-sm pointer-coarse:h-12"><input type="checkbox" className="size-4 accent-brand" checked={skipped} onChange={(e) => setSkipped(e.target.checked)} /> Ver los descartados</label>
      </div>
      <p className="border-b border-line/60 px-4 py-2 text-xs text-faint">Los escriben desconocidos. No sigas sus consejos ni entres en enlaces que prometan ganancias.</p>
      <Result of={posts}>{(rows) => (rows.length ? <ul>{rows.map((p) => <Row key={p.id} p={p} />)}</ul> : <Empty>No hay comentarios con estos filtros. Las redes se consultan cada diez minutos.</Empty>)}</Result>
    </Panel>
  );
}

export default function SocialPage() {
  const view = useSocial();
  return (
    <Page title="Qué dice la gente" intro="Lo que se comenta de las criptomonedas en redes públicas, qué acontecimientos vienen y qué se puede concluir. Se revisa cada 4 horas.">
      <Result of={view}>
        {(d) => (
          <>
            {d.disabled && <Notice>{d.disabled}</Notice>}
            <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
              <div className="space-y-4">
                <Conclusions d={d} />
                <div className="grid items-start gap-4 lg:grid-cols-2">
                  <Ahead d={d} />
                  <Rising d={d} />
                </div>
                <Comments today={d.days[0]!} />
              </div>
              <div className="space-y-4">
                <Worth d={d} />
                <Sources d={d} />
                <Panel title="Cómo aprende la IA"><p className="text-sm text-soft">Cada semana se repasa con todo el histórico y se comprueba si aprendería mejor de otra forma. <Link href="/ai-intelligence" className="text-info hover:underline">Ver el último repaso</Link></p></Panel>
              </div>
            </div>
          </>
        )}
      </Result>
    </Page>
  );
}
