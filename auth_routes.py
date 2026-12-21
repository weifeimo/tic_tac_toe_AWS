import os
import re
import uuid
from datetime import datetime, timedelta, timezone

import jwt  # PyJWT
import psycopg2
from flask import Blueprint, current_app, jsonify, request

from auth import COOKIE_NAME, cookie_samesite, cookie_secure, get_current_user_id
from db_check import get_connection
from passwords import hash_password, verify_password

bp = Blueprint("auth_routes", __name__)

SESSION_DURATION = timedelta(days=7)
SERVER_ERROR = "Something went wrong. Please try again."
INVALID_CREDENTIALS = "Invalid username or password."


# ---------------------------------------------------------------------------
# 入力チェック
# ---------------------------------------------------------------------------
def read_credentials():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        data = {}
    name = data.get("name")
    password = data.get("password")
    return (
        name.strip() if isinstance(name, str) else "",  # trim はユーザー名だけ
        password if isinstance(password, str) else "",
    )


def validate_signup(name, password):
    errors = {}
    if len(name) < 2:
        errors["name"] = ["Name must be at least 2 characters long."]
    if len(name) > 50:
        errors["name"] = ["Name must be no more than 50 characters long."]
    rules = [
        (len(password) >= 8, "Be at least 8 characters long"),
        (re.search(r"[a-zA-Z]", password), "Contain at least one letter."),
        (re.search(r"[0-9]", password), "Contain at least one number."),
        (re.search(r"[^a-zA-Z0-9]", password), "Contain at least one special character."),
    ]
    messages = [message for ok, message in rules if not ok]
    if messages:
        errors["password"] = messages
    return errors


def validate_login(name, password):
    errors = {}
    if not name:
        errors["name"] = ["Please enter your username."]
    if not password:
        errors["password"] = ["Please enter your password."]
    return errors


# ---------------------------------------------------------------------------
# DB
# ---------------------------------------------------------------------------
def execute(sql, params):
    """SQL を1回実行して commit し、結果の先頭の1行を返す（行を返さない SQL は None）。"""
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.fetchone() if cur.description else None
    finally:
        conn.close()


def insert_user(username, password_hash):
    return execute(
        "INSERT INTO users (username, password) VALUES (%s, %s) RETURNING id",
        (username, password_hash),
    )[0]


def find_user(username):
    """(id, password) を返す。いなければ None。"""
    return execute("SELECT id, password FROM users WHERE username = %s", (username,))


def update_password(user_id, password_hash):
    execute("UPDATE users SET password = %s WHERE id = %s", (password_hash, user_id))


def insert_session(user_id):
    """sessions に1行追加して id を返す。expires_at は auth.py と同じ UTC 基準。"""
    return str(
        execute(
            """
            INSERT INTO sessions (user_id, expires_at)
            VALUES (%s, (NOW() AT TIME ZONE 'UTC') + %s)
            RETURNING id
            """,
            (user_id, SESSION_DURATION),
        )[0]
    )


def find_username(user_id):
    row = execute("SELECT username FROM users WHERE id = %s", (user_id,))
    return row[0] if row else None


def delete_session_row(session_id):
    # 一時的な DB エラーに備えて 1 回だけ再試行する
    try:
        execute("DELETE FROM sessions WHERE id = %s", (session_id,))
    except psycopg2.Error:
        execute("DELETE FROM sessions WHERE id = %s", (session_id,))


# ---------------------------------------------------------------------------
# セッション cookie
# ---------------------------------------------------------------------------
def set_session_cookie(response, user_id):
    """DB にセッションを作り、その id を入れた JWT を cookie に保存する。"""
    secret = os.environ.get("SESSION_SECRET")
    if not secret:
        raise RuntimeError("SESSION_SECRET is not defined")

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sessionId": insert_session(user_id), "iat": now, "exp": now + SESSION_DURATION},
        secret,
        algorithm="HS256",
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=SESSION_DURATION,
        path="/",
        httponly=True,
        # 画面と API が別サイトのときだけ COOKIE_SAMESITE=None を指定する（Secure が必須）
        samesite=cookie_samesite(),
        # http://localhost で動かすときだけ COOKIE_SECURE=false を指定する
        secure=cookie_secure(),
    )


