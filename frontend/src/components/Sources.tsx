import type { Dict } from "../i18n";
import type { Source } from "../types";

interface Props {
  t: Dict;
  sources: Source[];
  activeArticle: string | null;
  onHoverArticle: (article: string | null) => void;
}

function matchedBy(source: Source, t: Dict): string {
  if (source.vector_rank !== null && source.fts_rank !== null) return t.matchedBoth;
  if (source.vector_rank !== null) return t.matchedVector;
  return t.matchedText;
}

/**
 * Dowody pod odpowiedzią, na pełnej szerokości.
 *
 * Wcześniej źródła siedziały w wąskim marginesie i fragmenty regulaminu —
 * po ~300 znaków każdy — były w nim nieczytelne. To one są dowodem, więc
 * dostają tyle miejsca, ile potrzeba, żeby dało się je przeczytać.
 * Podświetlenie pozostaje dwukierunkowe: chip w odpowiedzi wskazuje przepis,
 * przepis wskazuje z powrotem.
 */
export default function Sources({ t, sources, activeArticle, onHoverArticle }: Props) {
  return (
    <section className="sources" aria-label={t.sourcesLabel}>
      <h2 className="sources__title">
        <span className="sources__label">{t.sourcesLabel}</span>
        <span className="sources__count">{sources.length}</span>
        <span className="sources__rule" aria-hidden="true" />
      </h2>

      {sources.length === 0 ? (
        <p className="sources__empty">{t.sourcesEmpty}</p>
      ) : (
        <ol className="sources__grid">
          {sources.map((source, index) => (
            <li
              key={source.id}
              id={source.article ? `source-${source.article}` : undefined}
              className={`src ${source.article === activeArticle ? "src--active" : ""}`}
              style={{ ["--i" as string]: index }}
              onMouseEnter={() => onHoverArticle(source.article)}
              onMouseLeave={() => onHoverArticle(null)}
            >
              <div className="src__head">
                <span className="src__article">
                  {source.article ? `${t.article} ${source.article}` : source.regulation_type}
                </span>
                <span className="src__where">
                  {source.year}
                  {source.page !== null && ` · ${t.page} ${source.page}`}
                </span>
              </div>

              <p className="src__snippet">{source.snippet}</p>

              <div className="src__foot">
                <span className="src__match">{matchedBy(source, t)}</span>
                {source.source_url && (
                  <a
                    className="src__link"
                    href={source.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    {t.openSource}
                  </a>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
