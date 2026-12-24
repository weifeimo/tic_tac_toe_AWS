// frontend/components/LogoutButton.tsx
'use client'

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { logout } from "@/lib/api";
import styles from "./game.module.css";

/** ログアウトボタン。POST /api/logout（DBのセッション削除 → Cookie削除）を呼び、成功したら /login へ移動する。
 *  DB削除に失敗した場合は Cookie が残ったままエラーが返るので、メッセージを表示して再試行できるようにする */
export default function LogoutButton() {
  const router = useRouter();
  const [message, setMessage] = useState<string | undefined>();
  const [pending, setPending] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setMessage(undefined);

    const result = await logout();
    if (result.ok) {
      // 遷移が終わるまで pending のままにする
      router.replace("/login");
      return;
    }

    setMessage(result.state.message);
    setPending(false);
  }

  return (
    <form onSubmit={handleSubmit} className={styles.logoutForm}>
      <button type="submit" className={styles.BarButton} disabled={pending}>
        {pending ? "LOGGING OUT..." : "LOG OUT"}
      </button>
      {message && <p role="alert">{message}</p>}
    </form>
  );
}
