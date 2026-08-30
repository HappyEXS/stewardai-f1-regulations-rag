import type { Dict } from "../i18n";
import type { AskResponse } from "../types";

interface Props {
  t: Dict;
  result: AskResponse;
  activeArticle: string | null;
  onHoverArticle: (article: string | null) => void;
}

// Prompt żąda nawiasów kwadratowych, ale model bywa nieposłuszny i cytuje
// w okrągłych. Akceptujemy oba — renderowanie ma być odporne na drift formatu.
const BRACKET_RE = /\[[^\]]+\]|\([^)]*Regulations[^)]*\)/g;
const ARTICLE_RE = /Art\.\s*([A-Za-z0-9.]+?)(?:[,\])]|$)/;
// Goły numer w nawiasie to wewnętrzny indeks kontekstu. Czytelnik go nie widzi,
// więc odwołanie do niego jest bezużyteczne — wycinamy zamiast pokazywać.
const CONTEXT_INDEX_RE = /^\[\s*\d+\s*\]$/;

interface Segment {
  kind: "text" | "citation";
  value: string;
  article: string | null;
}

/**
 * Rozbija odpowiedź na tekst i cytaty. Cytat staje się klikalnym chipem
 * sprzężonym ze źródłem w marginesie — czytelnik przechodzi od twierdzenia
 * do przepisu jednym ruchem, zamiast szukać numeru wzrokiem.
 */
export function parseAnswer(answer: string): Segment[] {
  const segments: Segment[] = [];
  let cursor = 0;

  const push = (kind: Segment["kind"], value: string, article: string | null) => {
    if (kind === "text" && value === "") return;
    segments.push({ kind, value, article });
  };

  for (const match of answer.matchAll(BRACKET_RE)) {
    const start = match.index ?? 0;
    const raw = match[0];
    if (start > cursor) push("text", answer.slice(cursor, start), null);
    cursor = start + raw.length;

    if (CONTEXT_INDEX_RE.test(raw)) continue; // wewnętrzny indeks — pomijamy

    const article = ARTICLE_RE.exec(raw)?.[1]?.replace(/\.$/, "") ?? null;
    if (article === null) {
      // Nawias bez numeru artykułu nie jest cytatem — zostaw jako tekst.
      push("text", raw, null);
      continue;
    }
    push("citation", raw.slice(1, -1), article);
  }
  if (cursor < answer.length) push("text", answer.slice(cursor), null);
  return segments;
}

export default function AnswerPanel({ t, result, activeArticle, onHoverArticle }: Props) {
  if (result.no_answer) {
    return (
      <section className="answer answer--refused" aria-live="polite">
        <header className="answer__bar">
          <span className="answer__kicker">{t.answerLabel}</span>
          <span className="answer__meta">
            {result.model} · {result.latency_ms} {t.latency}
          </span>
        </header>
        <div className="refusal">
          <p className="refusal__stamp">{t.refusalTitle}</p>
          <p className="refusal__body">{t.refusalBody}</p>
        </div>
      </section>
    );
  }

  const paragraphs = result.answer.split(/\n{1,}/).filter((line) => line.trim() !== "");

  return (
    <section className="answer" aria-live="polite">
      <header className="answer__bar">
        <span className="answer__kicker">{t.answerLabel}</span>
        <span className="answer__meta">
          {result.model} · {result.latency_ms} {t.latency}
        </span>
      </header>

      <article className="answer__paper">
        <span className="answer__scan" aria-hidden="true" />
        {paragraphs.map((paragraph, pIndex) => (
          <p key={pIndex} className="answer__p" style={{ ["--i" as string]: pIndex }}>
            {parseAnswer(paragraph).map((segment, sIndex) =>
              segment.kind === "text" ? (
                <span key={sIndex}>{segment.value}</span>
              ) : (
                <button
                  key={sIndex}
                  type="button"
                  // Chip pokazuje sam numer artykulu — pelny cytat w linii
                  // rozbijalby czytanie. Calosc zostaje w tooltipie i w marginesie.
                  title={segment.value}
                  className={`cite ${
                    segment.article && segment.article === activeArticle ? "cite--active" : ""
                  }`}
                  onMouseEnter={() => onHoverArticle(segment.article)}
                  onMouseLeave={() => onHoverArticle(null)}
                  onFocus={() => onHoverArticle(segment.article)}
                  onBlur={() => onHoverArticle(null)}
                  onClick={() => {
                    if (!segment.article) return;
                    document
                      .getElementById(`source-${segment.article}`)
                      ?.scrollIntoView({ behavior: "smooth", block: "center" });
                  }}
                >
                  {segment.article ? `${t.article} ${segment.article}` : segment.value}
                </button>
              ),
            )}
          </p>
        ))}
      </article>
    </section>
  );
}
