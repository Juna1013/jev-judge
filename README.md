# Jev Judge 📝

Jev Judge は、TypeSafe AI の Jev を使って記述問題の解答を自動採点するプロトタイプです。問題を選んで解答を書くと、1問25点満点で、採点ポイントごとの部分点つきで採点します。

## Scoring 💯

解答例から作った採点ポイントごとに、内容が書かれているかを Jev が判定します。

| 記号 | 判定 | もらえる点 |
|---|---|---|
| ○ | 書けている | 満点 |
| △ | 一部だけ書けている | 半分 |
| ▽ | 内容は書けていないが、キーワードか似た語がある | 4分の1 |
| × | 書けていない | 0点 |

部分点の合計が20点（8割）以上なら満点とし、それ未満は同じ割合で換算します。

同じ解答でも採点のたびに点が少し変わることがあり、誤判定もあります。成績に使う場合は、必ず人が確認してください。

## Setup locally 🖥️

Jev Judge の開発環境をローカルで立ち上げる場合は以下の手順に従ってください。

### Attention

- 事前に [Node.js](https://nodejs.org) (v22.12 以上) と [uv](https://docs.astral.sh/uv/) をインストールしておく必要があります。
- [TypeSafe](https://docs.typesafe.ai) の API キーが必要です。採点するたびに Jev の API を呼び出します。

### 1. clone git repository

```bash
git clone "https://github.com/Juna1013/jev-judge" && cd "./jev-judge"
```

### 2. install dependencies

```bash
npm install
uv sync
```

### 3. set API key

ルートに `.env` を作り、API キーを書きます。`.env` は Git の管理対象外です。

```bash
TYPESAFE_API_KEY=your_api_key
```

### 4. start development server

```bash
npm run dev
```

採点 API と画面が一緒に起動します。ブラウザで <http://localhost:5173> を開くと問題の一覧が表示されます。

API の一覧は <http://127.0.0.1:8000/docs> で確認できます。詳しい説明は [docs/api.md](docs/api.md) にあります。

## Make a rubric 📋

画面に出る問題と採点基準は `data/data_rubric.json` です。`data/data.txt`（問題文のあとに解答例を続けた文章）から Jev で作ります。

```bash
uv run python -m judge.make_rubric data/data.txt
```

作り直すと、手で直した内容は消えます。配点（1問の合計は25点）、採点ポイント、キーワードだけを変えるときは、`data/data_rubric.json` を直接編集してください。どちらの場合も、採点 API を再起動すると反映されます。

CSV の解答をまとめて採点することもできます。結果は `results/results.csv` に保存されます。

```bash
uv run python -m judge.pipeline data/data.txt data/answers_sample.csv
```

## Structure 📁

```
jev-judge/
├── apps/
│   ├── web/          画面（React + Vite）
│   └── api/          採点 API（FastAPI）とテスト
├── packages/
│   └── judge/        採点基準の作成と採点
├── data/             問題、採点基準、サンプル解答
└── docs/             API の説明
```

## Test 🧪

```bash
npm test
```

Jev を偽物に置き換えるので、API キーは不要です。採点精度は、`data/eval_cases.json` の正解ラベルと比べて測ります（こちらは Jev を呼び出します）。

```bash
uv run python -m judge.evaluate
```

## Deploy 🚀

`main` に push すると Vercel に自動でデプロイされます。画面と API の振り分けは [vercel.json](vercel.json) で設定しています。

### Attention

- Vercel の環境変数に `TYPESAFE_API_KEY` を登録してください。変更後は再デプロイが必要です。
- ログイン機能がないので、Vercel の Deployment Protection で **All Deployments** を保護してください。保護しないと、URL を知っている人が誰でも採点できます。

## Tech stack 🛠️

| 分類 | 技術 |
|---|---|
| 画面 | [React](https://react.dev) 19、[TypeScript](https://www.typescriptlang.org) 7、[Vite](https://vite.dev) 8 |
| 採点 API | [Python](https://www.python.org) 3.13、[FastAPI](https://fastapi.tiangolo.com)、[Uvicorn](https://uvicorn.dev) |
| 採点モデル | [TypeSafe AI](https://docs.typesafe.ai) の Jev（`typesafe-sdk`） |
| キーワードの抽出 | [Janome](https://mocobeta.github.io/janome/)（日本語の形態素解析） |
| テスト | [pytest](https://docs.pytest.org) |
| モノレポの管理 | npm workspaces、[uv](https://docs.astral.sh/uv/) workspaces |
| デプロイ | [Vercel](https://vercel.com) |
