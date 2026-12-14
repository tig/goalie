import { DatabaseSync } from "node:sqlite";

/**
 * The one SQLite file per deployment (ADR 0002). Fields are SPEC.md §6.
 * Every entity table has a version. Only the write path changes an entity table. github_push is not an entity and not an Event. github_result is not an entity and not an Event. github_config is not an entity and not an Event. github_ref is not an entity and not an Event. github_setup is not an entity and not an Event.
 */
const SCHEMA = `
CREATE TABLE IF NOT EXISTS actor (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('human', 'agent')),
  display_name TEXT NOT NULL,
  operator TEXT REFERENCES actor(id),
  email TEXT,
  subject TEXT UNIQUE,
  app_id TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS org_unit (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  name TEXT NOT NULL,
  level TEXT NOT NULL,
  parent TEXT REFERENCES org_unit(id),
  owner TEXT NOT NULL REFERENCES actor(id)
);
CREATE TABLE IF NOT EXISTS priority (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  org_unit TEXT NOT NULL REFERENCES org_unit(id),
  period TEXT NOT NULL,
  rank INTEGER NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  cut_line INTEGER CHECK (cut_line IN (0, 1)),
  status TEXT NOT NULL CHECK (status IN ('Current', 'Retired'))
);
CREATE TABLE IF NOT EXISTS doc (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS goal (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  summary TEXT NOT NULL,
  description TEXT NOT NULL,
  owner TEXT NOT NULL REFERENCES actor(id),
  org_unit TEXT NOT NULL REFERENCES org_unit(id),
  level TEXT NOT NULL,
  type TEXT NOT NULL,
  due_date TEXT,
  date_type TEXT,
  promotion_milestone TEXT REFERENCES goal(id),
  plan TEXT,
  committed_plan_version INTEGER,
  plan_maturity TEXT NOT NULL CHECK (plan_maturity IN ('Watercolor', 'Crayon', 'Pencil')),
  work_product TEXT,
  original_committed_date TEXT,
  changed_due_date TEXT,
  severity TEXT NOT NULL,
  priority TEXT REFERENCES priority(id),
  state TEXT NOT NULL CHECK (state IN ('Backlog', 'In Progress', 'Completed', 'Completed Late', 'Did Not Meet', 'Deleted')),
  health TEXT CHECK (health IN ('GREEN', 'YELLOW', 'RED')),
  path_to_green TEXT,
  origination TEXT NOT NULL CHECK (origination IN ('New', 'Carryover', 'Repeating')),
  parent TEXT REFERENCES goal(id),
  visibility TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS work_item (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  goal TEXT NOT NULL REFERENCES goal(id),
  title TEXT NOT NULL,
  owner TEXT NOT NULL REFERENCES actor(id),
  status TEXT NOT NULL,
  start_date TEXT,
  due_date TEXT,
  links TEXT,
  description TEXT
);
CREATE TABLE IF NOT EXISTS github_push (
  work_item TEXT PRIMARY KEY REFERENCES work_item(id),
  issue TEXT NOT NULL,
  status TEXT NOT NULL,
  goal TEXT NOT NULL,
  error TEXT,
  repo TEXT,
  actor TEXT
);
CREATE TABLE IF NOT EXISTS github_result (
  kind TEXT PRIMARY KEY CHECK (kind IN ('outbound', 'inbound')),
  ok INTEGER NOT NULL,
  detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS github_config (
  id TEXT PRIMARY KEY CHECK (id = 'config'),
  app_id TEXT,
  installation_id TEXT,
  public_url TEXT,
  private_key TEXT
);
CREATE TABLE IF NOT EXISTS github_ref (
  repo TEXT NOT NULL,
  number INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('issue', 'pull')),
  title TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('open', 'closed')),
  merged INTEGER NOT NULL CHECK (merged IN (0, 1)),
  draft INTEGER NOT NULL CHECK (draft IN (0, 1)),
  updated_at TEXT,
  fetched_at INTEGER NOT NULL,
  PRIMARY KEY (repo, number)
);
CREATE TABLE IF NOT EXISTS github_setup (
  id TEXT PRIMARY KEY CHECK (id = 'setup'),
  state TEXT,
  until INTEGER,
  public_url TEXT,
  error TEXT
);
CREATE TABLE IF NOT EXISTS draft (
  id TEXT PRIMARY KEY,
  version INTEGER NOT NULL,
  entity TEXT NOT NULL,
  actor TEXT NOT NULL REFERENCES actor(id),
  base_version INTEGER NOT NULL,
  change TEXT NOT NULL,
  reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS owner_settings (
  id TEXT PRIMARY KEY CHECK (id = 'owner'),
  version INTEGER NOT NULL,
  owner TEXT NOT NULL REFERENCES actor(id),
  settings TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS user_settings (
  id TEXT PRIMARY KEY REFERENCES actor(id),
  version INTEGER NOT NULL,
  favorite_views TEXT NOT NULL,
  appearance TEXT NOT NULL CHECK (appearance IN ('light', 'dark')),
  workspaces TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS event (
  sequence INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp TEXT NOT NULL,
  actor TEXT NOT NULL REFERENCES actor(id),
  entity_kind TEXT NOT NULL,
  entity TEXT NOT NULL,
  field TEXT NOT NULL,
  old TEXT,
  new TEXT,
  reason TEXT
);
-- One goal's Events, in order, without a scan of the log (review E21).
CREATE INDEX IF NOT EXISTS event_by_entity ON event (entity_kind, entity, sequence);
CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON event
BEGIN SELECT RAISE(ABORT, 'the Event log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON event
BEGIN SELECT RAISE(ABORT, 'the Event log is append-only'); END;
`;

