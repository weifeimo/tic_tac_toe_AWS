# Python 3.12 の公式イメージ（AWS が配布しているミラーを使う）
FROM public.ecr.aws/docker/library/python:3.12-slim

# Lambda Web Adapter を取り込む（Lambda のリクエストを通常の HTTP に変換する）
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 /lambda-adapter /opt/extensions/lambda-adapter

# Adapter が転送する先のポート（gunicorn の待ち受けポートと同じにする）
ENV PORT=8080

WORKDIR /var/task

# 先に依存ライブラリだけ入れる（コードを変えても、ここはキャッシュが効いて速い）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリのコードをコピー
COPY . .

# gunicorn で Flask を起動する。ログは標準出力へ（Lambda では CloudWatch Logs に送られる）
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--access-logfile", "-", "app:app"]