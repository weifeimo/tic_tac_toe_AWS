"""CORS の許可と、Origin の確認（CSRF 対策）。"""
import os

from flask import jsonify, request

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def allowed_origins():
    """環境変数 ALLOWED_ORIGINS（カンマ区切り）を一覧にする。"""
    value = os.environ.get("ALLOWED_ORIGINS", "")
    return {origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()}


def check_origin():
    """状態を変えるリクエストは、許可していない Origin からなら 403 にする。"""
    if not request.path.startswith("/api/") or request.method in SAFE_METHODS:
        return None

    origin = request.headers.get("Origin")
    # ブラウザは別の Origin への POST に必ず Origin を付ける。無い場合はブラウザ以外
    if origin is None or origin == request.host_url.rstrip("/"):
        return None
    if origin in allowed_origins():
        return None
    return jsonify({"error": "forbidden_origin"}), 403


def add_cors_headers(response):
    """許可した Origin にだけ、cookie 付きのリクエストを認める。"""
    if not request.path.startswith("/api/"):
        return response

    response.vary.add("Origin")
    origin = request.headers.get("Origin")
    if origin in allowed_origins():
        # credentials を使うときは "*" を指定できないので、Origin をそのまま返す
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        if request.method == "OPTIONS":
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


def init_cors(app):
    app.before_request(check_origin)
    app.after_request(add_cors_headers)