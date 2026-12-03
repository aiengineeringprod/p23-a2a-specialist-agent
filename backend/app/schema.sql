-- P23 schema. Canonical copy: backend/app/schema.sql. deploy/init.sql must stay identical (unit test).
-- Every statement is idempotent so the API can apply it at startup.
CREATE TABLE IF NOT EXISTS tasks (
  tenant_id       text        NOT NULL,
  task_id         text        NOT NULL,
  context_id      text        NOT NULL,
  caller_id       text        NOT NULL,
  skill_id        text        NOT NULL,
  state           text        NOT NULL CHECK (state IN ('submitted', 'working', 'input-required',
                                                         'completed', 'canceled', 'failed')),
  status_message  jsonb,
  artifacts       jsonb       NOT NULL DEFAULT '[]'::jsonb,
  error           jsonb,
  metadata        jsonb       NOT NULL DEFAULT '{}'::jsonb,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, task_id)
);
CREATE INDEX IF NOT EXISTS tasks_caller_idx ON tasks (tenant_id, caller_id, updated_at DESC);

-- Every message in a task's history: user turns and agent replies. Parts are stored as sent.
CREATE TABLE IF NOT EXISTS task_messages (
  id          bigserial   PRIMARY KEY,
  tenant_id   text        NOT NULL,
  task_id     text        NOT NULL,
  message_id  text        NOT NULL,
  role        text        NOT NULL CHECK (role IN ('user', 'agent')),
  parts       jsonb       NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, task_id) REFERENCES tasks (tenant_id, task_id)
);
CREATE INDEX IF NOT EXISTS task_messages_task_idx ON task_messages (tenant_id, task_id, id);

-- Append-only lifecycle log. from_state is NULL for the creation event.
CREATE TABLE IF NOT EXISTS task_transitions (
  id          bigserial   PRIMARY KEY,
  tenant_id   text        NOT NULL,
  task_id     text        NOT NULL,
  from_state  text,
  to_state    text        NOT NULL,
  reason      text        NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, task_id) REFERENCES tasks (tenant_id, task_id)
);
CREATE INDEX IF NOT EXISTS task_transitions_task_idx ON task_transitions (tenant_id, task_id, id);

-- Idempotency is scoped to tenant and caller. The same key with the same payload replays the task;
-- the same key with a different payload is a conflict.
CREATE TABLE IF NOT EXISTS idempotency_records (
  tenant_id        text        NOT NULL,
  caller_id        text        NOT NULL,
  idempotency_key  text        NOT NULL,
  request_sha256   text        NOT NULL,
  task_id          text        NOT NULL,
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, caller_id, idempotency_key)
);

-- Audit stores actors, actions and outcomes. It never stores message text, parts or secrets.
CREATE TABLE IF NOT EXISTS audit_events (
  id              bigserial   PRIMARY KEY,
  tenant_id       text        NOT NULL,
  caller_id       text        NOT NULL,
  request_id      text        NOT NULL,
  action          text        NOT NULL,
  target          text        NOT NULL,
  outcome         text        NOT NULL,
  policy_version  text        NOT NULL,
  detail          jsonb       NOT NULL DEFAULT '{}'::jsonb,
  created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS audit_tenant_idx ON audit_events (tenant_id, id DESC);
