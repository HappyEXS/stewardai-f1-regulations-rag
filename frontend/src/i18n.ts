/**
 * Dwie wersje językowe bez biblioteki i18n — słownik + hook to ~80 linii,
 * a każda zależność to kolejna wersja do przypięcia i kolejny kilobajt w bundlu.
 *
 * Wybór języka trafia do localStorage i na atrybut <html lang>, żeby czytniki
 * ekranu i dzielenie wyrazów działały poprawnie po przeładowaniu strony.
 */

import { useCallback, useEffect, useState } from "react";

export type Lang = "pl" | "en";

const STORAGE_KEY = "stewardai.lang";

export interface Dict {
  htmlTitle: string;
  eyebrow: string;
  heroLine1: string;
  heroLine2: string;
  lede: string;
  thesisInk: string;
  thesisAmend: string;
  legendTitle: string;
  legendBlack: string;
  legendPink: string;
  legendRed: string;
  legendOrange: string;
  legendGreen: string;
  placeholder: string;
  submit: string;
  submitting: string;
  inputLabel: string;
  composerKicker: string;
  composerHint: string;
  tryLabel: string;
  examples: string[];
  answerLabel: string;
  printing: string;
  sourcesLabel: string;
  sourcesEmpty: string;
  matchedBoth: string;
  matchedVector: string;
  matchedText: string;
  openSource: string;
  page: string;
  article: string;
  refusalTitle: string;
  refusalBody: string;
  errorTitle: string;
  statusIndexed: string;
  statusClauses: string;
  statusModel: string;
  statusOffline: string;
  langLabel: string;
  footer: string;
  latency: string;
}

const pl: Dict = {
  htmlTitle: "StewardAI — regulamin sportowy FIA",
  eyebrow: "FIA Formula 1 · Sekcja B · Regulamin sportowy · Wydanie 08 · 2026",
  heroLine1: "Pytaj o przepisy.",
  heroLine2: "Sprawdzaj artykuł.",
  lede: "Odpowiedzi powstają wyłącznie z zaindeksowanych fragmentów regulaminu i zawsze niosą numer artykułu. Kiedy przepis nie odpowiada na pytanie, StewardAI odmawia zamiast zgadywać.",
  thesisInk: "Czarny tekst to regulamin.",
  thesisAmend: "Różowy to nasza odpowiedź.",
  legendTitle: "Konwencja kolorów — za dokumentem FIA",
  legendBlack: "treść regulaminu, cytowana dosłownie",
  legendPink: "wypowiedź modelu — do zweryfikowania",
  legendRed: "brak pokrycia w przepisach",
  legendOrange: "odnośnik do dokumentu źródłowego",
  legendGreen: "stan indeksu, informacyjnie",
  placeholder: "np. Jak działa kara pięciu sekund?",
  submit: "Zapytaj",
  submitting: "Szukam",
  inputLabel: "Pytanie o regulamin sportowy",
  composerKicker: "Zadaj pytanie",
  composerHint: "Enter, żeby wysłać",
  tryLabel: "Zacznij od",
  examples: [
    "Jak działa kara pięciu sekund?",
    "Kiedy wolno wyprzedzać przy samochodzie bezpieczeństwa?",
    "Jaki limit prędkości obowiązuje w alei serwisowej?",
  ],
  answerLabel: "Odpowiedź",
  printing: "Przeszukuję regulamin",
  sourcesLabel: "Źródła odpowiedzi",
  sourcesEmpty: "Brak — nic nie zostało zacytowane.",
  matchedBoth: "wektor + pełny tekst",
  matchedVector: "wektor",
  matchedText: "pełny tekst",
  openSource: "Otwórz PDF",
  page: "s.",
  article: "Art.",
  refusalTitle: "Nie znaleziono w regulaminie",
  refusalBody:
    "Zaindeksowane fragmenty nie odpowiadają na to pytanie. StewardAI nie korzysta z wiedzy spoza regulaminu, więc zamiast zgadywać — odmawia.",
  errorTitle: "Coś poszło nie tak",
  statusIndexed: "zaindeksowano",
  statusClauses: "fragmentów",
  statusModel: "model",
  statusOffline: "brak połączenia z serwerem",
  langLabel: "Język interfejsu",
  footer:
    "Nieoficjalne narzędzie. Wiążący jest wyłącznie dokument opublikowany przez FIA.",
  latency: "ms",
};

const en: Dict = {
  htmlTitle: "StewardAI — FIA Sporting Regulations",
  eyebrow: "FIA Formula 1 · Section B · Sporting Regulations · Issue 08 · 2026",
  heroLine1: "Ask the regulations.",
  heroLine2: "Check the article.",
  lede: "Answers are built only from indexed passages of the regulations and always carry an article number. When the text does not answer the question, StewardAI declines instead of guessing.",
  thesisInk: "Black text is the regulation.",
  thesisAmend: "Pink is our answer.",
  legendTitle: "Colour convention — after the FIA document",
  legendBlack: "regulation text, quoted verbatim",
  legendPink: "model output — verify before relying on it",
  legendRed: "not covered by the regulations",
  legendOrange: "link to the source document",
  legendGreen: "index status, informational",
  placeholder: "e.g. How is a five-second penalty served?",
  submit: "Ask",
  submitting: "Searching",
  inputLabel: "Question about the sporting regulations",
  composerKicker: "Ask a question",
  composerHint: "Press Enter to send",
  tryLabel: "Start with",
  examples: [
    "How is a five-second penalty served?",
    "When may a driver overtake behind the safety car?",
    "What is the pit lane speed limit?",
  ],
  answerLabel: "Answer",
  printing: "Searching the regulations",
  sourcesLabel: "Sources for this answer",
  sourcesEmpty: "None — nothing was cited.",
  matchedBoth: "vector + full-text",
  matchedVector: "vector",
  matchedText: "full-text",
  openSource: "Open PDF",
  page: "p.",
  article: "Art.",
  refusalTitle: "Not found in the regulations",
  refusalBody:
    "The indexed passages do not answer this question. StewardAI does not draw on knowledge outside the regulations, so it declines rather than guesses.",
  errorTitle: "Something went wrong",
  statusIndexed: "indexed",
  statusClauses: "passages",
  statusModel: "model",
  statusOffline: "no connection to the server",
  langLabel: "Interface language",
  footer:
    "Unofficial tool. Only the document published by the FIA is binding.",
  latency: "ms",
};

const DICTS: Record<Lang, Dict> = { pl, en };

function readStoredLang(): Lang {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "pl" || stored === "en") return stored;
  } catch {
    /* prywatne okno albo zablokowane site data — lecimy na domyślnym */
  }
  return navigator.language?.toLowerCase().startsWith("en") ? "en" : "pl";
}

export function useLanguage() {
  const [lang, setLangState] = useState<Lang>(readStoredLang);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = DICTS[lang].htmlTitle;
  }, [lang]);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* wybór zadziała na tę sesję, po prostu się nie zapamięta */
    }
  }, []);

  return { lang, setLang, t: DICTS[lang] };
}
