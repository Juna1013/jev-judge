"""採点基準（make_rubric.py で作る JSON）に沿って、記述問題の解答を Jev で採点する。

使い方: uv run python -m judge.grade data/data_rubric.json data/answers_sample.csv
解答の CSV の列: 学生, 問題ID, 解答

ポイントごとに「書かれていない・一部・すべて」を Jev が判定し、
0点・半分・満点の部分点にする。「書かれていない」場合も、キーワードか似た語が
使われていれば配点の4分の1を付ける（▽）。部分点の合計（素点）が満点の8割に
達したら満点とし、それ未満は同じ割合で換算する。計算はすべてこのコードで行う。
"""

import argparse
import csv
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from typesafe_sdk import Noul, Score, TypeSafeClient

from judge.make_rubric import FULL_SCORE, MODEL, WORKERS, JudgeError, add_keywords, save_rubric

FULL_RATE = 0.8  # 素点が満点のこの割合に達したら満点にする
KEYWORD_CREDIT = 0.25  # キーワードだけのときにもらえる配点の割合
SIMILAR = 0.7  # 似た語が使われている確率がこれ以上なら、キーワードがあるとみなす
SURE = 0.7  # 判定の確率がこれより低いポイントは「要確認」にする
ERROR = 0.3  # 誤った記述がある確率がこれを超えたら「要確認」にする

MARKS = ["×", "△", "○"]
CREDIT = [0, 0.5, 1]  # ×, △, ○ のときにもらえる配点の割合
LEVELS = [
    "`point` の内容が書かれていない。または、逆の内容や誤った内容が書かれている。関連する単語が並んでいるだけの場合も含む。",
    "`point` の内容の一部だけが正しく書かれていて、残りは書かれていない。",
    "`point` の主な内容がすべて正しく書かれている。言い回しや用語が違っていてもよい。かっこ内の補足は書かれていなくてもよく、例の列挙は1つ以上あればよい。",
]


