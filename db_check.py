import os

import psycopg2
from flask import Blueprint, current_app

bp = Blueprint("db_check", __name__)


def get_connection():
    """環境変数からPostgreSQLの接続情報を読み取って接続する。"""
    return psycopg2.connect(
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        port=os.environ["POSTGRES_PORT"],
        connect_timeout=int(os.environ.get("POSTGRES_CONNECT_TIMEOUT", "5")),
        sslmode=os.environ.get("POSTGRES_SSLMODE", "prefer"),
        sslrootcert=os.environ.get("POSTGRES_SSLROOTCERT"),
    )


@bp.route("/db-check")
def db_check():
    """DBに接続して SELECT 1 を実行し、結果を返す（開発用の接続確認）。

    このエンドポイントは認証なしで呼べるため、失敗したときの原因（ホスト名や
    ユーザー名、環境変数名など）はレスポンスに含めない。詳細はログにだけ出す
    （Lambda では標準出力 → CloudWatch Logs）。
    """
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                result = cur.fetchone()
        finally:
            conn.close()
        return {"status": "ok", "result": result[0]}
    except Exception:
        # スタックトレース付きでログに出す。レスポンスは一般化したメッセージだけ返す
        current_app.logger.exception("db-check failed")
        return {"status": "error", "message": "database connection failed"}, 500