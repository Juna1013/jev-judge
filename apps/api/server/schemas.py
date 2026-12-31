"""API でやり取りするデータの形。"""

from typing import Literal

from pydantic import BaseModel, Field

from judge.grade import ERROR
from judge.make_rubric import FULL_SCORE


class ErrorBody(BaseModel):
    detail: str = Field(description="利用者に見せられるエラーの説明")


class Question(BaseModel):
    id: str = Field(description="Q1, Q2, …")
    theme: str = Field(description="授業のテーマ。ないときは空")
    question: str


class AnswerIn(BaseModel):
    answer: str = Field(max_length=5000, description="空欄は0点になる")


class PointResult(BaseModel):
    text: str = Field(description="採点ポイント。解答に書かれているべき内容")
    max_score: int
    earned: float
    judgement: Literal["full", "partial", "keyword", "none"] = Field(
        description="full: ○ 満点 / partial: △ 半分 / keyword: ▽ 語だけで4分の1 / none: × 0点"
    )
    matched_keywords: list[str] = Field(description="keyword のときに見つかった語")
    confidence: float = Field(description="判定の確率（0〜1）")
    needs_review: bool


class GradeResult(BaseModel):
    score: float = Field(description="得点（素点の8割換算、0.5点きざみ）")
    raw_score: float = Field(description="素点（部分点の合計）")
    max_score: int
    needs_review: bool = Field(description="判定に迷いがあり、人が確認したほうがよい")
    contradiction_suspected: bool = Field(description="解答例と矛盾する記述がありそう")
    points: list[PointResult]
    model_answer: str = Field(description="解答例")


JUDGEMENTS = {"○": "full", "△": "partial", "▽": "keyword", "×": "none"}


def to_result(result, model_answer):
    """judge.grade.grade の戻り値を API の形にする。"""
    return GradeResult(
        score=result["score"],
        raw_score=result["raw"],
        max_score=FULL_SCORE,
        needs_review=result["review"],
        contradiction_suspected=result["error"] > ERROR,
        points=[
            PointResult(
                text=p["text"],
                max_score=p["score"],
                earned=p["earned"],
                judgement=JUDGEMENTS[p["mark"]],
                matched_keywords=p["words"],
                confidence=round(p["prob"], 3),
                needs_review=not p["sure"],
            )
            for p in result["points"]
        ],
        model_answer=model_answer,
    )
