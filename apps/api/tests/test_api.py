"""API のテスト。Jev は偽物に置き換えるので、通信も料金も発生しない。

使い方: npm test
"""

import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient
from typesafe_sdk import Score, TypeSafeError

from judge.make_rubric import pair_up
from server.app import create_app

RUBRIC = {"questions": [{
    "id": "Q1",
    "theme": "植物",
    "question": "光合成について述べなさい。",
    "model_answer": "光で糖を作る反応である。葉緑体で行われる。",
    "points": [
        {"score": 15, "text": "光で糖を作る反応である。", "keywords": []},
        {"score": 10, "text": "葉緑体で行われる。", "keywords": ["葉緑体"]},
    ],
}]}


class FakeJev:
    """「正解」を含む解答なら全ポイント○、それ以外は×と答える。"""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def system_one(self, state, questions):
        answer = state["student_answer"]
        if "故障" in answer:
            raise TypeSafeError("secret detail")
        level = 2 if "正解" in answer else 0
        return NS(
            scores={n: NS(probabilities={level: 0.9, 1: 0.1}) for n, q in questions.items() if isinstance(q, Score)},
            nouls={n: NS(noul=0.0) for n, q in questions.items() if not isinstance(q, Score)},
        )


@pytest.fixture
def api(tmp_path):
    path = tmp_path / "rubric.json"
    path.write_text(json.dumps(RUBRIC), encoding="utf-8")
    with TestClient(create_app(FakeJev, path)) as client:
        yield client


def grade(api, answer, question_id="Q1"):
    return api.post(f"/api/questions/{question_id}/grade", json={"answer": answer})


def test_question_list_does_not_reveal_answers(api):
    assert api.get("/api/questions").json() == [{"id": "Q1", "theme": "植物", "question": "光合成について述べなさい。"}]


def test_grading(api):
    full = grade(api, "正解").json()
    assert (full["score"], full["max_score"], full["needs_review"]) == (25, 25, False)
    assert [p["judgement"] for p in full["points"]] == ["full", "full"]
    assert full["model_answer"] == RUBRIC["questions"][0]["model_answer"]

    word = grade(api, "葉緑体").json()
    assert (word["raw_score"], word["score"]) == (2.5, 3)
    assert word["points"][1]["judgement"] == "keyword" and word["points"][1]["matched_keywords"] == ["葉緑体"]

    assert grade(api, " \n").json()["score"] == 0


def test_errors(api):
    assert grade(api, "正解", "Q9").status_code == 404
    assert grade(api, "あ" * 5001).status_code == 422
    failed = grade(api, "故障")
    assert failed.status_code == 502 and "Jev" in failed.json()["detail"] and "secret" not in failed.text


def test_cors_allows_only_the_frontend(api):
    def allowed(origin):
        headers = {"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
        return api.options("/api/questions/Q1/grade", headers=headers).headers.get("access-control-allow-origin")

    assert allowed("http://localhost:5173") == "http://localhost:5173"
    assert allowed("https://evil.example") is None


def test_real_rubric_loads():
    with TestClient(create_app(FakeJev)) as api:
        themes = [q["theme"] for q in api.get("/api/questions").json()]
    assert themes == ["加速度計"] * 6 + ["RF-ID"] * 3


def test_heading_becomes_theme_of_following_questions():
    lines = ["＜植物＞", "問1", "答1", "問2", "答2", "＜動物＞", "問3", "答3"]
    kinds = ["heading", "question", "answer", "question", "answer", "heading", "question", "answer"]
    assert [item["theme"] for item in pair_up(lines, kinds)] == ["植物", "植物", "動物"]
