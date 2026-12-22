ALTER TABLE accounts ALTER COLUMN role SET DEFAULT 'Пользователь';
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS disabled BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS preferences JSONB NOT NULL DEFAULT '{}'::jsonb;
UPDATE accounts SET role='Пользователь' WHERE role NOT IN ('Владелец','Пользователь');
UPDATE accounts SET role='Пользователь' WHERE role='Владелец' AND id<>(SELECT min(id) FROM accounts WHERE role='Владелец');
CREATE UNIQUE INDEX IF NOT EXISTS single_reload_owner ON accounts((1)) WHERE role='Владелец';
CREATE TABLE IF NOT EXISTS application_meta(key TEXT PRIMARY KEY,value JSONB NOT NULL);
INSERT INTO reload_migrations(version) VALUES(3) ON CONFLICT DO NOTHING;
