# 記述採点（プロトタイプ）

問題を選んで解答を書くと、1問25点満点で、部分点つきで採点します。判定には TypeSafe の Jev を使います。

## 準備（最初の1回）

```bash
uv sync
npm install
```

ルートの `.env` に `TYPESAFE_API_KEY=...` を書きます。コマンドはすべてルートで実行します。

## 起動

```bash
npm run dev
```

採点サーバーと画面が一緒に起動します。止めるときは Ctrl+C を押します。片方だけなら `npm run dev:api` か `npm run dev:web` です。

http://localhost:5173 を開きます。ログイン機能がないので、自分のパソコンの中だけで使ってください。

## 問題と採点基準を変える（開発者向け）

画面に出る問題は `data/data_rubric.json` です。`data/data.txt`（問題文のあとに解答例を続けた文章）から Jev で作ります。

```bash
# data.txt を書き換えたあと、採点基準を作り直す（手で直した配点は消える）
uv run python -m judge.make_rubric data/data.txt

# 作り直しと、CSV の解答の一括採点を続けて行う
uv run python -m judge.pipeline data/data.txt data/answers_sample.csv --remake
```

配点（合計25点）、採点ポイント、キーワードは `data/data_rubric.json` を直接直せます。変更は、採点サーバーを再起動すると画面に反映されます。

## フォルダ

| フォルダ | 内容 |
|---|---|
| `apps/web/` | 画面（React + Vite） |
| `apps/api/` | 採点 API（FastAPI）とテスト。説明は [docs/api.md](docs/api.md) |
| `packages/judge/` | 採点基準の作成と採点。API と開発者用コマンドの両方が使う |
| `data/`, `results/` | 問題、採点基準、一括採点の入力と結果 |

npm（`package.json`）と uv（`pyproject.toml`）のワークスペースでまとめています。ライブラリは、使う側を指定して追加します。

```bash
npm install <名前> -w web
uv add --package judge-api <名前>   # packages/judge なら --package judge
```

テストは `npm test`、採点精度の測定は `uv run python -m judge.evaluate` で実行します。
# jev-judge
