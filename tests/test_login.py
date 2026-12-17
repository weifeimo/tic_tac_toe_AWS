import uuid

import pytest

from helpers import connect, fetch_one
from passwords import hash_password
from test_passwords import NODE_LEGACY

PASSWORD = "Passw0rd!"
INVALID = {"message": "Invalid username or password."}


@pytest.fixture
def make_account():
    """指定したハッシュを持つユーザーを作る。テスト後に削除する（sessions も消える）。"""
    names = []

    def _make(stored=None):
        name = f"login_{uuid.uuid4().hex[:12]}"
        _execute(
            "INSERT INTO users (username, password) VALUES (%s, %s)",
            (name, stored or hash_password(PASSWORD)),
        )
        names.append(name)
        return name

    yield _make
    for name in names:
        _execute("DELETE FROM users WHERE username = %s", (name,))


def _execute(sql, params):
    conn = connect()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
    finally:
        conn.close()


def login(client, name, password=PASSWORD):
    return client.post("/api/login", json={"name": name, "password": password})


def test_login_sets_the_session_cookie(anonymous_client, make_account):
    response = login(anonymous_client, make_account())

    assert response.status_code == 200
    cookie = response.headers["Set-Cookie"]
    assert cookie.startswith("session=")
    for attribute in ["HttpOnly", "SameSite=Lax", "Path=/"]:
        assert attribute in cookie


def test_logged_in_client_can_start_a_game(flask_app, make_account, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    client = flask_app.test_client()
    login(client, make_account())

    assert client.post("/api/start").status_code == 200


def test_cookie_is_secure_by_default(anonymous_client, make_account, monkeypatch):
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    response = login(anonymous_client, make_account())

    assert "Secure" in response.headers["Set-Cookie"]


@pytest.mark.parametrize("password", ["wrong", PASSWORD + " "])
def test_wrong_password_returns_401_without_cookie(anonymous_client, make_account, password):
    response = login(anonymous_client, make_account(), password)

    assert response.status_code == 401
    assert response.get_json() == INVALID
    assert "Set-Cookie" not in response.headers


def test_unknown_user_returns_the_same_error(anonymous_client):
    response = login(anonymous_client, "no_such_user_" + uuid.uuid4().hex)

    assert response.status_code == 401
    assert response.get_json() == INVALID


def test_empty_input_returns_400(anonymous_client):
    response = login(anonymous_client, "  ", "")

    assert response.status_code == 400
    assert set(response.get_json()["errors"]) == {"name", "password"}


def test_legacy_hash_is_upgraded_on_login(anonymous_client, make_account):
    name = make_account(NODE_LEGACY)

    assert login(anonymous_client, name).status_code == 200
    stored = fetch_one("SELECT password FROM users WHERE username = %s", (name,))[0]
    assert stored.startswith("scrypt$v1$")


def test_signup_also_logs_in(flask_app, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    client = flask_app.test_client()
    name = f"signup_{uuid.uuid4().hex[:12]}"
    try:
        client.post("/api/signup", json={"name": name, "password": PASSWORD})
        assert client.post("/api/start").status_code == 200
    finally:
        _execute("DELETE FROM users WHERE username = %s", (name,))

# --- 画面（CloudFront）と API が別サイトのとき: COOKIE_SAMESITE=None ---

def test_samesite_none_cookie_is_always_secure(anonymous_client, make_account, monkeypatch):
    monkeypatch.setenv("COOKIE_SAMESITE", "None")
    monkeypatch.setenv("COOKIE_SECURE", "false")  # None のときは Secure が必須なので、これを無視する
    response = login(anonymous_client, make_account())

    cookie = response.headers["Set-Cookie"]
    for attribute in ["HttpOnly", "SameSite=None", "Secure", "Path=/"]:
        assert attribute in cookie


@pytest.mark.parametrize("value", ["", "bogus", "lax"])
def test_unknown_samesite_falls_back_to_lax(anonymous_client, make_account, monkeypatch, value):
    monkeypatch.setenv("COOKIE_SAMESITE", value)
    response = login(anonymous_client, make_account())

    assert "SameSite=Lax" in response.headers["Set-Cookie"]

# --- flask_session cookie（game_id を入れる cookie）も同じ規則 ---

@pytest.fixture
def reload_app(monkeypatch):
    """環境変数を変えたあと app.py を読み直す。テスト後は元の設定に戻す。"""
    import importlib
    import dotenv
    import app as app_module

    # .env を読み直されると COOKIE_SECURE=false などが復活するので無効にする
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)

    def _reload():
        return importlib.reload(app_module).app

    yield _reload
    monkeypatch.undo()   # 環境変数と load_dotenv を先に戻す
    importlib.reload(app_module)


def test_flask_session_cookie_is_secure_by_default(reload_app, monkeypatch):
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    monkeypatch.delenv("COOKIE_SAMESITE", raising=False)
    config = reload_app().config

    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_flask_session_cookie_secure_can_be_disabled_for_localhost(reload_app, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.delenv("COOKIE_SAMESITE", raising=False)

    assert reload_app().config["SESSION_COOKIE_SECURE"] is False


def test_flask_session_cookie_is_always_secure_with_samesite_none(reload_app, monkeypatch):
    monkeypatch.setenv("COOKIE_SAMESITE", "None")
    monkeypatch.setenv("COOKIE_SECURE", "false")  # None のときは無視される
    config = reload_app().config

    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["SESSION_COOKIE_SAMESITE"] == "None"

def test_login_is_blocked_after_too_many_failures(anonymous_client, make_account):
    name = make_account()
    for _ in range(5):
        assert login(anonymous_client, name, "wrong-password").status_code == 401

    # 6回目成功・失敗問わず、429 で返す
    assert login(anonymous_client, name).status_code == 429