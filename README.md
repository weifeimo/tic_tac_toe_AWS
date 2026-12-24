# Tic Tac Toe

Flask API + PostgreSQL + Next.js (TypeScript) で動く三目並べです。ユーザー登録・ログインができ、ゲームデータはユーザーごとに分離して保存されます。

- バックエンド：Flask（ゲームのロジックと API、ログイン状態の検証）、PostgreSQL（ユーザー・セッション・ゲーム状態の保存）
- フロントエンド：Next.js + TypeScript（`frontend/`）。**静的ファイルとして書き出し（`output: 'export'`）、S3 + CloudFront から配信します。** 画面表示だけを担当し、ユーザー登録・ログイン・ログアウトもゲームも、ブラウザから Flask API を呼び出して行います。Next.js 側にサーバー処理（Server Actions・middleware）や DB への接続はありません。
- Flask は AWS Lambda で実行できる構成（Docker イメージ + Lambda Web Adapter）にしてあり、ローカルでは SAM CLI と Docker で Lambda の実行環境を再現して確認できます（[Lambda 用の構成とローカルでの動作確認](#lambda-用の構成とローカルでの動作確認)）。AWS 上への作成・デプロイは含みません。
- Flask のセッション cookie（`flask_session`）には `game_id` だけを保存し、盤面などの状態は DB から取得します。

## 認証の仕組み

認証（誰か）も認可（そのデータにアクセスしてよいか）も Flask が担当します。Next.js は静的ファイルなので、ブラウザから API を呼び出して結果を表示するだけです。

| 項目 | 内容 |
|---|---|
| ユーザー登録・ログイン・ログアウト | Flask の `POST /api/signup`・`/api/login`・`/api/logout`（`auth_routes.py`）。画面側は `frontend/lib/api.ts` から呼び出す |
| パスワードの保存 | `scrypt` + ユーザーごとのランダムなソルト（`passwords.py`）。平文は保存しない |
| パスワードの照合 | 定数時間で比較。ユーザーが存在しない場合も同程度の時間をかけ、エラーメッセージも常に同じにする |
| ログイン状態 | DB の `sessions` テーブルに行を作り、その `id` を入れた JWT（HS256、有効期限 7 日）を cookie `session` に保存。署名鍵 `SESSION_SECRET` を知っているのは Flask だけ |
| cookie の属性 | `HttpOnly` / `Path=/` / `Secure`（`COOKIE_SECURE=false` でローカルのみ解除）/ `SameSite=Lax`（`COOKIE_SAMESITE` で変更） |
| ログアウト | cookie の削除に加えて、DB の `sessions` の行も削除（その場で無効になる） |
| ページの保護 | 静的ファイルにはサーバー側の保護がないため、ブラウザから `GET /api/me` を呼んで確認する。未ログイン（`401`）なら `/login` へ移動し、確認が済むまでゲームは表示しない（`frontend/app/page.tsx`）。ログイン済みで `/login` を開くと `/` へ移動する |
| API の保護 | Flask の `login_required`（`app.py`）。`auth.py` が JWT と DB のセッションを検証し、`user_id` を取り出す。未ログインなら `401` |
| CORS / CSRF | `cors.py`。`ALLOWED_ORIGINS`（カンマ区切り）に含まれる Origin だけ cookie 付きの呼び出しを許可し、POST は許可していない Origin なら `403` |
| データの分離 | `games.user_id` が `users.id` を参照（外部キー）。ゲームの取得は `game_id` と `user_id` の両方が一致する行だけ。他人の `game_id` は `404` になる |

> 画面の「ログインしているか」の確認はあくまで表示のためで、本当の保護は Flask の `login_required` です。静的ファイルは誰でも取得できるので、秘密にしたい情報は置かず、API 側で必ず確認します。

## Requirements
- Python 3.10+
- Node.js 24+（npm）
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)（PostgreSQL と、Lambda 環境のローカル再現に使用。事前に起動しておく）
- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)（Lambda 環境をローカルで再現するときだけ必要）

## Setup

### 1. Python ライブラリをインストールする
```bash
pip install -r requirements.txt
```

### 2. 環境変数を設定する

**プロジェクトのルート**：`.env.example` をコピーして `.env` を作成し、値を書き換えます。

```bash
cp .env.example .env        # Windows (PowerShell): Copy-Item .env.example .env
```

