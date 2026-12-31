import { useEffect, useState, type FormEvent } from "react";
import { flushSync } from "react-dom";
import { getQuestions, gradeAnswer, type GradeResult, type Question } from "./api";
import { Result } from "./Result";

/** 1問分の入力と結果。問題を切り替えても残るように、問題ごとに持つ。 */
interface Sheet {
  answer: string;
  grading: boolean;
  error: string;
  graded: { answer: string; result: GradeResult } | null;
}

const BLANK: Sheet = { answer: "", grading: false, error: "", graded: null };

/** 配色の切り替え。最初の配色は index.html で決めている */
function ModeButton() {
  const [mode, setMode] = useState(document.documentElement.dataset.mode);
  const next = mode === "dark" ? "light" : "dark";

  function apply() {
    document.documentElement.dataset.mode = next;
    flushSync(() => setMode(next));
  }

  function toggle() {
    // 画面全体をゆっくり重ねて切り替える（速さは style.css）。対応していないブラウザと、動きを減らす設定ではすぐに切り替える
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (document.startViewTransition && !still) document.startViewTransition(apply);
    else apply();
    try { localStorage.setItem("color-mode", next); } catch { /* 保存できない環境では、開いている間だけ切り替わる */ }
  }

  return <button className="mode" onClick={toggle}>{next === "dark" ? "ダークモードにする" : "ライトモードにする"}</button>;
}

export function App() {
  const [questions, setQuestions] = useState<Question[]>([]);
  const [loadError, setLoadError] = useState("");
  const [selected, setSelected] = useState("");
  const [sheets, setSheets] = useState<Record<string, Sheet>>({});

  function load() {
    setLoadError("");
    getQuestions().then(
      (list) => {
        setQuestions(list);
        setSelected(list[0]?.id ?? "");
      },
      (e: Error) => setLoadError(e.message),
    );
  }
  useEffect(load, []);

  const themes = [...new Set(questions.map((q) => q.theme))];
  const question = questions.find((q) => q.id === selected);
  const sheet = sheets[selected] ?? BLANK;

  function update(id: string, part: Partial<Sheet>) {
    setSheets((all) => ({ ...all, [id]: { ...(all[id] ?? BLANK), ...part } }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const { id } = question!;
    const { answer } = sheet;
    update(id, { grading: true, error: "" });
    try {
      update(id, { grading: false, graded: { answer, result: await gradeAnswer(id, answer) } });
    } catch (e) {
      update(id, { grading: false, error: (e as Error).message });
    }
  }

  return (
    <main>
      <ModeButton />
      {loadError && (
        <div className="card load-error">
          <p className="error" role="alert">{loadError}</p>
          <button onClick={load}>もう一度読み込む</button>
        </div>
      )}
      {question && (
        <>
          <nav className="themes" aria-label="問題を選ぶ">
            {themes.map((theme) => (
              <section key={theme} className="theme">
                {theme && <h2>{theme}</h2>}
                <ul className="questions">
                  {questions.filter((q) => q.theme === theme).map((q) => {
                    const graded = sheets[q.id]?.graded;
                    return (
                      <li key={q.id}>
                        <button aria-current={q.id === selected ? "true" : undefined} onClick={() => setSelected(q.id)}>
                          <span className="question-id">{q.id}</span>
                          <span className="question-text">{q.question}</span>
                          {graded && <span className="nav-score">{graded.result.score}点</span>}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </nav>
          <div className="work">
            <form className="card" onSubmit={submit}>
              <h2><span className="question-id">{question.id}</span>{question.question}</h2>
              <textarea
                rows={8}
                maxLength={5000}
                aria-label="解答"
                placeholder="ここに解答を書いてください"
                value={sheet.answer}
                onChange={(e) => update(selected, { answer: e.target.value })}
              />
              {sheet.error && <p className="error" role="alert">{sheet.error}</p>}
              <div className="actions">
                <span className="count">{sheet.answer.length}文字</span>
                <button className="primary" disabled={sheet.grading || !sheet.answer.trim()}>
                  {sheet.grading ? "採点しています…" : "採点する"}
                </button>
              </div>
            </form>
            {sheet.graded && (
              <Result key={selected} result={sheet.graded.result} changed={sheet.graded.answer !== sheet.answer} />
            )}
          </div>
        </>
      )}
    </main>
  );
}
