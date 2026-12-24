"""login_attempts の古いレコードを削除する（定期実行用のスクリプト）。

login_attempts は、ログイン・サインアップの回数制限（auth_routes.py）の判定に使う
「一時的なデータ」です。判定に使う期間は最長 1 時間なので、古い行は不要になります。
dev 環境では保存期間の目安を 7 日とし、それを超えた行を削除します。

  python purge_login_attempts.py                  # 7 日より古い行を削除
  python purge_login_attempts.py --days 3         # 保存期間を 3 日にする
  LOGIN_ATTEMPTS_RETENTION_DAYS=14 python purge_login_attempts.py

注意: このテーブルは監査ログではありません。
  - ログイン成功時に clear_failures() がそのユーザーの失敗記録を消す
  - 記録するのは失敗（とサインアップ）だけで、成功したログインは残らない
  つまり、もともとセキュリティインシデントの調査に使える内容ではありません。
  本番で調査用の記録が必要なら、このテーブルの保存期間を延ばすのではなく、
  別の監査ログ（追記専用・長期保存）を用意してください（README「login_attempts の保存期間」参照）。
"""
import argparse
import logging
import os
import sys
from datetime import timedelta

from dotenv import load_dotenv

from db_check import get_connection

DEFAULT_RETENTION_DAYS = 7
DEFAULT_BATCH_SIZE = 1000

logger = logging.getLogger("purge_login_attempts")


def purge_login_attempts(conn, retention_days=DEFAULT_RETENTION_DAYS, batch_size=DEFAULT_BATCH_SIZE):
    """retention_days 日より古い行を削除し、削除した行数を返す。

    - 長いロックを避けるため、batch_size 行ずつ別のトランザクションで削除する。
    - FOR UPDATE SKIP LOCKED により、同時に 2 つ実行されても互いを待たない。
    - 時刻は auth_routes.py と同じ UTC 基準（created_at は timestamp without time zone）。
    - retention_days は 1 以上。回数制限の判定期間（最長 1 時間）より短くならないようにするため。
    """
    if retention_days < 1:
        raise ValueError("retention_days must be at least 1")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    retention = timedelta(days=retention_days)
    total = 0
    while True:
        with conn:  # バッチごとに commit する
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM login_attempts
                    WHERE id IN (
                        SELECT id FROM login_attempts
                        WHERE created_at < (NOW() AT TIME ZONE 'UTC') - %s
                        ORDER BY created_at
                        LIMIT %s
                        FOR UPDATE SKIP LOCKED
                    )
                    """,
                    (retention, batch_size),
                )
                deleted = cur.rowcount
        total += deleted
        if deleted < batch_size:
            return total


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description="login_attempts の古い行を削除する")
    parser.add_argument(
        "--days",
        type=int,
        default=int(os.environ.get("LOGIN_ATTEMPTS_RETENTION_DAYS", DEFAULT_RETENTION_DAYS)),
        help=f"保存期間（日）。既定 {DEFAULT_RETENTION_DAYS}、環境変数 LOGIN_ATTEMPTS_RETENTION_DAYS でも指定できる",
    )
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        conn = get_connection()
        try:
            deleted = purge_login_attempts(conn, args.days, args.batch_size)
        finally:
            conn.close()
    except Exception:
        # スケジューラーが失敗に気づけるよう、0 以外の終了コードで終わる
        logger.exception("purge failed")
        return 1
    logger.info("deleted %d rows older than %d days from login_attempts", deleted, args.days)
    return 0


if __name__ == "__main__":
    sys.exit(main())