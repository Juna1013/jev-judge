"""問題文と解答例のテキストから、1問25点満点の採点基準を自動で作る。

使い方: uv run python -m judge.make_rubric data/data.txt（結果は data/data_rubric.json）

1. 各行が見出し・問題文・解答例のどれかを Jev が判定する
2. 見出しをその後の問題のテーマにし、解答例を文ごとに分けて採点ポイントにする（コード）
3. 各ポイントの重要度を Jev が判定する
4. 重要度に比例して25点を割り振る（コード）
5. 各ポイントのキーワードを選ぶ（候補はコードで取り出し、Jev が選ぶ）
"""

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from janome.tokenizer import Tokenizer
from typesafe_sdk import Choice, Noul, Score, TypeSafeClient

MODEL = "jev-1.16.0"  # 更新で結果が変わらないように固定する
WORKERS = 4
FULL_SCORE = 25  # 1問の満点
KEYWORD = 0.7  # 専門的な語である確率がこれ以上ならキーワードにする

LINE_KINDS = {
    "question": "問題文。解答者に、説明や記述を求めている、または問いかけている。",
    "answer": "解答例の本文。事柄を説明している文章。",
    "heading": "見出し。章や分野の名前だけで、問いかけも説明もしていない。",
}
IMPORTANCE = [
    "前置きやつなぎの文で、採点の対象になる知識を含まない。",
    "補足。具体例、数値、細かい条件、将来の見通しなど、なくても解答として成り立つ内容。",
    "重要。構造、特徴、長所や短所など、解答に書かれているべき内容。",
    "中核。定義や動作原理など、これが書かれていないと問題に答えたことにならない内容。",
]


class JudgeError(Exception):
    """入力の内容が原因で処理できない。メッセージは利用者にそのまま見せてよい。"""


def source_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def classify_lines(client, pool, lines):
    def ask(i):
        state = {
            "previous_line": lines[i - 1] if i > 0 else None,
            "line": lines[i],
            "next_line": lines[i + 1] if i + 1 < len(lines) else None,
        }
        question = Choice(
            instructions="試験の問題と解答例を並べた資料の1行である `line` は、次のどれか？",
            criteria=LINE_KINDS,
        )
        return client.system_one(state=state, questions={"kind": question}).choices["kind"].choice

    return list(pool.map(ask, range(len(lines))))


def pair_up(lines, kinds):
    """問題文と、それに続く解答例を組にする。直前の見出しをテーマとして付ける。"""
    items, theme = [], ""
    for line, kind in zip(lines, kinds):
        if kind == "heading":
            theme = line.strip("＜＞<>【】■# 　")
        elif kind == "question":
            if items and not items[-1]["answer"]:
                items[-1]["question"] += "\n" + line  # 問題文が複数行にわたる場合
            else:
                items.append({"theme": theme, "question": line, "answer": []})
        elif kind == "answer":
            if not items:
                raise JudgeError(f"問題文より前に解答例があります: {line[:40]}")
            items[-1]["answer"].append(line)
    if not items:
        raise JudgeError("問題文が見つかりませんでした")
    if not items[-1]["answer"]:
        raise JudgeError(f"解答例がない問題があります: {items[-1]['question']}")
    return items


def split_sentences(lines):
    """「。」で文に分ける。かっこの中の「。」では分けない。"""
    sentences = []
    for line in lines:
        depth, current = 0, ""
        for char in line:
            current += char
            depth += (char in "（(「") - (char in "）)」")
            if char == "。" and depth <= 0:
                sentences.append(current)
                current = ""
        sentences.append(current)
    return [s.strip() for s in sentences if re.search(r"\w", s)]


def allocate(weights, total=FULL_SCORE):
    """重みに比例した整数の点数を、合計がちょうど total、各1点以上になるように割り振る。"""
    if len(weights) > total:
        raise JudgeError(f"採点ポイントが {len(weights)} 個あり、{total} 点に割り振れません")
    spare = total - len(weights)
    exact = [spare * w / sum(weights) for w in weights]
    scores = [1 + int(x) for x in exact]
    by_remainder = sorted(range(len(weights)), key=lambda i: exact[i] - int(exact[i]), reverse=True)
    for i in by_remainder[: total - sum(scores)]:
        scores[i] += 1
    return scores


def weigh(client, item):
    """採点ポイントに分け、重要度をもとに配点する。"""
    sentences = split_sentences(item["answer"])
    response = client.system_one(
        state={"question": item["question"], "model_answer": "\n".join(item["answer"])},
        questions={
            f"s{i}": Score(
                instructions={
                    "question": "`question` の採点で、`model_answer` の中の `sentence` はどのくらい重要か？",
                    "sentence": sentence,
                },
                criteria=IMPORTANCE,
            )
            for i, sentence in enumerate(sentences)
        },
    )
    answers = [response.scores[f"s{i}"] for i in range(len(sentences))]
    kept = [(s, a.score) for s, a in zip(sentences, answers) if max(a.probabilities, key=a.probabilities.get) > 0]
    if not kept:
        raise JudgeError(f"採点できる内容が解答例にありません: {item['question']}")
    scores = allocate([importance for _, importance in kept])
    return [
        {"score": score, "importance": round(importance, 2), "text": text}
        for (text, importance), score in zip(kept, scores)
    ]


