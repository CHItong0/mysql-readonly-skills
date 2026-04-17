# MySQL Read-Only Inspector Reference

## Config File

- Path: `./.mysql-readonly-inspector.json` in the skill root
- Format: JSON
- Stored fields:
  - `host`
  - `port`
  - `user`
  - `password`
  - `default_database`
  - `charset`
  - `connect_timeout`

The password is intentionally stored in plain text because that was the requested product behavior. Treat the file as sensitive local state.

## Driver Strategy

Use this order:

1. Prefer a driver already present in the active runtime: `mysql.connector`, then `pymysql`, then `MySQLdb`.
2. If no driver is available, use the bundled script and install `PyMySQL`.

Install command:

```bash
python -m pip install PyMySQL
```

## Allowed Operations

- Initialize or overwrite one saved connection config.
- List visible databases.
- List tables from one database.
- Inspect one table's columns and indexes.
- Preview one page of table rows.

## Rejected Operations

Reject requests that try to:

- run arbitrary SQL, even if the SQL is `SELECT`
- export full tables in one step
- dump an entire schema without paging or scoping
- change data or schema
- manage users, grants, procedures, triggers, or events

Example refusals:

- "Run this SQL for me" -> reject because the skill forbids free-form SQL
- "Delete duplicate rows" -> reject because it mutates data
- "Dump the whole table" -> reject because preview is paged only

## Command Examples

Initialize:

```bash
python scripts/mysql_readonly.py init
```

List databases:

```bash
python scripts/mysql_readonly.py list-databases
```

List tables:

```bash
python scripts/mysql_readonly.py list-tables --database analytics
```

Describe one table:

```bash
python scripts/mysql_readonly.py describe-table --database analytics --table events
```

Preview sample rows:

```bash
python scripts/mysql_readonly.py preview-table --database analytics --table events --page 1 --page-size 50
```

## Fixed Query Shapes

The skill may only use these query families:

- `SHOW DATABASES`
- `information_schema.tables` filtered by one schema
- `information_schema.columns` filtered by one schema and one table
- `information_schema.statistics` filtered by one schema and one table
- `SELECT COUNT(*)` and paged `SELECT * ... LIMIT ... OFFSET ...` for one table

Do not add extra query families unless the skill itself is deliberately expanded.

## Common Failures

- Authentication failure: verify host, port, user, and password, then rerun `init --overwrite`.
- No database selected: pass `--database` or set `default_database` during init.
- Table not found: verify the database name and exact table name.
- Driver missing: install `PyMySQL` and rerun.
- Connection timeout: increase `connect_timeout` during `init --overwrite`.
