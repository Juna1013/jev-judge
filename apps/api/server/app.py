"""記述問題の採点 API。問題の一覧を返し、送られた解答を1件ずつ採点する。

起動: npm run dev:api
API の一覧と試し打ち: http://127.0.0.1:8000/docs

問題と採点基準は data/data_rubric.json から起動時に読む。作り方は packages/judge を参照。
ログイン機能はないので、このままインターネットに公開しないこと。
"""

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typesafe_sdk import TypeSafeClient, TypeSafeError

from judge.grade import grade, load_rubric
from judge.make_rubric import MODEL, WORKERS
from server.schemas import AnswerIn, ErrorBody, GradeResult, Question, to_result

ROOT = Path(__file__).parents[3]  # リポジトリのルート
LOCAL_FRONTENDS = "http://localhost:5173,http://127.0.0.1:5173"
log = logging.getLogger("uvicorn.error")


def create_app(make_client=lambda: TypeSafeClient(model=MODEL), rubric_path=ROOT / "data" / "data_rubric.json"):
    load_dotenv(ROOT / ".env")

    @asynccontextmanager
    async def lifespan(app):
        with make_client() as client:
            with ThreadPoolExecutor(WORKERS) as pool:
                app.state.rubric = load_rubric(rubric_path, client, pool)
            app.state.client = client
            yield

    app = FastAPI(title="記述問題の採点 API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in os.environ.get("FRONTEND_ORIGINS", LOCAL_FRONTENDS).split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/questions", summary="問題の一覧")
    def list_questions() -> list[Question]:
        return [Question(id=q["id"], theme=q.get("theme", ""), question=q["question"]) for q in app.state.rubric.values()]

    @app.post(
        "/api/questions/{question_id}/grade",
        summary="解答を採点する", responses={code: {"model": ErrorBody} for code in (404, 502)},
    )
    def grade_answer(question_id: str, body: AnswerIn) -> GradeResult:
        question = app.state.rubric.get(question_id)
        if not question:
            raise HTTPException(404, "問題が見つかりません")
        try:
            result = grade(app.state.client, question, body.answer)
        except TypeSafeError as e:
            log.error("Jev の呼び出しに失敗しました", exc_info=e)
            raise HTTPException(502, "採点サービス（Jev）の呼び出しに失敗しました。時間をおいて、もう一度採点してください。")
        return to_result(result, question["model_answer"])

    return app


app = create_app()
