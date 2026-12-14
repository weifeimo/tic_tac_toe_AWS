// frontend/lib/api.ts
import type { GameState } from "@/types/game";
import type { FormState } from "@/lib/definitions";

/**
 * API 通信の失敗を表すエラー。
 * status: HTTP ステータスコード（ネットワーク障害など、レスポンスがない場合は null）
 */
export class ApiError extends Error {
/**                   JS の Error から継承 */
  status: number | null;

  constructor(message: string, status: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// API の接続先。ビルド時に NEXT_PUBLIC_API_BASE_URL の値が埋め込まれる。
// 空なら同じ Origin の /api/... を呼ぶ（CloudFront で /api/* を API に振り分ける構成）
const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "").replace(/\/+$/, "");

const NETWORK_ERROR_MESSAGE = "サーバーに接続できませんでした。通信状態を確認してください。";

/**
 * fetch の共通処理。
 * - 接続先は NEXT_PUBLIC_API_BASE_URL で切り替える（cookie も送られる）
 * - 通信できなかった場合は ApiError にまとめる（HTTP エラーはそのまま Response で返す）
 */
async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: "include",     // 別の Origin でも cookie を送受信する
      cache: "no-store",          // 常に最新の状態を取得する
    });
  } catch {
    // サーバーに到達できない場合（Flask が停止している、ネットワーク切断など）
    throw new ApiError(NETWORK_ERROR_MESSAGE);
  }
}

// ---------------------------------------------------------------------------
// ゲーム
// 対応する内容：
// getState()       // GET /api/state（読み取り専用。ゲームがなければ null）
// startGame()      // POST /api/start（新しいゲームを作成）
// play(position)   // POST /api/play/<position>
// ---------------------------------------------------------------------------

/** ゲーム API の呼び出し。HTTP エラー・JSON 解析エラーをすべて ApiError にまとめる */
async function request(path: string, init?: RequestInit): Promise<GameState> {
  const response = await apiFetch(path, init);

  if (!response.ok) {
    // 期待値：200-299。404、500などを排除
    throw new ApiError(
      `サーバーエラーが発生しました（${response.status}）。`,
      response.status,
    );
  }

  try {
    return (await response.json()) as GameState;
  } catch {
    throw new ApiError("サーバーの応答を読み取れませんでした。", response.status);
  }
}

/**
 * 現在のゲーム状態を取得する（GET /api/state）。読み取り専用で、ゲームは作成されない。
 * まだゲームがない場合（サーバーが 404 を返す）は null を返す。
 */
export async function getState(): Promise<GameState | null> {
  try {
    return await request("/api/state");
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) {
      return null;
    }
    throw e;
  }
}

/** 新しいゲームを開始する（POST /api/start） */
export function startGame(): Promise<GameState> {
  return request("/api/start", { method: "POST" });
}

/** 指定したマス（0〜8）に打つ（POST /api/play/<position>） */
export function play(position: number): Promise<GameState> {
  return request(`/api/play/${position}`, { method: "POST" });
}

// ---------------------------------------------------------------------------
// 認証
// 対応する内容：
// getMe()                     // GET /api/me（未ログインなら null）
// signup(name, password)      // POST /api/signup
// login(name, password)       // POST /api/login
// logout()                    // POST /api/logout
// ---------------------------------------------------------------------------

const GENERIC_AUTH_ERROR = "Something went wrong. Please try again.";

/** signup / login / logout の結果。失敗時は画面にそのまま表示できる FormState を返す */
export type AuthResult = { ok: true } | { ok: false; state: NonNullable<FormState> };

/** ログイン中のユーザーを取得する（GET /api/me）。未ログイン・期限切れ・ログアウト済みなら null */
export async function getMe(): Promise<{ username: string } | null> {
  const response = await apiFetch("/api/me");

  if (response.status === 401) return null;
  if (!response.ok) {
    throw new ApiError(
      `サーバーエラーが発生しました（${response.status}）。`,
      response.status,
    );
  }

  try {
    const data = (await response.json()) as { username: string };
    return { username: data.username };
  } catch {
    throw new ApiError("サーバーの応答を読み取れませんでした。", response.status);
  }
}

/** POST /api/signup, /api/login 共通。Flask の { errors } / { message } を FormState に変換する */
async function submitCredentials(
  path: "/api/signup" | "/api/login",
  name: string,
  password: string,
): Promise<AuthResult> {
  let response: Response;
  try {
    response = await apiFetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, password }),
    });
  } catch (e) {
    return { ok: false, state: { message: e instanceof ApiError ? e.message : GENERIC_AUTH_ERROR } };
  }

  if (response.ok) return { ok: true };

  let body: { errors?: NonNullable<FormState>["errors"]; message?: string } = {};
  try {
    body = await response.json();
  } catch {
    // JSON でない応答（プロキシのエラーページなど）
  }

  if (body.errors) return { ok: false, state: { errors: body.errors } };
  return { ok: false, state: { message: body.message ?? GENERIC_AUTH_ERROR } };
}

/** ユーザー登録（成功すると Flask が session cookie を発行する） */
export function signup(name: string, password: string): Promise<AuthResult> {
  return submitCredentials("/api/signup", name, password);
}

/** ログイン（成功すると Flask が session cookie を発行する） */
export function login(name: string, password: string): Promise<AuthResult> {
  return submitCredentials("/api/login", name, password);
}

/** ログアウト（Flask が DB のセッションを削除し、cookie を消す） */
export async function logout(): Promise<AuthResult> {
  let response: Response;
  try {
    response = await apiFetch("/api/logout", { method: "POST" });
  } catch (e) {
    return { ok: false, state: { message: e instanceof ApiError ? e.message : GENERIC_AUTH_ERROR } };
  }

  if (response.ok) return { ok: true };

  let message = "ログアウトに失敗しました。もう一度お試しください。";
  try {
    const body = (await response.json()) as { message?: string };
    if (body.message) message = body.message;
  } catch {
    // JSON でない応答は既定のメッセージを使う
  }
  return { ok: false, state: { message } };
}
