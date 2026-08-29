import type { AskResponse } from "../types";

interface Props {
  result: AskResponse;
}

export default function AnswerPanel({ result }: Props) {
  return (
    <section className={`answer ${result.no_answer ? "answer--empty" : ""}`}>
      <div className="answer__body">
        {result.answer.split("\n").map((line, index) =>
          line.trim() === "" ? (
            <br key={index} />
          ) : (
            <p key={index}>{line}</p>
          ),
        )}
      </div>
      <footer className="answer__meta">
        <span>{result.model}</span>
        <span>{result.latency_ms} ms</span>
      </footer>
    </section>
  );
}
