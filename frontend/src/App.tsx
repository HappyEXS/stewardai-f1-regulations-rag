import { useEffect, useRef, useState, type FormEvent } from "react";
import AnswerPanel from "./components/AnswerPanel";
import LangSwitch from "./components/LangSwitch";
import Legend from "./components/Legend";
import Sources from "./components/Sources";
import { ApiError, ask, ready } from "./api";
import { useLanguage } from "./i18n";
import type { AskResponse, ReadyResponse } from "./types";

export default function App() {
  const { lang, setLang, t } = useLanguage();

  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<ReadyResponse | null>(null);
  const [activeArticle, setActiveArticle] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    void ready().then(setStatus);
  }, []);

  async function submit(text: string) {
    const trimmed = text.trim();
    if (trimmed.length < 3 || loading) return;

    setLoading(true);
    setError(null);
    setActiveArticle(null);
    try {
      // regulation_types jest listą już teraz — gdy dojdą regulacje techniczne
      // i finansowe, zmieni się tu wyłącznie zawartość tablicy.
      setResult(
        await ask({ question: trimmed, regulation_types: ["sporting"], language: lang }),
      );
    } catch (exc) {
      setResult(null);
      setError(exc instanceof ApiError ? exc.message : "unknown");
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(question);
  }

  const ready_ = question.trim().length >= 3 && !loading;

  return (
    <div className="shell">
      <header className="topbar">
        <a className="brand" href="/">
          Steward<span className="brand__ai">AI</span>
        </a>

        <div className="topbar__right">
          {status ? (
            <p className="status" title={`${t.statusModel}: ${status.llm_model}`}>
              <span className="status__dot" aria-hidden="true" />
              <span className="status__num">{status.chunks.toLocaleString(lang)}</span>
              <span className="status__unit">{t.statusClauses}</span>
            </p>
          ) : (
            <p className="status status--off">{t.statusOffline}</p>
          )}
          <LangSwitch lang={lang} onChange={setLang} label={t.langLabel} />
        </div>
      </header>

      <main className="main">
        <section className="hero">
          <p className="hero__eyebrow">{t.eyebrow}</p>

          <h1 className="hero__title">
            <span className="reveal" style={{ ["--i" as string]: 0 }}>
              <span className="reveal__inner">{t.heroLine1}</span>
            </span>
            <span className="reveal" style={{ ["--i" as string]: 1 }}>
              <span className="reveal__inner">{t.heroLine2}</span>
            </span>
          </h1>

          <p className="hero__thesis">
            <span className="thesis__ink">{t.thesisInk}</span>{" "}
            <span className="thesis__amend">{t.thesisAmend}</span>
          </p>

          <p className="hero__lede">{t.lede}</p>
        </section>

        <form className="composer" onSubmit={onSubmit}>
          <div className="composer__head">
            <span className="composer__kicker">{t.composerKicker}</span>
            <span className="composer__hint">{t.composerHint}</span>
          </div>

          <div className="composer__field">
            <input
              ref={inputRef}
              className="composer__input"
              type="text"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder={t.placeholder}
              aria-label={t.inputLabel}
              autoComplete="off"
              disabled={loading}
            />
            <button className="composer__submit" type="submit" disabled={!ready_}>
              <span>{loading ? t.submitting : t.submit}</span>
              <svg viewBox="0 0 24 24" aria-hidden="true" className="composer__arrow">
                <path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2" />
              </svg>
            </button>
          </div>

          <div className="suggest">
            <span className="suggest__label">{t.tryLabel}</span>
            <ul className="suggest__list">
              {t.examples.map((example, index) => (
                <li key={example} style={{ ["--i" as string]: index }}>
                  <button
                    type="button"
                    className="suggest__chip"
                    onClick={() => {
                      setQuestion(example);
                      void submit(example);
                    }}
                  >
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </form>

        {loading && (
          <div className="printing" role="status">
            <span className="printing__bar" aria-hidden="true" />
            <span className="printing__label">{t.printing}</span>
          </div>
        )}

        {error && !loading && (
          <div className="alert" role="alert">
            <p className="alert__title">{t.errorTitle}</p>
            <p className="alert__body">{error}</p>
          </div>
        )}

        {result && !loading && (
          <div className="results">
            <AnswerPanel
              t={t}
              result={result}
              activeArticle={activeArticle}
              onHoverArticle={setActiveArticle}
            />
            {!result.no_answer && (
              <Sources
                t={t}
                sources={result.sources}
                activeArticle={activeArticle}
                onHoverArticle={setActiveArticle}
              />
            )}
          </div>
        )}

        {!result && !loading && !error && <Legend t={t} />}
      </main>

      <footer className="foot">
        <p>{t.footer}</p>
      </footer>
    </div>
  );
}
