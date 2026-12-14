# Tic Tac Toe — Frontend (Next.js + TypeScript)

Flask + JavaScript で実装していた画面を、Next.js + TypeScript に置き換えたフロントエンドです。
ゲームのロジック・認証・状態管理は Flask と PostgreSQL が担当します。フロントエンドは **静的ファイルとして書き出され（`output: 'export'`）、S3 + CloudFront から配信できます。** サーバー処理（Server Actions・middleware）や DB への接続はなく、ブラウザから Flask API を呼び出して結果を表示し、操作を送るだけです。

## Requirements
- Node.js 24 以上（npm が使えることと、セキュリティーサポート継続中のバージョン）
- バックエンド（Flask + PostgreSQL）が起動できること → 手順はプロジェクトルートの [README](../README.md) を参照

## Setup

```bash
cd frontend
npm install
```

### 環境変数

| 変数名 | 内容 | 既定値 |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | Flask API の接続先。**ビルド時に静的ファイルへ埋め込まれる**。空なら画面と同じ Origin の `/api/...` を呼ぶ | 空 |

ローカルでは `frontend/.env.example` をコピーして `frontend/.env.local` を作ります。

```bash
cp .env.example .env.local     # NEXT_PUBLIC_API_BASE_URL=http://localhost:5001
```

> `.env.local` を変更したら `npm run dev` を再起動してください（本番用は `npm run build` をやり直し）。
> Flask 側の `ALLOWED_ORIGINS` に、画面の Origin（`http://localhost:3000` など）を入れておく必要があります。

## 起動方法

ターミナルを2つ使います。

**1. バックエンド（プロジェクトのルートで実行）**

```bash
docker compose up -d      # PostgreSQL を起動（healthy になるまで待つ）
python app.py             # Flask を起動（http://127.0.0.1:5001）
```

**2. フロントエンド（`frontend/` で実行）**

```bash
npm run dev
```

ブラウザで [http://localhost:3000](http://localhost:3000) を開きます。未ログインなら `/login` に移動するので、`/signup` で登録してください。

### 静的エクスポート

```bash
npm run build     # out/ に静的ファイルを書き出す（S3 に置くファイルと同じもの）
npm run serve     # out/ を http://localhost:8080 で配信して確認する
```

Flask の `ALLOWED_ORIGINS` に `http://localhost:8080` を含めておきます。S3 + CloudFront へのデプロイ方法はルートの [README](../README.md#本番デプロイs3--cloudfront) を参照してください。

## 仕組み

ブラウザは、画面を配信するサーバー（`next dev` や S3 / CloudFront）と、`NEXT_PUBLIC_API_BASE_URL` の Flask の両方と通信します。
fetch は `credentials: "include"` で cookie を送るため、Flask 側で CORS（`ALLOWED_ORIGINS`）を許可しています。
静的ファイルにはサーバー側の保護がないため、`/` を開くとブラウザから `GET /api/me` を呼び、未ログイン（`401`）なら `/login` へ移動します。

| メソッド | パス | 内容 |
|---|---|---|
| POST | `/api/signup` | ユーザー登録（成功すると cookie を発行） |
| POST | `/api/login` | ログイン（成功すると cookie を発行） |
| GET | `/api/me` | ログイン中のユーザー名を取得（未ログインは `401`） |
| POST | `/api/logout` | ログアウト（DB のセッション削除 + cookie 削除） |
| GET | `/api/state` | 現在のゲーム状態を取得（読み取り専用。ページ再読み込み時の復元にも使用。ゲームがなければ `404`） |
| POST | `/api/start` | 新しいゲームを開始（ゲームの作成はここだけ） |
| POST | `/api/play/<position>` | マス（0〜8）を選択 |

初回表示では、`Game.tsx` の `useEffect` が `GET /api/state` を呼び、`404`（ゲームなし）のときだけ `POST /api/start` を呼びます。
`useEffect` のクリーンアップで「古い実行」を無視するため、開発時の React Strict Mode で Effect が2回走っても、ゲームの作成は1回だけです。

## ディレクトリ構成

```
frontend/
├── app/
│   ├── layout.tsx            # 共通レイアウト
│   ├── globals.css
│   ├── page.tsx              # ゲーム画面（GET /api/me でログインを確認）
│   ├── login/page.tsx        # ログイン
│   └── signup/page.tsx       # ユーザー登録
├── components/
│   ├── Game.tsx              # 状態管理・ゲーム API 呼び出し
│   ├── Board.tsx             # 盤面
│   ├── Cell.tsx              # 1マス
│   ├── StatusMessage.tsx     # メッセージ表示
│   ├── RestartButton.tsx     # RESTART ボタン
│   ├── LogoutButton.tsx      # ログアウト
│   ├── RedirectIfAuthenticated.tsx  # ログイン済みなら / へ移動
│   └── game.module.css       # スタイル
├── ui/                       # login-form / signup-form
├── lib/
│   ├── api.ts                # Flask API 呼び出し（ゲーム・認証）とエラー処理
│   └── definitions.ts        # フォームの状態の型
├── types/
│   └── game.ts               # API レスポンスの型（GameState）
└── next.config.ts            # output: 'export'（静的エクスポート）
```

## 動作確認

1. マスを選ぶと X と O が交互に表示される。
2. 縦・横・斜めを揃えると勝者が表示され、勝ったマスが強調される。盤面は操作できなくなる。
3. 9マス埋まって勝者がいない場合、`Draw!` が表示される。
4. ゲーム終了後に `RESTART` を押すと、盤面が空になる。
5. 対局の途中でページを再読み込みしても、盤面が保持されている。
6. Flask を停止した状態でマスを選ぶと、エラーメッセージが表示される。
7. ログアウトすると `/login` に移動し、その状態で `/` を開いても `/login` に戻される。
8. `npm run build && npm run serve` で配信した `out/` でも、1〜7 が同じように動く。

## Troubleshooting

| 症状 | 原因と対処 |
|---|---|
| `Missing script: "dev"` | `frontend/` ではない場所で実行している。`cd frontend` してから `npm run dev` |
| `/api/state` が 403 | macOS の AirPlay レシーバーが 5000 番ポートを使っている。Flask は 5001 番で起動する（既定） |
| `/api/state` が 500 | Flask または PostgreSQL に問題がある。Flask 側のターミナルのエラーを確認し、`docker compose ps` で DB が healthy か確認する |
| 画面が「サーバーに接続できませんでした」になる | Flask が起動していない、`NEXT_PUBLIC_API_BASE_URL` が違う、または CORS で拒否されている（ブラウザのコンソールを確認）。設定を直したら `npm run dev` を再起動する |
| POST が `403`（`forbidden_origin`） | 画面の Origin が Flask の `ALLOWED_ORIGINS` に入っていない |