/** Open the deployment's file, create it if missing, and apply the schema. */
export function openStore(path: string): DatabaseSync {
  const db = new DatabaseSync(path);
  db.exec("PRAGMA journal_mode = WAL");
  db.exec("PRAGMA foreign_keys = ON");
  db.exec(SCHEMA);
  addGitHubPushColumns(db);
  addWorkItemColumns(db);
  addGitHubConfigColumns(db);
  addUserSettingsColumns(db);
  return db;
}

/** start_date (#73) and description are nullable. CREATE TABLE does not add them to an existing file, so add each only when it is absent. */
function addWorkItemColumns(db: DatabaseSync): void {
  const names = new Set((db.prepare("PRAGMA table_info(work_item)").all() as { name: string }[]).map((column) => column.name));
  if (!names.has("start_date")) db.exec("ALTER TABLE work_item ADD COLUMN start_date TEXT");
  if (!names.has("description")) db.exec("ALTER TABLE work_item ADD COLUMN description TEXT");
}

/** What Create GitHub App stores (issue #109). Each is nullable. CREATE TABLE does not add them to an existing file, so add each only when it is absent. */
function addGitHubConfigColumns(db: DatabaseSync): void {
  const names = new Set((db.prepare("PRAGMA table_info(github_config)").all() as { name: string }[]).map((column) => column.name));
  for (const name of ["webhook_secret", "client_id", "client_secret", "app_slug"]) if (!names.has(name)) db.exec(`ALTER TABLE github_config ADD COLUMN ${name} TEXT`);
}

/** workspaces (SPEC.md §12) is a list, default empty. CREATE TABLE does not add it to an existing file, so add it only when it is absent. Each row gains the empty list. */
function addUserSettingsColumns(db: DatabaseSync): void {
  const names = new Set((db.prepare("PRAGMA table_info(user_settings)").all() as { name: string }[]).map((column) => column.name));
  if (!names.has("workspaces")) db.exec("ALTER TABLE user_settings ADD COLUMN workspaces TEXT NOT NULL DEFAULT '[]'");
}

/** repo and actor are nullable. CREATE TABLE does not add them to an existing file, so add one only when it is absent. */
function addGitHubPushColumns(db: DatabaseSync): void {
  const names = new Set((db.prepare("PRAGMA table_info(github_push)").all() as { name: string }[]).map((column) => column.name));
  if (!names.has("repo")) db.exec("ALTER TABLE github_push ADD COLUMN repo TEXT");
  if (!names.has("actor")) db.exec("ALTER TABLE github_push ADD COLUMN actor TEXT");
}
