import type { Dict } from "../i18n";

interface Props {
  t: Dict;
}

/**
 * Legenda kolorów przepisana z pierwszej strony regulaminu FIA.
 * Nie jest ozdobą — uczy czytelnika języka kolorów używanego niżej
 * na stronie, w szczególności tego, że różowy oznacza tekst wygenerowany.
 */
export default function Legend({ t }: Props) {
  const rows = [
    { key: "ink", label: t.legendBlack },
    { key: "amend", label: t.legendPink },
    { key: "governance", label: t.legendRed },
    { key: "reference", label: t.legendOrange },
    { key: "note", label: t.legendGreen },
  ];

  return (
    <section className="legend" aria-label={t.legendTitle}>
      <h2 className="legend__title">{t.legendTitle}</h2>
      <dl className="legend__grid">
        {rows.map((row, index) => (
          <div
            key={row.key}
            className={`legend__row legend__row--${row.key}`}
            style={{ ["--i" as string]: index }}
          >
            <dt className="legend__swatch" aria-hidden="true" />
            <dd className="legend__label">{row.label}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
