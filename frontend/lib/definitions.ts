// ログイン / ユーザー登録フォームの状態。
// 入力チェックは Flask API（/api/signup, /api/login）が行い、その結果をそのまま表示する。
export type FormState =
  | {
      errors?: {
        name?: string[]
        password?: string[]
      }
      message?: string
    }
  | undefined
