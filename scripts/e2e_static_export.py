"""静的エクスポートした画面を、実際の Flask API + PostgreSQL に対してブラウザで操作して確認する。

事前準備（README「静的エクスポートの動作確認」参照）:
    1. PostgreSQL を起動し、schema.sql を流す
    2. cd frontend && NEXT_PUBLIC_API_BASE_URL=http://localhost:5001 npm run build   # frontend/out/ ができる
    3. pip install playwright && python -m playwright install chromium

実行（プロジェクトのルートで）:
    python scripts/e2e_static_export.py

Flask（5001）と静的ファイルのサーバー（8080）はこのスクリプトが起動・停止する。
作成したテスト用ユーザー（e2e_...）は最後に DB から削除する。
"""
import os
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "frontend" / "out"
FLASK_URL = "http://localhost:5001"
WEB_URL = "http://localhost:8080"
PASSWORD = "Passw0rd!"


def wait_for(url, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except Exception as e:  # 401/404 でもサーバーは起動している
            if getattr(e, "code", None):
                return
            time.sleep(0.3)
    raise RuntimeError(f"{url} が起動しませんでした")


def cell(page, i):
    return page.locator("main button[aria-label^='マス'], main button[aria-label='空きマス']").nth(i)


def main():
    assert (OUT_DIR / "index.html").exists(), "frontend/out/ がありません。先に npm run build を実行してください"

    env = {**os.environ, "COOKIE_SECURE": "false", "ALLOWED_ORIGINS": WEB_URL}
    env.setdefault("SESSION_SECRET", "e2e-session-secret-0123456789abcdef")
    flask = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env={**env, "FLASK_DEBUG": "0"})
    web = subprocess.Popen([sys.executable, "-m", "http.server", "8080", "--directory", str(OUT_DIR)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    name = f"e2e_{uuid.uuid4().hex[:8]}"
    try:
        wait_for(f"{FLASK_URL}/db-check")
        wait_for(f"{WEB_URL}/login/")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            requests_to_api = []
            page.on("request", lambda r: requests_to_api.append(r.url) if "/api/" in r.url else None)

            # 1. 未ログインで / を開くと /login へ移動する
            page.goto(f"{WEB_URL}/")
            page.wait_for_url("**/login/")
            print("ok  未ログインの / は /login へ移動")

            # 2. 入力エラー（Flask の入力チェックの結果が表示される）
            page.goto(f"{WEB_URL}/signup/")
            page.fill("#name", name)
            page.fill("#password", "abc")
            page.click("button[type=submit]")
            expect(page.get_by_text("Password must:")).to_be_visible()
            expect(page.get_by_text("Be at least 8 characters long")).to_be_visible()
            print("ok  サインアップの入力エラー表示")

            # 3. ユーザー登録 → ゲーム画面
            page.fill("#password", PASSWORD)
            page.click("button[type=submit]")
            page.wait_for_url(f"{WEB_URL}/")
            expect(page.get_by_text(f"Welcome, {name}")).to_be_visible()
            expect(page.get_by_text("X 's Turn")).to_be_visible()
            print("ok  サインアップ → ゲーム画面（ユーザー名表示）")

            # 4. 手番の交代と、再読み込み後の盤面の復元
            cell(page, 0).click()
            expect(page.get_by_text("O 's Turn")).to_be_visible()
            cell(page, 3).click()
            expect(page.get_by_text("X 's Turn")).to_be_visible()
            page.reload()
            expect(page.get_by_text("X 's Turn")).to_be_visible()
            assert cell(page, 0).inner_text() == "X" and cell(page, 3).inner_text() == "O"
            print("ok  X/O の交代、再読み込み後も盤面を保持")

            # 5. 勝利 → 盤面が操作不能、RESTART で新しいゲーム
            cell(page, 1).click(); expect(page.get_by_text("O 's Turn")).to_be_visible()
            cell(page, 4).click(); expect(page.get_by_text("X 's Turn")).to_be_visible()
            cell(page, 2).click()
            expect(page.get_by_text("X Wins!")).to_be_visible()
            assert all(cell(page, i).is_disabled() for i in range(9))
            page.get_by_role("button", name="RESTART").click()
            expect(page.get_by_text("X 's Turn")).to_be_visible()
            assert all(cell(page, i).inner_text() == "" for i in range(9))
            print("ok  勝利表示・盤面ロック・RESTART")

            # 6. 引き分け
            for i in [0, 1, 2, 4, 3, 5, 7, 6, 8]:
                cell(page, i).click()
                page.wait_for_function("document.querySelector('h3') && !document.querySelector('h3').textContent.includes('Loading')")
                page.wait_for_timeout(120)
            expect(page.get_by_text("Draw!")).to_be_visible()
            print("ok  引き分け表示")

            # 7. ログアウト → /login。ログアウト後の / は /login へ戻される
            page.get_by_role("button", name="LOG OUT").click()
            page.wait_for_url("**/login/")
            page.goto(f"{WEB_URL}/")
            page.wait_for_url("**/login/")
            print("ok  ログアウト、ログアウト後の保護")

            # 8. 誤ったパスワード / 正しいパスワードでログイン
            page.fill("#name", name)
            page.fill("#password", "wrong-Passw0rd!")
            page.click("button[type=submit]")
            expect(page.get_by_text("Invalid username or password.")).to_be_visible()
            page.fill("#password", PASSWORD)
            page.click("button[type=submit]")
            page.wait_for_url(f"{WEB_URL}/")
            expect(page.get_by_text(f"Welcome, {name}")).to_be_visible()
            print("ok  ログイン（誤り・成功）")

            # 9. ログイン済みで /login を開くと / へ移動する
            page.goto(f"{WEB_URL}/login/")
            page.wait_for_url(f"{WEB_URL}/")
            print("ok  ログイン済みの /login は / へ移動")

            # 10. Flask 停止時のエラー表示（前の対局は終了済みなので、先に新しいゲームを始める）
            page.get_by_role("button", name="RESTART").click()
            expect(page.get_by_text("X 's Turn")).to_be_visible()
            flask.terminate(); flask.wait()
            cell(page, 0).click()
            expect(page.locator("h3[role=alert]")).to_contain_text("サーバーに接続できませんでした")
            print("ok  API 停止時のエラーメッセージ")

            assert requests_to_api and all(u.startswith(FLASK_URL) for u in requests_to_api), requests_to_api
            print(f"ok  API 呼び出しはすべて {FLASK_URL} へ（{len(requests_to_api)} 件）")
            browser.close()
        print("\nALL PASSED")
    finally:
        for proc in (flask, web):
            if proc.poll() is None:
                proc.terminate()
        # テスト用ユーザーの削除（sessions / games は ON DELETE CASCADE）
        try:
            sys.path.insert(0, str(ROOT))
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
            from db_check import get_connection
            conn = get_connection()
            with conn, conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE username = %s", (name,))
            conn.close()
        except Exception as e:  # noqa: BLE001
            print("後片付けに失敗:", e)


if __name__ == "__main__":
    main()
