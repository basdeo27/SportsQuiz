import { DailyAccomplishments } from "../../DailyAccomplishments";
import type { DailyHint } from "./types";

export function DailyHintContent({ hint }: { hint: Extract<DailyHint, { type: "TEXT" | "STAT_LINE" | "ACCOMPLISHMENTS" }> }) {
  if (hint.type === "TEXT") {
    return (
      <figure className="daily__hint-quote">
        <blockquote className="daily__hint-text">
          <p className="daily__hint-text__body">{hint.value}</p>
        </blockquote>
        {hint.attribution && <figcaption className="daily__hint-attribution">— {hint.attribution}</figcaption>}
      </figure>
    );
  }
  if (hint.type === "STAT_LINE" && hint.statLine) {
    return (
      <div className="daily__hint-statline">
        <p className="daily__hint-statline__label">{hint.statLine.label}</p>
        <ul className={`daily__hint-statline__grid${hint.statLine.stats.length === 3 ? " daily__hint-statline__grid--three" : ""}`}>
          {hint.statLine.stats.map((s) => (
            <li key={s.name} className="daily__hint-statline__stat">
              <span className="daily__hint-statline__stat-value">{s.value}</span>
              <span className="daily__hint-statline__stat-name">{s.name}</span>
            </li>
          ))}
        </ul>
      </div>
    );
  }
  if (hint.type === "ACCOMPLISHMENTS") {
    return <DailyAccomplishments accomplishments={hint.accomplishments} />;
  }
  return null;
}
