import type { Lang } from "../i18n";

interface Props {
  lang: Lang;
  onChange: (lang: Lang) => void;
  label: string;
}

const OPTIONS: Lang[] = ["pl", "en"];

export default function LangSwitch({ lang, onChange, label }: Props) {
  return (
    <div className="langswitch" role="group" aria-label={label}>
      <span
        className="langswitch__thumb"
        style={{ transform: `translateX(${OPTIONS.indexOf(lang) * 100}%)` }}
        aria-hidden="true"
      />
      {OPTIONS.map((option) => (
        <button
          key={option}
          type="button"
          className="langswitch__option"
          aria-pressed={lang === option}
          onClick={() => onChange(option)}
        >
          {option.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
