-- login_attempts の古い行を毎日削除する（Aurora PostgreSQL の pg_cron 用）。
--
-- schema.sql には入れない：ローカルの docker compose や CI の PostgreSQL には pg_cron が無く、
-- CREATE EXTENSION が失敗するため。Aurora で 1 回だけ、手動で実行する。
--
-- 事前準備（1 回だけ）:
--   1. DB クラスターのパラメータグループで shared_preload_libraries に pg_cron を追加し、
--      インスタンスを再起動する。
--   2. 管理者ユーザー（rds_superuser）で、cron.database_name に指定したデータベースへ接続する
--      （既定は postgres。アプリ用のデータベースが別なら、下の「別のデータベースの場合」を使う）。
--
-- 時刻は UTC。保存期間は 7 日（purge_login_attempts.py の既定値と同じ）。
-- 保存期間を変えるときは、下の INTERVAL '7 days' を書き換える（1 日未満にしないこと：
-- 回数制限の判定に最長 1 時間分の記録が必要なため）。

CREATE EXTENSION IF NOT EXISTS pg_cron;

SELECT cron.schedule(
  'purge-login-attempts',
  '17 3 * * *',  -- 毎日 03:17 UTC（日本時間 12:17）
  $$DELETE FROM login_attempts
    WHERE created_at < (NOW() AT TIME ZONE 'UTC') - INTERVAL '7 days'$$
);

-- 別のデータベース（例: tictactoe）の表を対象にする場合は、cron.schedule の代わりに:
-- SELECT cron.schedule_in_database(
--   'purge-login-attempts', '17 3 * * *',
--   $$DELETE FROM login_attempts
--     WHERE created_at < (NOW() AT TIME ZONE 'UTC') - INTERVAL '7 days'$$,
--   'tictactoe'
-- );

-- 確認・停止:
-- SELECT jobid, jobname, schedule, database FROM cron.job;
-- SELECT status, return_message, start_time FROM cron.job_run_details ORDER BY start_time DESC LIMIT 5;
-- SELECT cron.unschedule('purge-login-attempts');