import type { GradeResult, Judgement } from "./api";

const MARKS: Record<Judgement, { label: string; path: string }> = {
  full: { label: "○ 満点", path: "M13 3.2C7 2.6 3 7 3.2 12.4 3.5 17.6 7.6 21 12.4 20.8 17.6 20.5 21 16.6 20.8 11.8 20.6 7 17 3.4 11.4 3.5" },
  partial: { label: "△ 半分", path: "M12.3 3.4 3 20.2 21.2 19.8 11.8 3.8" },
  keyword: { label: "▽ 語だけで4分の1", path: "M3 4.4 21.2 4 12.2 20.8 3.3 4" },
  none: { label: "× 0点", path: "M4.5 4.2 19.6 20M19.4 4.4 4.2 19.6" },
};

/** 採点記号。色は判定ごとに変える */
function Mark({ judgement }: { judgement: Judgement }) {
  const { label, path } = MARKS[judgement];
  return (
    <svg className={`mark ${judgement}`} viewBox="-9 -9 42 42" role="img" aria-label={label}>
      <title>{label}</title>
      <path d={path} />
    </svg>
  );
}

/** 得点の円グラフ */
function Donut({ score, max }: { score: number; max: number }) {
  return (
    <div className="donut">
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r="43" />
        <circle cx="50" cy="50" r="43" pathLength={max} strokeDasharray={`${score} ${max}`} transform="rotate(-90 50 50)" />
      </svg>
      <p><strong>{score}</strong><span>/{max}点</span></p>
    </div>
  );
}

export function Result({ result, changed }: { result: GradeResult; changed: boolean }) {
  return (
    <section className="card" aria-label="採点結果" aria-live="polite">
      <div className="result-head">
        <Donut score={result.score} max={result.max_score} />
        <div>
          <h2>採点結果</h2>
          <p className="note">部分点の合計 {result.raw_score}点</p>
        </div>
      </div>
      {changed && <p className="hint">採点したあとに解答が変わっています。もう一度採点すると更新されます。</p>}
      {result.contradiction_suspected && <p className="hint">解答例と矛盾する記述がありそうです（減点はしていません）。</p>}
      <ol className="graded">
        {result.points.map((p, i) => (
          <li key={i}>
            <Mark judgement={p.judgement} />
            <div>
              <p>{p.text}</p>
              {p.matched_keywords.length > 0 && <p className="note">次の語か似た語があるため4分の1を加点: {p.matched_keywords.join("、")}</p>}
              {p.needs_review && <p className="note"><span className="tag">要確認</span> 判定の確率 {Math.round(p.confidence * 100)}%</p>}
            </div>
            <span className="earned"><strong>{p.earned}</strong>/{p.max_score}</span>
          </li>
        ))}
      </ol>
      <details>
        <summary>解答例を見る</summary>
        <p className="model-answer">{result.model_answer}</p>
      </details>
      <p className="note">部分点の合計が20点以上で満点になるように換算しています。AI の採点なので、誤りがあるかもしれません。</p>
    </section>
  );
}
