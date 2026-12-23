import { TERMS, type TermId } from "@/lib/help/glossary";

/** Términos plegados: se lee solo el que se necesita. */
export function Terms({ ids }: { ids: TermId[] }) {
  return (
    <ul>
      {ids.map((id) => {
        const t = TERMS[id];
        return (
          <li key={id} className="border-b border-line/60 last:border-b-0">
            <details>
              <summary className="min-h-11 content-center py-2 text-sm font-medium hover:text-info">{t.name}</summary>
              <div className="max-w-[70ch] space-y-1.5 pb-3 pl-4 text-sm text-soft">
                <p>{t.text}</p>
                {t.example && <p><strong className="font-semibold text-ink">Ejemplo.</strong> {t.example}</p>}
                {t.aka && <p className="text-xs text-faint">También lo verás como: {t.aka}.</p>}
              </div>
            </details>
          </li>
        );
      })}
    </ul>
  );
}
