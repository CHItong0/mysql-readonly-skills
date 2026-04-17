#!/usr/bin/env python3
"""
Read-only MySQL inspection helper for the mysql-readonly-inspector skill.
"""

from __future__ import annotations

import argparse
import getpass
import importlib
import json
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable


CONFIG_PATH = Path(__file__).resolve().parents[1] / ".mysql-readonly-inspector.json"
DEFAULT_PORT = 3306
DEFAULT_CHARSET = "utf8mb4"
DEFAULT_CONNECT_TIMEOUT = 10
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
SUPPORTED_DRIVERS = ("mysql.connector", "pymysql", "MySQLdb")


class SkillError(Exception):
    """Base exception for expected skill failures."""


class ConfigError(SkillError):
    """Raised when the local config is missing or invalid."""


class DriverUnavailableError(SkillError):
    """Raised when no supported MySQL driver is available."""


class OperationError(SkillError):
    """Raised when an operation cannot complete."""


@dataclass
class DriverHandle:
    name: str
    module: Any


def emit_json(payload: dict[str, Any], *, stream: Any = sys.stdout) -> None:
    json.dump(payload, stream, indent=2, ensure_ascii=False, default=json_default)
    stream.write("\n")


def json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return "0x" + value.hex()
    if isinstance(value, set):
        return sorted(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fixed-function read-only MySQL inspector.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Save local connection settings.")
    init_parser.add_argument("--host", help="MySQL host")
    init_parser.add_argument("--port", type=int, help="MySQL port")
    init_parser.add_argument("--user", help="MySQL user")
    init_parser.add_argument("--password", help="MySQL password")
    init_parser.add_argument("--default-database", help="Optional default database")
    init_parser.add_argument("--charset", help="Connection charset")
    init_parser.add_argument("--connect-timeout", type=int, help="Connect timeout in seconds")
    init_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite an existing saved config without prompting.",
    )

    subparsers.add_parser("list-databases", help="List visible databases.")

    list_tables_parser = subparsers.add_parser("list-tables", help="List tables in one database.")
    list_tables_parser.add_argument("--database", help="Database name; falls back to default_database")

    describe_parser = subparsers.add_parser("describe-table", help="Describe one table.")
    describe_parser.add_argument("--database", help="Database name; falls back to default_database")
    describe_parser.add_argument("--table", required=True, help="Table name")

    preview_parser = subparsers.add_parser("preview-table", help="Preview paged table rows.")
    preview_parser.add_argument("--database", help="Database name; falls back to default_database")
    preview_parser.add_argument("--table", required=True, help="Table name")
    preview_parser.add_argument("--page", type=int, default=1, help="Page number, starting from 1")
    preview_parser.add_argument(
        "--page-size",
        type=int,
        default=DEFAULT_PAGE_SIZE,
        help=f"Rows per page, default {DEFAULT_PAGE_SIZE}, max {MAX_PAGE_SIZE}",
    )

    return parser.parse_args(argv)


def detect_driver() -> DriverHandle:
    for module_name in SUPPORTED_DRIVERS:
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue
        return DriverHandle(name=module_name, module=module)
    raise DriverUnavailableError(
        "No supported MySQL driver is installed. Install PyMySQL with "
        "'python -m pip install PyMySQL', or run in an environment that already has "
        "mysql.connector, pymysql, or MySQLdb."
    )


def prompt_value(label: str, current: str | None = None, *, secret: bool = False) -> str:
    prompt = f"{label}"
    if current:
        prompt += f" [{current}]"
    prompt += ": "
    if secret:
        value = getpass.getpass(prompt)
    else:
        value = input(prompt)
    if not value and current is not None:
        return current
    return value


def ensure_positive_int(value: int, *, field: str, error_cls: type[SkillError] = ConfigError) -> int:
    if value <= 0:
        raise error_cls(f"{field} must be a positive integer.")
    return value


def build_config_from_args(args: argparse.Namespace) -> dict[str, Any]:
    if CONFIG_PATH.exists() and not args.overwrite:
        raise ConfigError(
            f"Config already exists at {CONFIG_PATH}. Re-run with --overwrite to replace it."
        )

    host = args.host or prompt_value("MySQL host")
    if not host.strip():
        raise ConfigError("host is required.")

    port_raw = args.port if args.port is not None else prompt_value("MySQL port", str(DEFAULT_PORT))
    port = ensure_positive_int(int(port_raw), field="port")

    user = args.user or prompt_value("MySQL user")
    if not user.strip():
        raise ConfigError("user is required.")

    password = args.password if args.password is not None else prompt_value("MySQL password", secret=True)
    if password is None:
        raise ConfigError("password is required.")

    default_database = (
        args.default_database
        if args.default_database is not None
        else prompt_value("Default database (optional)", "")
    ).strip()
    charset = (args.charset or prompt_value("Charset", DEFAULT_CHARSET)).strip() or DEFAULT_CHARSET

    timeout_raw = (
        args.connect_timeout
        if args.connect_timeout is not None
        else prompt_value("Connect timeout in seconds", str(DEFAULT_CONNECT_TIMEOUT))
    )
    connect_timeout = ensure_positive_int(int(timeout_raw), field="connect_timeout")

    return {
        "host": host.strip(),
        "port": port,
        "user": user.strip(),
        "password": password,
        "default_database": default_database,
        "charset": charset,
        "connect_timeout": connect_timeout,
    }


