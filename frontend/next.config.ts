import type { NextConfig } from "next";

// S3 + CloudFront から配信するため、静的ファイル（out/）として書き出す。
// - rewrites / proxy（middleware）/ Server Actions は静的エクスポートでは使えないため使わない。
// - Flask API の接続先は NEXT_PUBLIC_API_BASE_URL（ビルド時に埋め込まれる）で切り替える。
const nextConfig: NextConfig = {
  output: "export",
  // /login → login/index.html として書き出す（S3 に置いたとき /login/ で開ける）
  trailingSlash: true,
  // 画像の最適化は実行時のサーバーが必要なため無効にする
  images: { unoptimized: true },
};

export default nextConfig;