def noun_phrases(tokenizer, text):
    """文から、連続する名詞をつなげた語を取り出す。"""
    phrases, current = [], ""
    for token in [*tokenizer.tokenize(text), None]:
        kind = token.part_of_speech.split(",") if token else ["", ""]
        if (kind[0] == "名詞" and kind[1] not in ("代名詞", "非自立", "副詞可能")) or kind[0] == "接頭詞":
            current += token.surface
            continue
        phrase = re.sub(r"(上|等|側|とも)$", "", current)
        if len(phrase) >= 2 and phrase not in phrases:
            phrases.append(phrase)
        current = ""
    return phrases


def add_keywords(client, pool, questions):
    """キーワードがまだないポイントに、キーワードを付ける。付けたら True を返す。

    問題文にある語は除く。同じ語で何度も点が入らないように、1つの語は最初のポイントだけに付ける。
    """
    targets = [q for q in questions if any("keywords" not in p for p in q["points"])]
    if not targets:
        return False
    tokenizer = Tokenizer()
    jobs = []
    for q in targets:
        used = {w for p in q["points"] for w in p.get("keywords", [])}
        for point in q["points"]:
            if "keywords" in point:
                continue
            words = [w for w in noun_phrases(tokenizer, point["text"]) if w not in q["question"] and w not in used]
            used.update(words)
            jobs.append((q, point, words))

    def choose(job):
        q, point, words = job
        if not words:
            return []
        response = client.system_one(
            state={"question": q["question"], "sentence": point["text"]},
            questions={
                f"w{i}": Noul(
                    instructions={
                        "question": "`sentence` の中の `word` は、解答に書かれていれば内容の理解を示す、重要なキーワードか？",
                        "word": word,
                    },
                    criteria={
                        "true": "専門用語や、この内容に特有の具体的な語である。",
                        "false": "利用、変化、構成、発生など、どんな文章にも出てくる一般的な語である。",
                    },
                )
                for i, word in enumerate(words)
            },
        )
        return [w for i, w in enumerate(words) if response.nouls[f"w{i}"].noul >= KEYWORD]

    for (_, point, _), keywords in zip(jobs, pool.map(choose, jobs)):
        point["keywords"] = keywords
    return True


def save_rubric(path, rubric):
    Path(path).write_text(json.dumps(rubric, ensure_ascii=False, indent=2), encoding="utf-8")


def make_questions(client, pool, text):
    """問題文と解答例の文章から、配点とキーワードの付いた問題のリストを作る。"""
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if not lines:
        raise JudgeError("問題文と解答例が空です")
    items = pair_up(lines, classify_lines(client, pool, lines))
    all_points = list(pool.map(lambda item: weigh(client, item), items))
    questions = [
        {
            "id": f"Q{n}",
            "theme": item["theme"],
            "question": item["question"],
            "model_answer": "\n".join(item["answer"]),
            "points": points,
        }
        for n, (item, points) in enumerate(zip(items, all_points), 1)
    ]
    add_keywords(client, pool, questions)
    return questions


def make_rubric(client, pool, path):
    text = Path(path).read_text(encoding="utf-8-sig")
    return {"source_sha256": source_hash(path), "questions": make_questions(client, pool, text)}


def print_rubric(rubric):
    for q in rubric["questions"]:
        print(f"\n{q['id']} {q['question']}（{sum(p['score'] for p in q['points'])}点）")
        for p in q["points"]:
            print(f"  {p['score']:2d}点  {p['text']}")
            print(f"        キーワード: {'、'.join(p['keywords']) or 'なし'}")


def main():
    parser = argparse.ArgumentParser(description="問題文と解答例から採点基準を作る")
    parser.add_argument("source", help="問題文と解答例のテキスト")
    parser.add_argument("-o", "--output", help="省略時は <source>_rubric.json")
    args = parser.parse_args()
    output = Path(args.output) if args.output else Path(args.source).with_name(Path(args.source).stem + "_rubric.json")

    load_dotenv()
    with TypeSafeClient(model=MODEL) as client, ThreadPoolExecutor(WORKERS) as pool:
        rubric = make_rubric(client, pool, args.source)
    save_rubric(output, rubric)
    print_rubric(rubric)
    print(f"\n{output} に保存しました")


if __name__ == "__main__":
    try:
        main()
    except JudgeError as e:
        raise SystemExit(str(e))