def save_config(config: dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        raise ConfigError(
            f"Config not found at {CONFIG_PATH}. Run 'python scripts/mysql_readonly.py init' first."
        )
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Config file is not valid JSON: {exc}") from exc

    required = {"host", "port", "user", "password", "default_database", "charset", "connect_timeout"}
    missing = sorted(required - set(raw))
    if missing:
        raise ConfigError(f"Config file is missing fields: {', '.join(missing)}")

    raw["port"] = ensure_positive_int(int(raw["port"]), field="port")
    raw["connect_timeout"] = ensure_positive_int(
        int(raw["connect_timeout"]), field="connect_timeout"
    )
    raw["host"] = str(raw["host"]).strip()
    raw["user"] = str(raw["user"]).strip()
    raw["password"] = str(raw["password"])
    raw["default_database"] = str(raw["default_database"] or "").strip()
    raw["charset"] = str(raw["charset"]).strip() or DEFAULT_CHARSET
    if not raw["host"]:
        raise ConfigError("Config field 'host' cannot be empty.")
    if not raw["user"]:
        raise ConfigError("Config field 'user' cannot be empty.")
    return raw


def resolve_database(requested: str | None, config: dict[str, Any]) -> str:
    database = (requested or config.get("default_database") or "").strip()
    if not database:
        raise ConfigError(
            "No database was provided and config.default_database is empty. "
            "Pass --database or re-run init with a default database."
        )
    return database


def quote_identifier(identifier: str) -> str:
    value = identifier.strip()
    if not value:
        raise OperationError("Identifiers cannot be empty.")
    if "\x00" in value:
        raise OperationError("Identifiers cannot contain null bytes.")
    return "`" + value.replace("`", "``") + "`"


def open_connection(
    config: dict[str, Any], *, database: str | None = None, use_default_database: bool = True
) -> tuple[Any, str]:
    driver = detect_driver()
    selected_database = database or (config.get("default_database") if use_default_database else None) or None

    if driver.name == "mysql.connector":
        connection = driver.module.connect(
            host=config["host"],
            port=config["port"],
            user=config["user"],
            password=config["password"],
            database=selected_database,
            charset=config["charset"],
            connection_timeout=config["connect_timeout"],
            autocommit=True,
        )
        return connection, driver.name

    if driver.name == "pymysql":
        connection = driver.module.connect(
            host=config["host"],
            port=config["port"],
            user=config["user"],
            password=config["password"],
            database=selected_database,
            charset=config["charset"],
            connect_timeout=config["connect_timeout"],
            autocommit=True,
        )
        return connection, driver.name

    if driver.name == "MySQLdb":
        connection = driver.module.connect(
            host=config["host"],
            port=config["port"],
            user=config["user"],
            passwd=config["password"],
            db=selected_database,
            charset=config["charset"],
            connect_timeout=config["connect_timeout"],
        )
        if hasattr(connection, "autocommit"):
            connection.autocommit(True)
        return connection, driver.name

    raise DriverUnavailableError(f"Unsupported driver selected: {driver.name}")


def fetch_rows(cursor: Any) -> list[dict[str, Any]]:
    description = cursor.description or []
    columns = [column[0] for column in description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def fetch_one_value(cursor: Any) -> Any:
    row = cursor.fetchone()
    if row is None:
        return None
    if isinstance(row, dict):
        return next(iter(row.values()))
    return row[0]


def group_indexes(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = row["index_name"]
        entry = grouped.setdefault(
            name,
            {
                "index_name": name,
                "non_unique": bool(row["non_unique"]),
                "index_type": row["index_type"],
                "columns": [],
            },
        )
        entry["columns"].append(
            {
                "column_name": row["column_name"],
                "seq_in_index": row["seq_in_index"],
                "collation": row["collation"],
            }
        )
    return list(grouped.values())


def command_init(args: argparse.Namespace) -> dict[str, Any]:
    config = build_config_from_args(args)
    save_config(config)

    connection_test: str
    driver_name: str | None = None
    try:
        connection, driver_name = open_connection(config)
    except DriverUnavailableError:
        connection_test = "skipped: no supported MySQL driver is installed yet"
    except Exception as exc:  # pragma: no cover - connection failure is reported, not hidden
        connection_test = f"failed: {exc}"
    else:
        connection.close()
        connection_test = "ok"

    return {
        "command": "init",
        "config_path": str(CONFIG_PATH),
        "saved": True,
        "driver": driver_name,
        "connection_test": connection_test,
        "config": {
            "host": config["host"],
            "port": config["port"],
            "user": config["user"],
            "default_database": config["default_database"],
            "charset": config["charset"],
            "connect_timeout": config["connect_timeout"],
        },
    }


def command_list_databases() -> dict[str, Any]:
    config = load_config()
    connection, driver_name = open_connection(config, use_default_database=False)
    try:
        cursor = connection.cursor()
        cursor.execute("SHOW DATABASES")
        rows = fetch_rows(cursor)
    finally:
        connection.close()
    return {
        "command": "list-databases",
        "driver": driver_name,
        "databases": [row["Database"] for row in rows],
    }


def command_list_tables(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    database = resolve_database(args.database, config)
    connection, driver_name = open_connection(config, use_default_database=False)
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT table_name, table_type
            FROM information_schema.tables
            WHERE table_schema = %s
            ORDER BY table_name
            """,
            (database,),
        )
        rows = fetch_rows(cursor)
    finally:
        connection.close()
    return {
        "command": "list-tables",
        "driver": driver_name,
        "database": database,
        "tables": rows,
    }


def command_describe_table(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    database = resolve_database(args.database, config)
    table = args.table.strip()
    if not table:
        raise OperationError("table is required.")

    connection, driver_name = open_connection(config, use_default_database=False)
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT
              column_name,
              ordinal_position,
              column_type,
              is_nullable,
              column_default,
              column_key,
              extra,
              column_comment
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
            """,
            (database, table),
        )
        columns = fetch_rows(cursor)

        cursor.execute(
            """
            SELECT
              index_name,
              non_unique,
              seq_in_index,
              column_name,
              collation,
              index_type
            FROM information_schema.statistics
            WHERE table_schema = %s AND table_name = %s
            ORDER BY index_name, seq_in_index
            """,
            (database, table),
        )
        indexes = group_indexes(fetch_rows(cursor))
    finally:
        connection.close()

    if not columns:
        raise OperationError(f"Table '{database}.{table}' was not found or has no readable columns.")

    return {
        "command": "describe-table",
        "driver": driver_name,
        "database": database,
        "table": table,
        "columns": columns,
        "indexes": indexes,
    }


def command_preview_table(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    database = resolve_database(args.database, config)
    table = args.table.strip()
    if not table:
        raise OperationError("table is required.")
    page = ensure_positive_int(int(args.page), field="page", error_cls=OperationError)
    page_size = ensure_positive_int(
        int(args.page_size), field="page_size", error_cls=OperationError
    )
    if page_size > MAX_PAGE_SIZE:
        raise OperationError(
            f"page_size {page_size} exceeds the maximum of {MAX_PAGE_SIZE}. "
            "Use paging instead of attempting full-table output."
        )

    offset = (page - 1) * page_size
    quoted_table = f"{quote_identifier(database)}.{quote_identifier(table)}"

    connection, driver_name = open_connection(config, database=database)
    try:
        cursor = connection.cursor()
        cursor.execute(f"SELECT COUNT(*) AS total_rows FROM {quoted_table}")
        total_rows = int(fetch_one_value(cursor) or 0)

        cursor.execute(
            f"SELECT * FROM {quoted_table} LIMIT %s OFFSET %s",
            (page_size, offset),
        )
        rows = fetch_rows(cursor)
        columns = [column[0] for column in (cursor.description or [])]
    finally:
        connection.close()

    total_pages = math.ceil(total_rows / page_size) if total_rows else 0

    return {
        "command": "preview-table",
        "driver": driver_name,
        "database": database,
        "table": table,
        "page": page,
        "page_size": page_size,
        "max_page_size": MAX_PAGE_SIZE,
        "total_rows": total_rows,
        "total_pages": total_pages,
        "columns": columns,
        "rows": rows,
    }


def run_command(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "init":
        return command_init(args)
    if args.command == "list-databases":
        return command_list_databases()
    if args.command == "list-tables":
        return command_list_tables(args)
    if args.command == "describe-table":
        return command_describe_table(args)
    if args.command == "preview-table":
        return command_preview_table(args)
    raise OperationError(f"Unknown command: {args.command}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        payload = run_command(args)
    except SkillError as exc:
        emit_json({"error": str(exc)}, stream=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive last resort
        emit_json({"error": f"Unexpected failure: {exc}"}, stream=sys.stderr)
        return 1
    emit_json(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
