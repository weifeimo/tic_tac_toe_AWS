import os
import re
from datetime import datetime, timedelta, timezone

import jwt  # PyJWT
import psycopg2
from flask import Blueprint, current_app, jsonify, request

from auth import COOKIE_NAME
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
        samesite="Lax",
        # http://localhost で動かすときだけ COOKIE_SECURE=false を指定する
        secure=os.environ.get("COOKIE_SECURE", "true").lower() != "false",
    )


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
        user = find_user(name)
        if user is None:
            # 応答時間の差でユーザーの有無が分からないように、同じ程度の時間をかける
            hash_password(password)
            return jsonify({"message": INVALID_CREDENTIALS}), 401

        user_id, stored = user
        valid, needs_rehash = verify_password(password, stored)
        if not valid:
            return jsonify({"message": INVALID_CREDENTIALS}), 401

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