def read_session_id():
    """cookie の JWT を検証して sessionId を返す。cookie が無い・不正なら None。"""
    token = request.cookies.get(COOKIE_NAME)
    secret = os.environ.get("SESSION_SECRET")
    if not token or not secret:
        return None
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        return str(uuid.UUID(str(payload.get("sessionId"))))
    except (jwt.PyJWTError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Signup / Login　の回数制限
# ---------------------------------------------------------------------------
SIGNUP_MAX = 10
SIGNUP_WINDOW = timedelta(hours=1)

def signup_limited(ip):
    row = execute(
        """
        SELECT COUNT(*) FROM login_attempts
        WHERE kind = 'signup' AND ip = %s
          AND created_at > (NOW() AT TIME ZONE 'UTC') - %s
        """,
        (ip, SIGNUP_WINDOW),
    )
    return row[0] >= SIGNUP_MAX

def record_signup(name, ip):
    execute(
        "INSERT INTO login_attempts (username, ip, kind) VALUES (%s, %s, 'signup')",
        (name, ip),
    )


MAX_FAILURES = 5
LOCK_WINDOW = timedelta(minutes=15)
TOO_MANY = "Too many login attempts. Please try again later."

# 信頼できる出元（右から）。
# ブラウザー → API Gateway → Lambda        : 1（デフォルト）
# ブラウザー → CloudFront → API Gateway → Lambda : 2
TRUSTED_PROXY_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", "1"))

def client_ip():
    """X-Forwarded-For を右から TRUSTED_PROXY_HOPS 個目の IP を返す。
    左側の値はクライアントが偽装できるため信用しない。
    ヘッダが無い、または要素数が足りない場合は request.remote_addr にフォールバックする。
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        ips = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
        if len(ips) >= TRUSTED_PROXY_HOPS:
            return ips[-TRUSTED_PROXY_HOPS]
    return request.remote_addr or "unknown"


def too_many_failures(name, ip):
    row = execute(
        """
        SELECT COUNT(*) FROM login_attempts
        WHERE kind = 'login'
          AND created_at > (NOW() AT TIME ZONE 'UTC') - %s
          AND (username = %s OR ip = %s)
        """,
        (LOCK_WINDOW, name, ip),
    )
    return row[0] >= MAX_FAILURES

def record_failure(name, ip):
    execute(
        "INSERT INTO login_attempts (username, ip, kind) VALUES (%s, %s, 'login')",
        (name, ip),
    )

def clear_failures(name):
    execute("DELETE FROM login_attempts WHERE kind = 'login' AND username = %s", (name,))

# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@bp.route("/api/signup", methods=["POST"])
def signup():
    name, password = read_credentials()
    errors = validate_signup(name, password)
    if errors:
        return jsonify({"errors": errors}), 400

    try:
        ip = client_ip()
        if signup_limited(ip):
            return jsonify({"message": TOO_MANY}), 429
        record_signup(name, ip)

        user_id = insert_user(name, hash_password(password))
        response = jsonify({"username": name})
        set_session_cookie(response, user_id)
    except psycopg2.errors.UniqueViolation:
        return jsonify({"errors": {"name": ["This username is already taken."]}}), 409
    except psycopg2.Error:
        current_app.logger.exception("signup failed")
        return jsonify({"message": SERVER_ERROR}), 500
    return response, 201


@bp.route("/api/login", methods=["POST"])
def login():
    name, password = read_credentials()
    errors = validate_login(name, password)
    if errors:
        return jsonify({"errors": errors}), 400

    try:
        ip = client_ip()
        if too_many_failures(name, ip):
            return jsonify({"message": TOO_MANY}), 429

        user = find_user(name)
        if user is None:
            # 応答時間の差でユーザーの有無が分からないように、同じ程度の時間をかける
            hash_password(password)
            record_failure(name, ip)
            return jsonify({"message": INVALID_CREDENTIALS}), 401

        user_id, stored = user
        valid, needs_rehash = verify_password(password, stored)
        if not valid:
            record_failure(name, ip)
            return jsonify({"message": INVALID_CREDENTIALS}), 401

        clear_failures(name)

        # 旧形式は新形式へ移行する。失敗してもログインは成功させる
        if needs_rehash:
            try:
                update_password(user_id, hash_password(password))
            except psycopg2.Error:
                current_app.logger.exception("password rehash failed")

        response = jsonify({"username": name})
        set_session_cookie(response, user_id)
    except psycopg2.Error:
        current_app.logger.exception("login failed")
        return jsonify({"message": SERVER_ERROR}), 500
    return response


@bp.route("/api/me", methods=["GET"])
def me():
    user_id = get_current_user_id()
    username = find_username(user_id) if user_id is not None else None
    if username is None:
        return jsonify({"error": "unauthorized"}), 401
    return jsonify({"username": username})


@bp.route("/api/logout", methods=["POST"])
def logout():
    session_id = read_session_id()
    if session_id is not None:
        try:
            delete_session_row(session_id)
        except psycopg2.Error:
            # cookie は残したままにして、もう一度ログアウトできるようにする
            current_app.logger.exception("failed to delete session row")
            return jsonify({"message": "ログアウトに失敗しました。もう一度お試しください。"}), 500

    response = current_app.response_class(status=204)
    # 発行したときと同じ属性で消す
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        samesite=cookie_samesite(),
        secure=cookie_secure(),
    )
    return response