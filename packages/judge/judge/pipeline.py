"""問題文と解答例から採点基準を作り、そのまま学生の解答を採点する。

使い方: uv run python -m judge.pipeline data/data.txt data/answers_sample.csv

採点結果は results/results.csv に保存する（-o で変更できる）。
採点基準は問題文と同じ場所に data_rubric.json として保存し、2回目からはそれを使う（手で直した配点も残る）。
作り直すときは --remake を付ける。
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from typesafe_sdk import TypeSafeClient

from judge.grade import grade_all, load_answers, load_rubric, print_results, save_results
from judge.make_rubric import MODEL, WORKERS, JudgeError, make_rubric, print_rubric, save_rubric, source_hash


def main():
    parser = argparse.ArgumentParser(description="採点基準の作成から採点までを通しで行う")
    parser.add_argument("source", help="問題文と解答例のテキスト")
    parser.add_argument("answers", help="解答の CSV（列: 学生, 問題ID, 解答）")
    parser.add_argument("-o", "--output", default="results/results.csv")
    parser.add_argument("--remake", action="store_true", help="採点基準を作り直す（手で直した内容は消える）")
    args = parser.parse_args()
    rubric_path = Path(args.source).with_name(Path(args.source).stem + "_rubric.json")

    load_dotenv()
    with TypeSafeClient(model=MODEL) as client, ThreadPoolExecutor(WORKERS) as pool:
        if args.remake or not rubric_path.exists():
            rubric = make_rubric(client, pool, args.source)
            save_rubric(rubric_path, rubric)
            print_rubric(rubric)
            print(f"\n採点基準を {rubric_path} に保存しました")
        elif json.loads(rubric_path.read_text(encoding="utf-8"))["source_sha256"] != source_hash(args.source):
            raise JudgeError(f"{args.source} が {rubric_path} の作成後に変更されています。--remake を付けて作り直してください")
        else:
            print(f"既存の採点基準 {rubric_path} を使います")

        questions = load_rubric(rubric_path, client, pool)
        rows = load_answers(args.answers, questions)
        results = grade_all(client, pool, questions, rows)

    save_results(args.output, rows, results)
    print_results(rows, results)
    print(f"\n採点結果を {args.output} に保存しました")


if __name__ == "__main__":
    try:
        main()
    except JudgeError as e:
        raise SystemExit(str(e))
