---
name: mysql-readonly-inspector
description: "Read-only MySQL inspection and data sampling. Use when Codex needs to initialize a MySQL connection, list visible databases or tables, inspect table structure, or preview table rows without executing free-form SQL. Trigger for requests like connecting to MySQL in read-only mode, analyzing schemas, analyzing tables, or reading sample table data. Refuse any write or DDL request."
---

# MySQL Read-Only Inspector

Inspect MySQL metadata and sample rows through fixed read-only operations. Keep all work inside the allowed commands below and refuse anything that would mutate data, schema, or permissions.

## Safety Contract

- Use this skill only for MySQL.
- Treat the skill as read-only at the behavior level. Do not claim that the MySQL account itself is truly read-only.
- Refuse free-form SQL, including "just run this SELECT for me". This skill only allows the fixed operations below.
- Refuse any request that would create, alter, drop, truncate, grant, revoke, insert, update, delete, replace, load, call procedures, or otherwise mutate state.
- Treat the local config file as sensitive because it stores the password in plain text by explicit product choice.

## Workflow

1. Check whether the skill has already been initialized by looking for `./.mysql-readonly-inspector.json` in the skill directory.
2. If the config file is missing, run:

```bash
python scripts/mysql_readonly.py init
```

3. Prefer a direct MySQL driver only when the active runtime already exposes one of these drivers and you need a one-off fixed operation:
   - `mysql.connector`
   - `pymysql`
   - `MySQLdb`
4. If no direct driver is already available, use the bundled script for every operation:

```bash
python scripts/mysql_readonly.py <command> [flags]
```

5. If the script reports that no MySQL driver is installed, install the fallback driver and rerun:

```bash
python -m pip install PyMySQL
```

6. When in doubt, prefer the bundled script because it keeps the config format, output shape, paging limits, and safety checks consistent.

## Allowed Operations

Use only these operations:

- Initialize or overwrite the saved connection config.
- List visible databases.
- List tables for one database.
- Describe one table's columns and indexes.
- Preview one table page by page.

Use only these commands:

```bash
python scripts/mysql_readonly.py init
python scripts/mysql_readonly.py list-databases
python scripts/mysql_readonly.py list-tables --database <db>
python scripts/mysql_readonly.py describe-table --database <db> --table <table>
python scripts/mysql_readonly.py preview-table --database <db> --table <table> --page 1 --page-size 50
```

## Paging Rules

- Default `page-size` is `50`.
- Maximum `page-size` is `200`.
- Refuse requests to dump full tables or to bypass paging.
- Use `page` plus `page-size` to navigate. Do not emulate full exports by issuing many pages unless the user explicitly wants iterative inspection and the volume stays reasonable.

## Direct Driver Use

Use direct driver access only if a supported driver is already present in the active runtime and you can stay inside the same fixed read-only operation set documented by this skill.

Mirror these exact behaviors when using a direct driver:

- `list-databases`: `SHOW DATABASES`
- `list-tables`: query `information_schema.tables` for one schema
- `describe-table`: query `information_schema.columns` and `information_schema.statistics`
- `preview-table`: run `COUNT(*)` plus paged `SELECT * ... LIMIT ... OFFSET ...`

Do not improvise additional SQL shapes. If a request needs anything outside those fixed operations, refuse it.

## Output Expectations

- Prefer the bundled script's JSON output for structured answers.
- Summarize the findings for the user after reading the JSON.
- If a command fails, report the driver used, the failing command, and the precise error message.

## Reference

Read [references/mysql-readonly-reference.md](references/mysql-readonly-reference.md) when you need:

- the exact config schema
- allowed and rejected action examples
- fallback-driver behavior
- common failure handling