def load_rubric(path, client, pool):
    """採点基準を読み込む。キーワードがないポイントには付けて保存する（配点などは変えない）。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = data["questions"] if isinstance(data, dict) else data
    if add_keywords(client, pool, questions):
        save_rubric(path, data)
        print(f"{path} にキーワードを追加しました")
    rubric = {q["id"]: q for q in questions}
    for q in rubric.values():
        total = sum(p["score"] for p in q["points"])
        if total != FULL_SCORE:
            raise JudgeError(f"{path} の {q['id']}: 配点の合計が {total} 点です（{FULL_SCORE} 点にしてください）")
    return rubric


def load_answers(path, rubric):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise JudgeError(f"{path} に解答が1件もありません")
    if missing := {"学生", "問題ID", "解答"} - rows[0].keys():
        raise JudgeError(f"{path} に列がありません: {', '.join(sorted(missing))}")
    if unknown := {r["問題ID"] for r in rows} - rubric.keys():
        raise JudgeError(f"採点基準にない問題ID: {', '.join(sorted(map(str, unknown)))}")
    return rows


def build_questions(q, answer):
    questions = {
        f"p{i}": Score(
            instructions={
                "question": "`student_answer` には、`model_answer` の中の `point` の内容がどのくらい書かれているか？",
                "point": point["text"],
                "model_answer": q["model_answer"],
            },
            criteria=LEVELS,
        )
        for i, point in enumerate(q["points"])
    }
    for i, point in enumerate(q["points"]):
        for j, word in enumerate(point["keywords"]):
            if word not in answer:  # 同じ語があれば聞くまでもない
                questions[f"p{i}_w{j}"] = Noul(
                    instructions={
                        "question": "`student_answer` の中で、`word` と同じ意味の語、またはよく似た意味の語が使われているか？",
                        "word": word,
                    },
                    criteria={
                        "true": "`word` の言い換え、略語、表記ゆれ、日常語での表現など、同じものを指す語が使われている。",
                        "false": "`word` と同じものを指す語は使われていない。関係のある話題や、別のものを指す語があるだけの場合も含む。",
                    },
                )
    questions["error"] = Noul(
        instructions={
            "question": "`student_answer` には `model_answer` と矛盾する誤った記述があるか？",
            "model_answer": q["model_answer"],
        },
        criteria={
            "true": "`model_answer` の内容と食い違う、誤った記述がある。",
            "false": "食い違う記述はない。説明が足りないだけの場合や、`model_answer` にない内容を補足しているだけの場合も含む。",
        },
    )
    return questions


def convert(raw):
    """素点を得点に換算する。満点の8割で満点、0.5点きざみ。"""
    return min(FULL_SCORE, math.floor(raw / FULL_RATE * 2 + 0.5) / 2)


def grade(client, q, answer):
    """1つの解答を採点する。"""
    answer = (answer or "").strip()
    if answer:
        response = client.system_one(
            state={"question": q["question"], "student_answer": answer},
            questions=build_questions(q, answer),
        )
        probabilities = [response.scores[f"p{i}"].probabilities for i in range(len(q["points"]))]
        nouls = {name: a.noul for name, a in response.nouls.items()}
        error = nouls["error"]
        found = [
            [w for j, w in enumerate(p["keywords"]) if nouls.get(f"p{i}_w{j}", 1.0) >= SIMILAR]
            for i, p in enumerate(q["points"])
        ]
    else:
        probabilities, error = [{0: 1.0}] * len(q["points"]), 0.0  # 空欄は0点
        found = [[]] * len(q["points"])

    points = []
    for point, probs, words in zip(q["points"], probabilities, found):
        level = max(probs, key=probs.get)
        by_keyword = level == 0 and bool(words)
        points.append({
            "text": point["text"],
            "score": point["score"],
            "level": level,
            "mark": "▽" if by_keyword else MARKS[level],
            "earned": point["score"] * (KEYWORD_CREDIT if by_keyword else CREDIT[level]),
            "words": words if by_keyword else [],
            "prob": probs[level],
            "sure": probs[level] >= SURE,
        })
    raw = sum(p["earned"] for p in points)
    return {
        "score": convert(raw),
        "raw": raw,
        "points": points,
        "error": error,
        "review": error > ERROR or not all(p["sure"] for p in points),
    }


def describe(p):
    note = "" if p["sure"] else "  ←要確認"
    words = f"  語: {'、'.join(p['words'])}" if p["words"] else ""
    return f"{p['mark']} {p['earned']:g}/{p['score']}点  {p['text']}（確率 {p['prob']:.2f}）{words}{note}"


def grade_all(client, pool, rubric, rows):
    return list(pool.map(lambda r: grade(client, rubric[r["問題ID"]], r["解答"]), rows))


def write_csv(f, rows, results):
    writer = csv.writer(f)
    writer.writerow(["学生", "問題ID", "得点", "満点", "正答率(%)", f"素点（{FULL_SCORE * FULL_RATE:g}点以上で満点）", "要確認", "誤記述の確率", "部分点の内訳"])
    for row, res in zip(rows, results):
        writer.writerow([
            row["学生"], row["問題ID"], f"{res['score']:g}", FULL_SCORE, round(100 * res["score"] / FULL_SCORE), f"{res['raw']:g}",
            "要確認" if res["review"] else "", f"{res['error']:.2f}",
            "\n".join(describe(p) for p in res["points"]),
        ])


def save_results(path, rows, results):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        write_csv(f, rows, results)


def print_results(rows, results):
    for row, res in zip(rows, results):
        rate = 100 * res["score"] / FULL_SCORE
        print(f"\n{row['学生']} {row['問題ID']}  {res['score']:g}/{FULL_SCORE}点（正答率 {rate:.0f}%、素点 {res['raw']:g}）" + ("  [要確認]" if res["review"] else ""))
        for p in res["points"]:
            print("  " + describe(p))
        if res["error"] > ERROR:
            print(f"  ! 誤った記述の可能性（確率 {res['error']:.2f}）")


def main():
    parser = argparse.ArgumentParser(description="採点基準に沿って解答を採点する")
    parser.add_argument("rubric", help="採点基準の JSON")
    parser.add_argument("answers", help="解答の CSV（列: 学生, 問題ID, 解答）")
    parser.add_argument("-o", "--output", default="results/results.csv")
    args = parser.parse_args()

    load_dotenv()
    with TypeSafeClient(model=MODEL) as client, ThreadPoolExecutor(WORKERS) as pool:
        rubric = load_rubric(args.rubric, client, pool)
        rows = load_answers(args.answers, rubric)
        results = grade_all(client, pool, rubric, rows)
    save_results(args.output, rows, results)
    print_results(rows, results)
    print(f"\n{args.output} に保存しました")


if __name__ == "__main__":
    try:
        main()
    except JudgeError as e:
        raise SystemExit(str(e))