| 変数名 | 内容 |
|---|---|
| `SECRET_KEY` | Flask のセッション用の秘密鍵（**必須**。未設定だと起動しない） |
| `SESSION_SECRET` | ログイン用 JWT の署名鍵（Flask だけが使う） |
| `POSTGRES_DB` | データベース名 |
| `POSTGRES_USER` | ユーザー名 |
| `POSTGRES_PASSWORD` | パスワード |
| `POSTGRES_HOST` | 接続先ホスト（ローカルは `localhost`） |
| `POSTGRES_PORT` | ポート番号（通常 `5432`） |
| `ALLOWED_ORIGINS` | 画面の Origin（カンマ区切り）。ローカルは `http://localhost:3000,http://localhost:8080` |
| `COOKIE_SECURE` | `http://localhost` で動かすときだけ `false`。本番は未設定（= Secure） |
| `COOKIE_SAMESITE` | 未設定なら `Lax`。画面と API が別のサイトのときだけ `None`（[本番デプロイ](#本番デプロイs3--cloudfront)参照） |

| `ALLOWED_ORIGINS` | 画面の Origin（カンマ区切り）。ローカルは `http://localhost:3000,http://localhost:8080` |
| `COOKIE_SECURE` | `http://localhost` で動かすときだけ `false`。本番は未設定（= Secure） |
| `COOKIE_SAMESITE` | 未設定なら `Lax`。画面と API が別のサイトのときだけ `None`（[本番デプロイ](#本番デプロイs3--cloudfront)参照） |

**`frontend/`**：`frontend/.env.example` をコピーして `frontend/.env.local` を作成します。

```bash
cp frontend/.env.example frontend/.env.local
```

| 変数名 | 内容 |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | Flask API の接続先。ローカルは `http://localhost:5001`。**ビルド時に静的ファイルへ埋め込まれる**（変更したら再ビルドが必要）。空にすると、画面と同じ Origin の `/api/...` を呼ぶ |

フロントエンドには `SESSION_SECRET` も `DATABASE_URL` も不要です（DB にも署名鍵にも触れません）。

> `SESSION_SECRET` は推測されにくいランダムな文字列にしてください。例: `openssl rand -base64 32`

### 3. PostgreSQL を起動し、テーブルを作成する
```bash
docker compose up -d      # 起動（healthy になれば準備完了。確認: docker compose ps）

set -a; source .env; set +a
docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < schema.sql
```

`CREATE TABLE IF NOT EXISTS` なので、繰り返し実行してもエラーになりません。
`games` に `user_id` 列が無い旧い定義のテーブルがある場合は、`DROP TABLE games;` を実行してから作り直してください（既存の対局データは失われます）。

その他のコマンド:
```bash
docker compose logs db    # ログ確認（接続できない時の原因調査用）
docker compose down       # 停止（データは保持される）
docker compose down -v    # 停止＋データも削除（DB を初期化したい時）
```

### 4. フロントエンドの依存パッケージをインストールする
```bash
cd frontend
npm install
```

## 起動方法

ターミナルを2つ使います。

**1. Flask（プロジェクトのルートで実行）**
```bash
python app.py             # http://127.0.0.1:5001
```
接続確認: http://127.0.0.1:5001/db-check を開き、`{"result": 1, "status": "ok"}` が表示されれば OK です。

> macOS では AirPlay レシーバーが 5000 番ポートを使うため、Flask は 5001 番で起動します。

**2. Next.js（`frontend/` で実行）**
```bash
npm run dev               # http://localhost:3000
```

ブラウザで http://localhost:3000 を開きます。未ログインの場合は `/login` に移動します。`/signup` でユーザーを登録してください。

ブラウザは `NEXT_PUBLIC_API_BASE_URL`（`http://localhost:5001`）の Flask を直接呼び出します。画面（`localhost:3000`）と API（`localhost:5001`）は Origin が違うため CORS が必要で、`ALLOWED_ORIGINS` に画面の Origin を入れておきます（`localhost` はポートが違っても同じサイトなので、cookie は `SameSite=Lax` のまま送られます）。
`NEXT_PUBLIC_API_BASE_URL` を変えたら `npm run dev` を再起動してください。

### 静的エクスポートの確認（S3 に置くファイルと同じもの）

```bash
cd frontend
NEXT_PUBLIC_API_BASE_URL=http://localhost:5001 npm run build   # frontend/out/ に静的ファイルが書き出される
npm run serve                                                  # http://localhost:8080 （out/ を配信する簡易サーバー）
```

Flask は `ALLOWED_ORIGINS` に `http://localhost:8080` を含めた状態で起動しておきます。`frontend/out/` の中身が S3 に置くファイルです。

ブラウザでの自動確認（Playwright）もあります。PostgreSQL を起動して `schema.sql` を流し、上の `npm run build` を済ませてから、ルートで実行します。

```bash
pip install playwright && python -m playwright install chromium
python scripts/e2e_static_export.py   # Flask・簡易サーバーの起動と、テスト用ユーザーの削除も自動で行う
```

## 本番デプロイ（S3 + CloudFront）

### 構成

画面と API の関係で、cookie の扱いが変わります。上から順におすすめです。

| 構成 | `NEXT_PUBLIC_API_BASE_URL` | Flask の設定 |
|---|---|---|
| **A. 同じドメイン**（おすすめ）：CloudFront に 2 つのオリジンを置く。既定の動作 = S3、`/api/*` = Flask（キャッシュ無効・全メソッド・cookie と `Origin` ヘッダーを転送） | 空 | `ALLOWED_ORIGINS=https://app.example.com`（CloudFront の URL） |
| B. 同じサイトの別ドメイン：画面 `app.example.com`、API `api.example.com` | `https://api.example.com` | `ALLOWED_ORIGINS=https://app.example.com`（`SameSite=Lax` のまま動く） |
| C. 別のサイト：画面 `xxxx.cloudfront.net`、API は別のドメイン | `https://api.other.com` | `ALLOWED_ORIGINS=https://xxxx.cloudfront.net`、`COOKIE_SAMESITE=None`（Secure が自動で付く）。ブラウザのサードパーティ cookie 制限で動かなくなることがあるため非推奨 |

> A の場合、オリジンのリクエストポリシーで `Host` ヘッダーを転送しないと、Flask が見る `Host` と画面の `Origin` が一致しません。`ALLOWED_ORIGINS` に CloudFront の URL を入れておけば `403` になりません。

### S3 + CloudFront の設定

1. S3 バケットを作成し（公開しない）、CloudFront から OAC（Origin Access Control）で読み取れるようにする。
2. CloudFront の既定の動作に、`deploy/cloudfront-rewrite.js` を **Viewer request** の CloudFront Function として関連付ける。`/login` や `/login/` を S3 の `login/index.html` に対応させるために必要です。
3. エラーページ: `403` / `404` を `/404.html`（ステータス `404`）に返す。
4. （構成 A）`/api/*` の動作を追加し、Flask のオリジンへ転送する。

### デプロイ

```bash
S3_BUCKET=my-bucket CLOUDFRONT_DISTRIBUTION_ID=E123ABC \
NEXT_PUBLIC_API_BASE_URL=https://api.example.com \
./deploy/deploy-static.sh
```

ビルド → `_next/static`（長期キャッシュ）とそれ以外（`no-cache`）を S3 へ同期 → CloudFront のキャッシュ無効化、を順に行います。

## Lambda 用の構成とローカルでの動作確認

Flask を AWS Lambda で実行できる構成にしています。**このリポジトリの範囲は「Lambda で動く構成にすること」と「ローカルの Docker で Lambda の実行環境を再現して動作確認すること」までです。** AWS 上へのリソース作成（ECR・Lambda・API Gateway など）とデプロイは含みません（IaC で構築する次のタスクで扱います）。

Flask のコードは変更しません。[Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter) が Lambda のリクエストを通常の HTTP に変換して gunicorn に渡すため、Flask は普段どおりの Web アプリとして動きます。

```
リクエスト → Lambda の実行環境（Web Adapter → gunicorn(:8000) → Flask）→ PostgreSQL
```

ローカルでは、SAM CLI が Lambda 互換の Docker コンテナを起動し、API Gateway 相当のエンドポイントを `http://127.0.0.1:3000` に用意します。

### 関連ファイル

| ファイル | 内容 |
|---|---|
| `Dockerfile` | Python 3.12 のイメージに Web Adapter を追加し、gunicorn で Flask を起動する（待ち受けポートは `8000`） |
| `template.yaml` | SAM のテンプレート。`sam local start-api` でローカルに Lambda 環境を再現するための定義（arm64 / メモリ 512 MB / タイムアウト 30 秒 / `/` と `/{proxy+}` を全メソッドで受け付ける）。**AWS へのデプロイには使わない** |
| `.dockerignore` | `.env` やテストなどをイメージに含めない（秘密情報をイメージに入れないため） |
| `.aws-sam/local-env.json` | **各自がローカルに作る、Git に含めないファイル**。環境変数（秘密鍵など）を渡すために使う。`.aws-sam/` は `.gitignore` 済み |

### 事前準備

- Docker Desktop が起動していること
- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) をインストールしていること（`sam --version` で確認）。AWS アカウントや認証情報は不要
- 「Setup の 3」で PostgreSQL（`docker compose up -d`）を起動し、`schema.sql` を流してあること

### 1. 環境変数のファイルを作る（Git に含めない）

`.aws-sam/local-env.json` を作成します。関数名（`FlaskApiFunction`）は `template.yaml` の論理 ID と同じにします。

```json
{
  "FlaskApiFunction": {
    "SECRET_KEY": "（ランダムな文字列）",
    "SESSION_SECRET": "（ランダムな文字列）",
    "POSTGRES_DB": "tictactoe",
    "POSTGRES_USER": "example",
    "POSTGRES_PASSWORD": "example",
    "POSTGRES_HOST": "db",
    "POSTGRES_PORT": "5432",
    "ALLOWED_ORIGINS": "http://localhost:3000,http://localhost:8080",
    "COOKIE_SECURE": "false"
  }
}
```

- `POSTGRES_HOST` は **`db`**（`docker-compose.yml` のサービス名）にします。Lambda のコンテナからは `localhost` が自分自身を指すため、`localhost` では PostgreSQL に届きません。`POSTGRES_PORT` もコンテナ間の通信なので `5432` です（ホスト側で別のポートを公開していても同じ）。
- `COOKIE_SECURE=false` は `http://localhost` で確認するときだけ指定します。
- 秘密鍵は `openssl rand -base64 32` などで作ります。このファイルは **コミットしないでください**。
- SAM の `--env-vars` が上書きできるのは、`template.yaml` の `Environment.Variables` に **宣言されている変数だけ**です。上の変数を追加したときは、`template.yaml` にも同じ名前を（値は空かダミーで）宣言してください。

### 2. ビルドして起動する

```bash
docker network ls | grep default   # PostgreSQL と同じネットワーク名を確認する（例: tic_tac_toe_aws_default）

sam build
sam local start-api \
  --docker-network tic_tac_toe_aws_default \
  --env-vars .aws-sam/local-env.json
```

- `--docker-network` には、`docker compose` が作ったネットワーク名（`docker network ls` で確認できる `<フォルダ名>_default`）を指定します。これで Lambda のコンテナから `db` に接続できます。
- Apple Silicon など arm64 のマシンでは、`template.yaml` の `arm64` のままで高速に動きます。x86_64 のマシンでは、エミュレーションで動くため初回が遅いことがあります。
- 最初のリクエストでコンテナが起動します（`docker ps` にもそのときに現れます）。コードを変えたら `sam build` からやり直します。

### 3. 動作を確認する

別のターミナルで実行します。

```bash
curl -i http://127.0.0.1:3000/api/state
# 401 {"error":"unauthorized"} が返れば OK（Lambda の実行環境を通って Flask に届いている）
```

| 確認 | 期待する結果 |
|---|---|
| `GET /api/state`（未ログイン） | `401` と `{"error":"unauthorized"}` |
| `GET /db-check` | 成功時は `{"result": 1, "status": "ok"}`。失敗時は `{"status": "error", "message": "database connection failed"}`（500）で、原因は `sam local start-api` のログに出る |
| `POST /api/signup` → `POST /api/login` → `GET /api/state` | 登録・ログインでき、cookie を付けると `404`（`game_not_found`）→ `POST /api/start` で盤面が返る |

`curl` で POST する場合は `Origin` が必要です（例: `-H "Origin: http://localhost:3000"`。`ALLOWED_ORIGINS` に含まれる値を指定します）。無いと `403`（`forbidden_origin`）になります。
`sam local start-api` のターミナルには、Flask と gunicorn のログ（標準出力）が表示されます。AWS 上では、同じログが CloudWatch Logs に送られる想定です。

### 補足: Docker だけで確認する

SAM CLI を使わず、イメージを直接起動しても Flask 自体の動作は確認できます（Lambda の呼び出し形式は再現されません）。

```bash
docker build --platform linux/arm64 --provenance=false -t tictactoe-api .
docker run --rm -p 8000:8000 --network tic_tac_toe_aws_default \
  --env-file .env -e POSTGRES_HOST=db -e POSTGRES_PORT=5432 tictactoe-api
curl -i http://127.0.0.1:8000/api/state   # 401 なら OK
```

### この範囲に含まないもの

- ECR へのイメージのプッシュ、Lambda 関数・API Gateway・Aurora PostgreSQL などの作成
- AWS 上へのデプロイ（次のタスクで IaC を使って構築します）

### セキュリティ上の注意（AWS 上の構成は次のタスクで対応）

API Gateway の `{proxy+}` と `ANY` では、Flask のすべてのルートが外部から呼べます。AWS 上に構築するときは、次の点を対応します。

**`/db-check` の扱い**

- `/db-check` は認証なしで呼べる開発用の確認用エンドポイントです。
- 接続に失敗しても、原因の詳細はレスポンスに含めません。レスポンスは `{"status": "error", "message": "database connection failed"}`（500）だけで、詳細は `current_app.logger.exception` でログに出します（Lambda では CloudWatch Logs に送られます）。
- 外部に公開する環境では、API Gateway 側の IP 制限や認証などのアクセス制御も検討します。

**秘密情報の管理**

- DB のパスワードや `SECRET_KEY`、`SESSION_SECRET` などの秘密情報を、Lambda の環境変数に直接設定しません。
- AWS Systems Manager Parameter Store の Standard パラメータ（SecureString）で管理します。学習用の Dev 環境で、無料の範囲で運用できるためです。
- Lambda の実行ロールには、必要なパラメータだけを読める最小権限の IAM ポリシーを付けます。
- パラメータや IAM ロールの作成は、IaC を使う次のタスクで行います。このリポジトリで扱うのはローカルでの動作確認までで、ローカルでは Git 管理外の `.aws-sam/local-env.json` から環境変数を渡します。

## 画面

| パス | 内容 | ログイン |
|---|---|---|
| `/` | ゲーム画面（ユーザー名とログアウトボタンを表示） | 必要 |
| `/login` | ログイン | 不要（ログイン済みなら `/` へ移動） |
| `/signup` | ユーザー登録 | 不要（ログイン済みなら `/` へ移動） |

ユーザー登録の入力ルール:
- ユーザー名: 2文字以上（重複不可）
- パスワード: 8文字以上で、英字・数字・記号をそれぞれ1文字以上含む

## API

すべての `/api/*` はログインが必要です。未ログイン・期限切れ・ログアウト済みの場合は `401`（`{"error": "unauthorized"}`）を返します。

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/state` | 現在のゲーム状態を取得（読み取り専用。ゲームがなければ `404`） |
| POST | `/api/start` | 新しいゲームを開始（ゲームの作成はここだけ。ログイン中のユーザーのゲームとして保存） |
| POST | `/api/play/<position>` | マス（0〜8）を選択（ゲームがなければ `404`） |

`GET /api/state` と `POST /api/play/<position>` はゲームを新規作成しません。セッションに `game_id` がない、DB に該当する行がない、またはその行が別のユーザーのものである場合は、`404`（`{"error": "game_not_found"}`）を返します。
初回表示では、フロントエンドが先に `GET /api/state` で復元を試み、`404` のときだけ `POST /api/start` を呼びます。
これにより、初回表示のリクエストが重複しても（開発時の React Strict Mode など）、不要なゲームの行は作られません。

成功したときのレスポンスは、すべて同じ形式の JSON です。

```json
{
  "game_id": "…",
  "cells": [0, 1, null, null, null, null, null, null, null],
  "player": 0,
  "game_running": true,
  "status": "playing",
  "winner": null,
  "winning_pattern": null
}
```

| フィールド | 内容 |
|---|---|
| `cells` | 盤面。長さ9で、左上から右下の順。`null` = 空き、`0` = X、`1` = O |
| `player` | 現在の手番（`0` = X、`1` = O）。終了後は切り替わらず、最後に打ったプレイヤーのまま |
| `game_running` | 対局中は `true`、勝敗または引き分けで `false` |
| `status` | `"playing"` / `"win"` / `"draw"` |
| `winner` | 勝者（`0` / `1`）。勝敗が決まっていないとき・引き分けのときは `null` |
| `winning_pattern` | 勝った3マスの位置（例: `[0, 1, 2]`）。なければ `null` |

## データベース構成

定義は [`schema.sql`](schema.sql) にあります（Next.js 側の定義は `frontend/lib/db/schema.ts`。両者は同じ内容にしてください）。

```
users (1) ──< sessions (多)
users (1) ──< games    (多)
```

**users**

| カラム | 型 | NULL | 内容 |
|---|---|---|---|
| `id` | SERIAL | 不可 | 主キー |
| `username` | VARCHAR(50) | 不可 | ユーザー名（UNIQUE） |
| `password` | TEXT | 不可 | `<salt hex>:<scrypt hash hex>`（平文は保存しない） |
| `created_at` | TIMESTAMP | 不可 | 登録日時 |

**sessions**

| カラム | 型 | NULL | 内容 |
|---|---|---|---|
| `id` | UUID | 不可 | 主キー（JWT に入れる値） |
| `user_id` | INTEGER | 不可 | `users.id` への外部キー（`ON DELETE CASCADE`） |
| `expires_at` | TIMESTAMP | 不可 | 有効期限（UTC）。ログインから 7 日 |
| `created_at` | TIMESTAMP | 不可 | 作成日時 |

**games**（1ゲーム = 1行）

| カラム | 型 | NULL | 内容 |
|---|---|---|---|
| `game_id` | UUID | 不可 | ゲームの一意な ID（主キー） |
| `user_id` | INTEGER | 不可 | ゲームの持ち主。`users.id` への外部キー（`ON DELETE CASCADE`）。インデックスあり |
| `player` | INTEGER | 不可 | 現在の手番（`0` = X、`1` = O） |
| `cells` | JSONB | 不可 | 盤面（長さ9の配列） |
| `game_running` | BOOLEAN | 不可 | 対局中は `true` |
| `winning_pattern` | JSONB | 可 | 勝った3マスの位置。対局中と引き分けのときは SQL の `NULL` |

### login_attempts の保存期間

`login_attempts` は、ログイン・サインアップの回数制限（`auth_routes.py`）の判定に使う**一時的なデータ**です（判定に使う期間は最長 1 時間）。古い行は不要なので、dev 環境では **7 日**を目安に削除します。

| 項目 | 内容 |
|---|---|
| 保存期間 | 既定 7 日（`LOGIN_ATTEMPTS_RETENTION_DAYS` または `--days` で変更。1 日未満は不可） |
| 削除対象 | `created_at` が保存期間より古い行（`kind` が `login` / `signup` の両方） |
| 削除方法 | `purge_login_attempts.py`。1000 行ずつ別のトランザクションで削除する（長いロックを避ける） |
| インデックス | `idx_login_attempts_created_at`（`created_at` だけで絞り込むため） |

```bash
python purge_login_attempts.py              # 7 日より古い行を削除（失敗すると終了コード 1）
python purge_login_attempts.py --days 3
```

**定期実行の方法（どちらか 1 つ）**

- **Aurora の pg_cron（おすすめ）**：Lambda や VPC の設定を増やさずに済みます。パラメータグループの `shared_preload_libraries` に `pg_cron` を追加して再起動したあと、管理者ユーザーで [`deploy/pg_cron_purge_login_attempts.sql`](deploy/pg_cron_purge_login_attempts.sql) を **Aurora で 1 回だけ**実行します（毎日 03:17 UTC に 7 日より古い行を削除。別のデータベースを対象にする場合・確認・停止の SQL もファイル内にあります）。`schema.sql` には入れません（ローカルの `docker compose` や CI の PostgreSQL には pg_cron が無く、失敗するため）。ローカルでは上のスクリプトを手動で実行します。
- **EventBridge Scheduler → Lambda**：`purge_login_attempts.py` の `main()` を呼ぶ関数を 1 日 1 回起動します。Aurora に接続するので、Flask の Lambda と同じ VPC・環境変数が必要です。

**本番運用では、回数制限用のデータと監査ログを分けてください。**
`login_attempts` はもともと監査ログとして使えません。ログイン成功時に `clear_failures()` がそのユーザーの失敗記録を消し、成功したログインは記録されないためです。セキュリティインシデントの調査に使う記録が必要になったら、保存期間を延ばすのではなく、次のような別の仕組みを用意します。

| | `login_attempts`（回数制限用） | 監査ログ（本番で追加する） |
|---|---|---|
| 目的 | 直近の失敗回数の判定 | インシデントの調査・追跡 |
| 内容 | 失敗とサインアップの回数だけ | 成功・失敗・ロックの全イベント（時刻、ユーザー、IP、結果、理由） |
| 更新 | 成功時に削除される | 追記だけ（アプリは UPDATE / DELETE しない） |
| 保存期間 | 7 日（古い行は自動削除） | 組織の方針に従う（例: 90 日〜1 年。S3 などへアーカイブ） |
| 保存先 | PostgreSQL の `login_attempts` | 別のテーブルまたは CloudWatch Logs（構造化 JSON）など。削除用のジョブとは分離する |

## Aurora PostgreSQL への接続設定

接続先と SSL の設定は環境変数で切り替えます（コードの変更は不要）。
Aurora PostgreSQL 17 以降は、デフォルトで SSL 接続が必須です。

Aurora に接続するのは Flask だけです（Next.js は静的ファイルで、DB に接続しません）。

### Flask

| 変数 | ローカル | Aurora |
|---|---|---|
| `POSTGRES_HOST` | `localhost` など | Aurora のエンドポイント |
| `POSTGRES_PORT` | ローカルのポート | `5432` |
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | `.env` の値 | Aurora の値 |
| `POSTGRES_SSLMODE` | 未設定（`prefer`） | `require` |
| `POSTGRES_SSLROOTCERT` | 未設定 | `verify-full` を使う場合に CA 証明書のパスを指定 |

※ `require` は暗号化のみで、サーバー証明書は検証しません。本番では `verify-full` の利用を検討します。

テーブルの内容を確認するコマンド:
```bash
docker compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'SELECT id, username, password FROM users;'
docker compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'SELECT game_id, user_id, game_running FROM games;'
```

## 動作確認

Flask と Next.js を起動した状態で、http://localhost:3000 を開いて確認します。

**認証**
1. `/signup` でユーザーを登録する。登録後にゲーム画面へ移動し、ユーザー名が表示される。同じユーザー名で再登録するとエラーになる。
2. ログアウトボタンを押すと `/login` に移動する。ログアウトした状態で `/` を開くと、`/login` に戻される。登録したユーザーで再びログインできる。間違ったパスワードでは `Invalid username or password.` と表示される。
3. ログイン後にページを再読み込みしても、ログイン状態が維持される。
4. 上記の `SELECT … FROM users;` で、`password` が平文でない形式で保存されていることを確認する。
5. ログアウト後に `curl -i http://127.0.0.1:5001/api/state` を実行すると `401` が返る（ログインしていない状態でもゲーム API は使えない）。

**ユーザーごとのデータ分離**
6. 通常のウィンドウとシークレットウィンドウで、別のユーザーとしてログインする。それぞれ別の盤面で遊べ、`SELECT game_id, user_id FROM games;` で `user_id` が分かれている。
7. 一方のユーザーでログアウトし、別のユーザーでログインし直すと、前のユーザーの盤面は表示されず、新しいゲームが始まる（他のユーザーの `game_id` では `404` になる）。

**ゲーム**
8. マスを選ぶと、X と O が交互に表示される。
9. 縦・横・斜めを揃えると勝者が表示され、勝ったマスが強調される。盤面は操作できなくなる。
10. 引き分けを確認する。次の順にマスを選ぶ（X が先手）: `0 → 1 → 2 → 4 → 3 → 5 → 7 → 6 → 8`。`Draw!` が表示される。
11. ゲーム終了後に `RESTART` を押すと、盤面が空になる。DB には新しい `game_id` の行が追加され、以前の対局の行も残る。
12. 対局の途中でページを再読み込みしても、盤面が保持されている。
13. Flask を停止した状態でマスを選ぶと、エラーメッセージが表示される。
14. `frontend/out/` を簡易サーバーで配信（`npm run serve`）しても、1〜13 が同じように動く。`frontend/out/` に `DATABASE_URL` や `SESSION_SECRET` が含まれていない（`grep -rIl "DATABASE_URL\|SESSION_SECRET" frontend/out` が何も表示しない）。

動作確認で作成した行をすべて削除する場合:
```bash
docker compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'DELETE FROM games;'
```

### 自動テスト
PostgreSQL を起動した状態で、プロジェクトのルートで実行します。
```bash
pytest -v
```

## Troubleshooting

| 症状 | 原因と対処 |
|---|---|
| `password authentication failed` | ① ローカルにインストール済みの PostgreSQL が 5432 番ポートを使っている → そのサービスを停止するか、`.env` の `POSTGRES_PORT` を `5433` などに変更して `docker compose up -d` をやり直す（`frontend/.env.local` の `DATABASE_URL` のポートも合わせる）。② `.env` のユーザー名・パスワードを変更した → 旧設定がデータボリュームに残っているため、`docker compose down -v` で初期化してから再起動 |
| `Connection refused` | コンテナが起動していない。`docker compose ps` で確認し、`docker compose up -d` を実行 |
| `環境変数が未設定です` | `.env` が存在しない、または項目が足りない。`.env.example` と見比べる |
| `SESSION_SECRET is not defined`（Flask） | ルートの `.env` に `SESSION_SECRET` が無い。設定後に Flask を再起動する |
| `relation "games" / "users" / "sessions" does not exist` | テーブルが未作成。「Setup の 3」の `schema.sql` を実行する |
| `column "user_id" of relation "games" does not exist` | `user_id` 列の無い旧い `games` テーブルが残っている。`DROP TABLE games;` してから `schema.sql` を再実行する |
| ログインしているのに `/api/*` が `401` | cookie が送られていない。画面の Origin が `ALLOWED_ORIGINS` に含まれているか、API が別サイトなら `COOKIE_SAMESITE=None` と HTTPS になっているか確認する。`.env` の変更後に Flask を再起動していない場合も同様 |
| ブラウザのコンソールに CORS エラー / POST が `403`（`forbidden_origin`） | 画面の Origin（例 `http://localhost:8080`）が `ALLOWED_ORIGINS` に入っていない。末尾の `/` は付けない |
| 画面が `localhost:3000` を呼んでしまう / 接続先が違う | `NEXT_PUBLIC_API_BASE_URL` はビルド時に埋め込まれる。変更後は `npm run dev` の再起動、または `npm run build` のやり直しが必要 |
| CloudFront で `/login` が `403` / `404` になる | `deploy/cloudfront-rewrite.js` が Viewer request に関連付けられていない |
| ログインできたのに `/login` に戻される | `sessions` テーブルに行が無い、または期限切れ。再ログインする |
| `ModuleNotFoundError: psycopg2` / `jwt` | `pip install -r requirements.txt` を実行 |
| `/api/state` が 403 | macOS の AirPlay レシーバーが 5000 番ポートを使っている。Flask は 5001 番で起動する |
| `/api/state` が 500 | Flask 側のターミナルのエラーを確認する（DB 未起動・テーブル未作成が多い） |
| 画面に「サーバーに接続できませんでした」と出る | Flask が起動していない、`NEXT_PUBLIC_API_BASE_URL` が違う、または CORS で拒否されている（ブラウザのコンソールを確認） |
| `sam local start-api` で `Error: Running AWS SAM projects locally requires Docker` | Docker Desktop が起動していない。起動してからやり直す |
| Lambda のコンテナから DB に接続できない（`/db-check` が 500 / `could not translate host name "db"`） | `--docker-network` が PostgreSQL と同じネットワークになっていない、または `POSTGRES_HOST` が `localhost` のまま。`docker network ls` で名前を確認し、`local-env.json` の `POSTGRES_HOST` を `db` にする |
| `local-env.json` の値が反映されない（`SESSION_SECRET is not defined` など） | `template.yaml` の `Environment.Variables` に宣言されていない変数は上書きされない。同じ名前を `template.yaml` にも宣言する。関数名（`FlaskApiFunction`）の綴りも確認する |
| `curl` が応答しない / 初回だけ遅い | 最初のリクエストでコンテナを起動・ビルドしているため。しばらく待つ。コードを変えたら `sam build` からやり直す |
| `Missing script: "dev"` | `frontend/` ではない場所で実行している。`cd frontend` してから実行 |

## Project Structure
```
tic_tac_toe/
├── app.py                # Flask アプリ本体（ゲーム API、login_required、セッション管理）
├── auth_routes.py        # /api/signup, /api/login, /api/me, /api/logout
├── auth.py               # ログイン用 cookie（JWT）と DB のセッションを検証して user_id を返す
├── cors.py               # CORS と Origin の確認（ALLOWED_ORIGINS）
├── passwords.py          # パスワードのハッシュ化と照合
├── game.py               # ゲームのロジック（TicTacToe クラス）
├── repository.py         # games テーブルの保存・取得・更新（user_id で絞り込み）
── purge_login_attempts.py # login_attempts の古い行（既定 7 日超）を削除する定期実行用スクリプト
├── db_check.py           # DB 接続と接続確認（/db-check）
├── schema.sql            # users / sessions / games テーブルの作成用 SQL
├── docker-compose.yml    # PostgreSQL の起動設定
├── Dockerfile            # Lambda 用イメージ（Web Adapter + gunicorn + Flask）
├── template.yaml         # SAM テンプレート（sam local start-api 用。デプロイには使わない）
├── .dockerignore         # イメージに含めないファイル
├── requirements.txt
├── pytest.ini
├── .env.example          # 環境変数のサンプル
├── .github/workflows/    # GitHub Actions の設定
├── deploy/               # S3 + CloudFront へのデプロイ用
│   ├── cloudfront-rewrite.js   # /login → /login/index.html の CloudFront Function
│   ├── deploy-static.sh        # ビルド → S3 同期 → キャッシュ無効化
│   └── pg_cron_purge_login_attempts.sql  # Aurora の pg_cron で login_attempts を毎日削除（手動で 1 回実行）
├── scripts/
│   └── e2e_static_export.py    # 静的エクスポートのブラウザ確認（Playwright）
├── templates/            # 旧フロントエンド（Flask + JavaScript）
├── static/               # 旧フロントエンド（Flask + JavaScript）
├── tests/                # pytest
└── frontend/             # Next.js + TypeScript のフロントエンド（静的エクスポート）
    ├── app/
    │   ├── page.tsx          # ゲーム画面（GET /api/me で確認し、未ログインなら /login へ）
    │   └── login/, signup/   # ログイン・ユーザー登録ページ
    ├── components/       # Game / Board / Cell / StatusMessage / RestartButton / LogoutButton / RedirectIfAuthenticated
    ├── ui/               # login-form / signup-form（Flask の API を呼ぶ）
    ├── lib/
    │   ├── api.ts        # Flask API の呼び出し（ゲーム・認証）とエラー処理。接続先は NEXT_PUBLIC_API_BASE_URL
    │   └── definitions.ts# フォームの状態の型
    ├── types/game.ts     # API レスポンスの型
    └── next.config.ts    # output: 'export'（静的エクスポート）
```
