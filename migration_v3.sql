BEGIN;
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS estimate_sex text;
CREATE INDEX IF NOT EXISTS idx_weight_logs_user_date ON weight_logs(user_id, recorded_at);
COMMIT;
