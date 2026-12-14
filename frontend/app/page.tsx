// frontend/app/page.tsx
'use client'

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Game from "@/components/Game";
import LogoutButton from "@/components/LogoutButton";
import styles from "@/components/game.module.css";
import { ApiError, getMe } from "@/lib/api";

// 静的エクスポートでは proxy.ts（サーバー側の保護）が使えないため、
// ブラウザから Flask の GET /api/me を呼んでログイン状態を確認する。
// 未ログイン（401）なら /login へ移動し、確認できるまでゲームは表示しない。
export default function Home() {
  const router = useRouter();
  const [username, setUsername] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;

    getMe()
      .then((me) => {
        if (ignore) return;
        if (me) setUsername(me.username);
        else router.replace("/login");
      })
      .catch((e) => {
        if (ignore) return;
        setError(e instanceof ApiError ? e.message : "不明なエラーが発生しました。");
      });

    return () => {
      ignore = true;
    };
  }, [router]);

  if (error) {
    return (
      <main>
        <p className={styles.errors} role="alert">{error}</p>
      </main>
    );
  }

  if (username === null) {
    return (
      <main>
        <p className={styles.textDefault}>Loading...</p>
      </main>
    );
  }

  return (
    <main>
      <div className={styles.userBar}>
        <span className={styles.textDefault}>Welcome, {username}</span>
        <LogoutButton />
      </div>

      <Game />
    </main>
  );
}
