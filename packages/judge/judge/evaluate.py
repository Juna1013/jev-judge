"""data/eval_cases.json（人が付けた正解）と自動採点を比べ、採点の精度を測る。

使い方: uv run python -m judge.evaluate

labels は data_rubric.json のポイントごとの正解で、1=すべて、0.5=一部、0=書かれていない。
"all" は全ポイント1、"none" は全ポイント0。error は誤った記述の有無。
キーワードによる加点（▽）は正解ラベルの対象外で、正解の得点にもそのまま足して比べる。
answer が "@model" なら解答例をそのまま使う。採点基準を作り直したら labels も見直すこと。
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from typesafe_sdk import TypeSafeClient

from judge.grade import CREDIT, ERROR, FULL_SCORE, convert, describe, grade, load_rubric
from judge.make_rubric import MODEL, WORKERS

DATA = Path(__file__).parents[3] / "data"  # リポジトリのルートの data/
load_dotenv()
cases = json.loads((DATA / "eval_cases.json").read_text(encoding="utf-8"))


def run(case):
    q = rubric[case["id"]]
    return grade(client, q, q["model_answer"] if case["answer"] == "@model" else case["answer"])


with TypeSafeClient(model=MODEL) as client, ThreadPoolExecutor(WORKERS) as pool:
    rubric = load_rubric(DATA / "data_rubric.json", client, pool)
    results = list(pool.map(run, cases))

gaps, total, wrong, wrong_sure, error_ok = {}, 0, 0, 0, 0
for case, res in zip(cases, results):
    n = len(res["points"])
    labels = {"all": [1] * n, "none": [0] * n}[case["labels"]] if isinstance(case["labels"], str) else case["labels"]
    if len(labels) != n:
        raise SystemExit(f"{case['id']} {case['kind']}: labels が {len(labels)} 個ですが、採点ポイントは {n} 個です")
    expected = convert(sum(label * p["score"] or (p["earned"] if p["words"] else 0) for label, p in zip(labels, res["points"])))
    gaps.setdefault(case["kind"], []).append(abs(res["score"] - expected))
    error_ok += (res["error"] > ERROR) == bool(case["error"])
    print(f"{case['id']} {case['kind']}  {res['score']:g}点 (正解 {expected:g}点)" + ("  [要確認]" if res["review"] else ""))
    for p in res["points"]:
        if p["words"]:
            print(f"    {describe(p)}")
    for label, p in zip(labels, res["points"]):
        total += 1
        if CREDIT[p["level"]] != label:
            wrong += 1
            wrong_sure += p["sure"]
            print(f"    正解={label:g}  {describe(p)}")

every = [g for gs in gaps.values() for g in gs]
print(f"\n採点ポイント {total} 件: 一致 {total - wrong} ({100 * (total - wrong) / total:.0f}%), 不一致 {wrong}（うち要確認の印なし {wrong_sure}）")
print(f"得点のずれ（{FULL_SCORE}点満点）: 平均 {sum(every) / len(every):.1f} 点, 最大 {max(every):g} 点")
for kind, gs in gaps.items():
    print(f"  {kind}: {len(gs)} 件, 平均 {sum(gs) / len(gs):.1f} 点, 最大 {max(gs):g} 点")
print(f"誤記述の検出: {error_ok}/{len(cases)} 件で一致")
