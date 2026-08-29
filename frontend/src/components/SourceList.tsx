import type { Source } from "../types";

interface Props {
  sources: Source[];
}

function matchedBy(source: Source): string {
  if (source.vector_rank !== null && source.fts_rank !== null) return "wektor + pełny tekst";
  if (source.vector_rank !== null) return "wektor";
  return "pełny tekst";
}

export default function SourceList({ sources }: Props) {
  if (sources.length === 0) return null;

  return (
    <section className="sources" aria-label="Źródła odpowiedzi">
      <h2 className="sources__heading">
        Źródła <span className="sources__count">{sources.length}</span>
      </h2>
      <ol className="sources__list">
        {sources.map((source, index) => (
          <li key={source.id} className="source">
            <div className="source__head">
              <span className="source__index">[{index + 1}]</span>
              <span className="source__citation">{source.citation}</span>
              {source.source_url && (
                <a
                  className="source__link"
                  href={source.source_url}
                  target="_blank"
                  rel="noreferrer noopener"
                >
                  otwórz źródło ↗
                </a>
              )}
            </div>
            <p className="source__snippet">{source.snippet}</p>
            <div className="source__meta">
              <span>{source.regulation_type}</span>
              <span>{source.year}</span>
              {source.article && <span>Art. {source.article}</span>}
              {source.page !== null && <span>s. {source.page}</span>}
              <span className="source__match">{matchedBy(source)}</span>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
