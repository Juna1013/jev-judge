# 記述問題の採点 API

問題の一覧を返し、送られた解答を1件ずつ採点する API です。起動方法は [README](../README.md) にあります。

- **ベース URL**: `http://127.0.0.1:8000`
- **全項目の定義と試し打ち**: `http://127.0.0.1:8000/docs`

ブラウザから呼べるのは、`localhost` か `127.0.0.1` の 5173 番で動く画面だけです。変えるときは、ルートの `.env` に `FRONTEND_ORIGINS=http://localhost:3000` のように書きます（カンマ区切り）。

## `GET /api/questions`

問題の一覧を返します。`theme` は授業のテーマで、ないときは空文字です。解答例と採点ポイントは含みません。

```json
[{ "id": "Q1", "theme": "植物", "question": "光合成について述べなさい。" }]
```

## `POST /api/questions/{id}/grade`

解答を採点して、結果をそのまま返します（1秒前後）。解答は5000文字までで、保存はしません。

```json
{ "answer": "光で糖を作る反応である。" }
```

```json
{
  "score": 6.5,
  "raw_score": 5,
  "max_score": 25,
  "needs_review": true,
  "contradiction_suspected": false,
  "points": [
    {
      "text": "光のエネルギーを使って糖を作る反応である。",
      "max_score": 5,
      "earned": 5,
      "judgement": "full",
      "matched_keywords": [],
      "confidence": 0.62,
      "needs_review": true
    }
  ],
  "model_answer": "光合成は、光のエネルギーを使って…"
}
```

- **`score` と `raw_score`**: `raw_score` は部分点の合計です。20点以上で満点になるように換算した `score` が得点です。
- **`needs_review`**: 判定に迷いがあるときに `true` になります。`false` でも誤判定はあります。
- **`contradiction_suspected`**: 解答例と矛盾する記述がありそうなときに `true` になります。減点はしていません。

| `judgement` | 記号 | もらえる点 |
|---|---|---|
| `full` | ○ | 満点 |
| `partial` | △ | 半分 |
| `keyword` | ▽ | 4分の1（内容は×だが、`matched_keywords` の語か似た語がある） |
| `none` | × | 0点 |

## エラー

| コード | 意味 | 本文 |
|---|---|---|
| 404 | 問題が見つからない | `{"detail": "説明"}` |
| 422 | 送った内容の形が違う、解答が長すぎる | FastAPI 標準の形 |
| 502 | Jev の呼び出しに失敗した。時間をおいて送り直す | `{"detail": "説明"}` |
