"""Переносит восстановленную копию Mastercom в чистую PostgreSQL."""

import argparse
import json
import os
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from time import monotonic

import psycopg
from psycopg import Cursor, sql
from psycopg.rows import TupleRow

AUTH_TABLES = {
    "auth_group",
    "auth_group_permissions",
    "auth_user",
    "auth_user_groups",
    "auth_user_user_permissions",
    "django_admin_log",
}
CATALOGS = {
    "django_content_type": ("app_label", "model"),
    "auth_permission": ("content_type_id", "codename"),
}
REFERENCES = {
    "auth_group_permissions": {"permission_id": "auth_permission"},
    "auth_user_user_permissions": {"permission_id": "auth_permission"},
    "django_admin_log": {"content_type_id": "django_content_type"},
    "auth_permission": {"content_type_id": "django_content_type"},
}

type Value = str | int | None
type Row = tuple[Value, ...]
type IdMaps = dict[str, dict[int, int]]


@dataclass(frozen=True)
class Table:
    """Колонки и данные одной таблицы MySQL."""

    columns: tuple[str, ...]
    types: tuple[str, ...]
    rows: list[Row]


def mysql_query(container: str, database: str, query: str) -> list[Row]:
    """Читает JSON-строки через клиент MySQL внутри контейнера."""
    process = subprocess.run(
        [
            "docker",
            "exec",
            container,
            "sh",
            "-ec",
            (
                'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysql -uroot --batch '
                '--raw --skip-column-names --default-character-set=utf8mb4 --database="$1" -e "$2"'
            ),
            "mysql",
            database,
            query,
        ],
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return [tuple(json.loads(line)) for line in process.stdout.split("\n") if line]


def source_tables(container: str, database: str) -> dict[str, Table]:
    """Читает прикладные данные, пользователей и справочники Django."""
    metadata = mysql_query(
        container,
        database,
        "SELECT JSON_ARRAY(table_name, column_name, data_type) "
        "FROM information_schema.columns WHERE table_schema = DATABASE() "
        "ORDER BY table_name, ordinal_position",
    )
    fields: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for name, column, kind in metadata:
        if not (
            isinstance(name, str) and isinstance(column, str) and isinstance(kind, str)
        ):
            raise TypeError("Неожиданный формат метаданных MySQL.")
        if name.startswith("incoming_") or name in AUTH_TABLES or name in CATALOGS:
            if not name.isidentifier() or not column.isidentifier():
                raise ValueError("Неожиданное имя таблицы или колонки MySQL.")
            fields[name].append((column, kind))
    missing = (AUTH_TABLES | CATALOGS.keys()) - fields.keys()
    if missing or not any(name.startswith("incoming_") for name in fields):
        raise ValueError(
            f"Неполная схема MySQL. Отсутствуют: {', '.join(sorted(missing))}."
        )

    tables: dict[str, Table] = {}
    for name, definitions in fields.items():
        columns, types = zip(*definitions, strict=True)
        values = ", ".join(
            f"CAST(`{column}` AS CHAR CHARACTER SET utf8mb4)" for column in columns
        )
        rows = mysql_query(
            container,
            database,
            f"SELECT JSON_ARRAY({values}) FROM `{name}` ORDER BY id",
        )
        tables[name] = Table(columns, types, rows)
    return tables


def remap_row(name: str, table: Table, row: Row, catalogs: IdMaps) -> Row:
    """Заменяет ссылки на справочники Django идентификаторами PostgreSQL."""
    values = list(row)
    for column, catalog in REFERENCES.get(name, {}).items():
        index = table.columns.index(column)
        source_id = values[index]
        if source_id is not None:
            values[index] = catalogs[catalog][int(source_id)]
    return tuple(values)


def merge_catalog(
    cursor: Cursor[TupleRow], name: str, table: Table, catalogs: IdMaps
) -> None:
    """Сопоставляет записи справочника по естественному ключу."""
    keys = CATALOGS[name]
    columns = tuple(column for column in table.columns if column != "id")
    identifiers = sql.SQL(", ").join
    insert = sql.SQL(
        "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO NOTHING"
    ).format(
        sql.Identifier(name),
        identifiers(map(sql.Identifier, columns)),
        identifiers(sql.Placeholder() for _ in columns),
        identifiers(map(sql.Identifier, keys)),
    )
    find = sql.SQL("SELECT id FROM {} WHERE {}").format(
        sql.Identifier(name),
        sql.SQL(" AND ").join(
            sql.SQL("{} = %s").format(sql.Identifier(key)) for key in keys
        ),
    )
    mapping: dict[int, int] = {}
    for row in table.rows:
        values = dict(
            zip(table.columns, remap_row(name, table, row, catalogs), strict=True)
        )
        cursor.execute(insert, tuple(values[column] for column in columns))
        cursor.execute(find, tuple(values[key] for key in keys))
        target = cursor.fetchone()
        source_id = values["id"]
        if target is None or source_id is None:
            raise ValueError(f"Не удалось сопоставить запись {name}.")
        mapping[int(source_id)] = target[0]
    catalogs[name] = mapping


def comparable(value: Value, kind: str) -> object:
    """Приводит значение MySQL к типу, который возвращает PostgreSQL."""
    if value is None:
        return None
    match kind:
        case "tinyint":
            return {"0": False, "1": True}[str(value)]
        case "int" | "bigint" | "smallint":
            return int(value)
        case "decimal":
            return Decimal(value)
        case "date":
            return date.fromisoformat(str(value))
        case "datetime":
            return datetime.fromisoformat(str(value)).replace(tzinfo=UTC)
        case "json":
            return json.loads(str(value))
        case _:
            return value


def copy_table(
    cursor: Cursor[TupleRow], name: str, table: Table, catalogs: IdMaps
) -> None:
    """Копирует и сверяет строки, затем сдвигает последовательность идентификаторов."""
    identifier = sql.Identifier(name)
    columns = sql.SQL(", ").join(map(sql.Identifier, table.columns))
    rows = [remap_row(name, table, row, catalogs) for row in table.rows]
    with cursor.copy(
        sql.SQL("COPY {} ({}) FROM STDIN").format(identifier, columns)
    ) as copy:
        for row in rows:
            copy.write_row(row)
    cursor.execute(sql.SQL("SELECT {} FROM {} ORDER BY id").format(columns, identifier))
    expected = [
        tuple(
            comparable(value, kind)
            for value, kind in zip(row, table.types, strict=True)
        )
        for row in rows
    ]
    if cursor.fetchall() != expected:
        raise ValueError(f"Данные таблицы {name} отличаются после переноса.")
    cursor.execute(
        sql.SQL(
            "SELECT pg_get_serial_sequence(%s, 'id'), COALESCE(MAX(id), 0) FROM {}"
        ).format(identifier),
        (name,),
    )
    identity = cursor.fetchone()
    if identity is None or identity[0] is None:
        raise ValueError(f"Не найдена последовательность для {name}.")
    cursor.execute(
        sql.SQL("ALTER SEQUENCE {} RESTART WITH {}").format(
            sql.Identifier(*identity[0].split(".")), sql.Literal(identity[1] + 1)
        )
    )


def transfer(tables: dict[str, Table]) -> None:
    """Загружает данные одной транзакцией в пустую схему Django."""
    data_tables = sorted(tables.keys() - CATALOGS.keys())
    catalogs: IdMaps = {}
    with (
        psycopg.connect(
            host=os.environ["DB_HOST"],
            port=os.environ["DB_PORT"],
            dbname=os.environ["DB_NAME"],
            user=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
        ) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute("SET LOCAL TIME ZONE 'UTC'")
        cursor.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND starts_with(table_name, 'incoming_')"
        )
        target_tables = {row[0] for row in cursor}
        source_names = {name for name in data_tables if name.startswith("incoming_")}
        if source_names != target_tables:
            raise ValueError("Набор прикладных таблиц MySQL и PostgreSQL отличается.")
        cursor.execute(
            sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(
                sql.SQL(", ").join(map(sql.Identifier, data_tables))
            )
        )
        for name in data_tables:
            cursor.execute(
                sql.SQL("SELECT * FROM {} LIMIT 1").format(sql.Identifier(name))
            )
            if cursor.fetchone() is not None:
                raise ValueError(f"Целевая таблица {name} должна быть пустой.")
            target_columns = {column.name for column in cursor.description or ()}
            if target_columns != set(tables[name].columns):
                raise ValueError(f"Схема таблицы {name} отличается.")
        cursor.execute("SET CONSTRAINTS ALL DEFERRED")
        for name in CATALOGS:
            merge_catalog(cursor, name, tables[name], catalogs)
        for name in data_tables:
            copy_table(cursor, name, tables[name], catalogs)
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def main() -> None:
    """Запускает перенос из указанного контейнера MySQL."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mysql_container")
    parser.add_argument("mysql_database")
    args = parser.parse_args()
    started = monotonic()
    tables = source_tables(args.mysql_container, args.mysql_database)
    transfer(tables)
    for name, table in sorted(tables.items()):
        print(f"{name}: {len(table.rows)}")
    print(f"Перенос и сверка завершены за {monotonic() - started:.2f} с.")


if __name__ == "__main__":
    main()
