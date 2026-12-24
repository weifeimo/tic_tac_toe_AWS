// frontend/components/RedirectIfAuthenticated.tsx
'use client'

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getMe } from "@/lib/api";

/** ログイン済み（Flask の GET /api/me が成功）なら / へ移動する。画面には何も表示しない。
 *  静的エクスポートではサーバー側で redirect できないため、ブラウザ側で確認する */
export default function RedirectIfAuthenticated() {
  const router = useRouter();

  useEffect(() => {
    let ignore = false;

    getMe()
      .then((me) => {
        if (!ignore && me) router.replace("/");
      })
      .catch(() => {
        // 確認できなければログインフォームをそのまま使えるようにする
      });

    return () => {
      ignore = true;
    };
  }, [router]);

  return null;
}
