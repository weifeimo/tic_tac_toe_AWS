#!/usr/bin/env bash
# 静的ファイル（frontend/out）を S3 へ同期し、CloudFront のキャッシュを無効化する。
#
# 使い方:
#   S3_BUCKET=my-bucket CLOUDFRONT_DISTRIBUTION_ID=E123ABC \
#   NEXT_PUBLIC_API_BASE_URL=https://api.example.com \
#   ./deploy/deploy-static.sh
#
# NEXT_PUBLIC_API_BASE_URL は「ビルド時」に静的ファイルへ埋め込まれる。
# CloudFront で /api/* を API に振り分け、同じ Origin から呼ぶ構成なら、空のままにする。
set -euo pipefail

: "${S3_BUCKET:?S3_BUCKET を指定してください}"
: "${CLOUDFRONT_DISTRIBUTION_ID:?CLOUDFRONT_DISTRIBUTION_ID を指定してください}"

cd "$(dirname "$0")/../frontend"

npm ci
NEXT_PUBLIC_API_BASE_URL="${NEXT_PUBLIC_API_BASE_URL:-}" npm run build

# ファイル名にハッシュが入る _next/static は長期キャッシュ、それ以外（HTML など）は毎回確認させる
aws s3 sync out/_next/static "s3://${S3_BUCKET}/_next/static" \
  --cache-control "public,max-age=31536000,immutable"
aws s3 sync out "s3://${S3_BUCKET}" --delete --exclude "_next/static/*" \
  --cache-control "no-cache"

aws cloudfront create-invalidation \
  --distribution-id "${CLOUDFRONT_DISTRIBUTION_ID}" --paths "/*"
