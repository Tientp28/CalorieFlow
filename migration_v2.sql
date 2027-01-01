BEGIN;
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS event_key text;
CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_user_event ON notifications(user_id,event_key);
COMMIT;
