'use client'

import { useState, type FormEvent } from 'react'
import { useRouter } from 'next/navigation'
import { signup } from '@/lib/api'
import type { FormState } from '@/lib/definitions'
import styles from "@/components/game.module.css";

export default function SignupForm() {
  const router = useRouter()
  const [state, setState] = useState<FormState>(undefined)
  const [pending, setPending] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formData = new FormData(event.currentTarget)

    setPending(true)
    setState(undefined)

    // 入力チェック（文字数・文字種）とユーザー名の重複確認は Flask API が行う
    const result = await signup(
      String(formData.get('name') ?? ''),
      String(formData.get('password') ?? ''),
    )

    if (result.ok) {
      // 遷移が終わるまで pending のままにして、二重送信を防ぐ
      router.replace('/')
      return
    }

    setState(result.state)
    setPending(false)
  }

  return (
    <form onSubmit={handleSubmit}>
        <div className={styles.card}>
          <label htmlFor="name">Name </label>
          <input
            id="name"
            name="name"
            placeholder="user"
            autoComplete="username"
          />
        </div>

        <div className={styles.card}>
          <label htmlFor="password">Password </label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="new-password"
          />
        </div>

        <div className={styles.card2}>
          {state?.errors?.name && <p className={styles.errors}>{state.errors.name}</p>}
          {state?.errors?.password && (
            <div className={styles.errors}>
              <p>Password must:</p>
              <ul className={styles.errorList}>
                {state.errors.password.map((error) => (
                  <li key={error}>- {error}</li>
                ))}
              </ul>
            </div>
          )}
          {state?.message && <p className={styles.errors} role="alert">{state.message}</p>}
        </div>


      <button disabled={pending} type="submit" className={styles.submit}>
        {pending ? 'Signing up...' : 'Submit'}
      </button>
    </form>
  )
}
