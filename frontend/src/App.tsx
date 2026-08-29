import { useState, type FormEvent } from "react";
import AnswerPanel from "./components/AnswerPanel";
import SourceList from "./components/SourceList";
import { ApiError, ask } from "./api";
import type { AskResponse } from "./types";

const EXAMPLES = [
  "Jak działa kara pięciu sekund?",
  "Kiedy wolno wyprzedzać przy samochodzie bezpieczeństwa?",
  "Co oznacza parc fermé?",
];

export default function App() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(text: string) {
    const trimmed = text.trim();
    if (trimmed.length < 3 || loading) return;

    setLoading(true);
    setError(null);
    try {
      // regulation_types wysyłamy jako listę już teraz — gdy dojdą regulacje
      // techniczne i finansowe, zmieni się tu wyłącznie zawartość tablicy.
      setResult(await ask({ question: trimmed, regulation_types: ["sporting"] }));
    } catch (exc) {
      setResult(null);
      setError(exc instanceof ApiError ? exc.message : "Nieoczekiwany błąd.");
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(question);
  }

  return (
    <div className="page">
      <header className="header">
        <h1 className="header__title">
          Steward<span>AI</span>
        </h1>
        <p className="header__subtitle">
          Pytania o regulamin sportowy FIA — odpowiedzi wyłącznie na podstawie
          zaindeksowanych przepisów, z cytatem artykułu.
        </p>
      </header>

      <form className="composer" onSubmit={onSubmit}>
        <input
          className="composer__input"
          type="text"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="np. Ile trwa kara przejazdu przez aleję serwisową?"
          aria-label="Pytanie o regulacje"
          disabled={loading}
        />
        <button
          className="composer__submit"
          type="submit"
          disabled={loading || question.trim().length < 3}
        >
          {loading ? "Szukam…" : "Zapytaj"}
        </button>
      </form>

      {!result && !error && !loading && (
        <ul className="examples">
          {EXAMPLES.map((example) => (
            <li key={example}>
              <button
                type="button"
                className="examples__chip"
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
      )}

      {error && <div className="error">{error}</div>}
      {result && (
        <>
          <AnswerPanel result={result} />
          <SourceList sources={result.sources} />
        </>
      )}

      <footer className="footer">
        Odpowiedzi pochodzą wyłącznie z zaindeksowanych fragmentów. Brak pokrycia
        w regulacjach = jawna odmowa, bez zgadywania.
      </footer>
    </div>
  );
}
