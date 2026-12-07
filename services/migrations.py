"""Explicit, transactional SQLite schema migrations.

Schema version 0 is the existing four-table application schema. Future
migrations are registered in order, starting at version 1.
"""

import sqlite3
from dataclasses import dataclass
from typing import Callable, Sequence

from services.database import DatabaseManager


class MigrationError(RuntimeError):
    """Raised when a database cannot safely be migrated or verified."""


@dataclass(frozen=True)
class Migration:
    """Describe one ordered schema migration and its verification function."""

    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]
    verify: Callable[[sqlite3.Connection], None]


# No application-schema changes are included in this infrastructure stage.
MIGRATIONS: tuple[Migration, ...] = ()


_BASE_COLUMNS = {
    "women": (
        ("person_id", "TEXT", 1, None, 1),
        ("full_name", "TEXT", 1, None, 0),
        ("date_of_birth", "TEXT", 1, None, 0),
        ("contact_number", "TEXT", 1, None, 0),
    ),
    "assessments": (
        ("assessment_id", "TEXT", 1, None, 1),
        ("person_id", "TEXT", 1, None, 0),
        ("assessment_date", "TEXT", 1, None, 0),
        ("status", "TEXT", 1, None, 0),
        ("notes", "TEXT", 1, "''", 0),
    ),
    "investigations": (
        ("investigation_id", "TEXT", 1, None, 1),
        ("assessment_id", "TEXT", 1, None, 0),
        ("investigation_name", "TEXT", 1, None, 0),
        ("investigation_date", "TEXT", 0, None, 0),
        ("status", "TEXT", 1, None, 0),
        ("result", "TEXT", 1, "''", 0),
    ),
    "appointments": (
        ("appointment_id", "TEXT", 1, None, 1),
        ("person_id", "TEXT", 1, None, 0),
        ("assessment_id", "TEXT", 0, None, 0),
        ("purpose", "TEXT", 1, None, 0),
        ("appointment_date", "TEXT", 0, None, 0),
        ("status", "TEXT", 1, None, 0),
        ("notes", "TEXT", 1, "''", 0),
    ),
}

_BASE_FOREIGN_KEYS = {
    "women": (),
    "assessments": (
        ("women", (("person_id", "person_id"),), "RESTRICT"),
    ),
    "investigations": (
        ("assessments", (("assessment_id", "assessment_id"),), "RESTRICT"),
    ),
    "appointments": (
        (
            "assessments",
            (
                ("assessment_id", "assessment_id"),
                ("person_id", "person_id"),
            ),
            "RESTRICT",
        ),
        ("women", (("person_id", "person_id"),), "RESTRICT"),
    ),
}

_BASE_CHECK_FRAGMENTS = {
    "women": (
        "length(trim(person_id,' '||char(9)||char(10)||char(13)))>0",
        "length(trim(full_name,' '||char(9)||char(10)||char(13)))>0",
        "typeof(date_of_birth)='text'",
        "date_of_birthglob'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'",
        "substr(date_of_birth,1,4)<>'0000'",
        "date(date_of_birth,'+0 days')=date_of_birth",
        "length(trim(contact_number,' '||char(9)||char(10)||char(13)))>0",
    ),
    "assessments": (
        "length(trim(assessment_id,' '||char(9)||char(10)||char(13)))>0",
        "typeof(assessment_date)='text'",
        "assessment_dateglob'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'",
        "substr(assessment_date,1,4)<>'0000'",
        "date(assessment_date,'+0 days')=assessment_date",
        "'open'",
        "'completed'",
        "'follow_up_required'",
        "'in_progress'",
        "'cancelled'",
    ),
    "investigations": (
        "length(trim(investigation_id,' '||char(9)||char(10)||char(13)))>0",
        "length(trim(investigation_name,' '||char(9)||char(10)||char(13)))>0",
        "investigation_dateisnull",
        "typeof(investigation_date)='text'",
        "investigation_dateglob'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'",
        "date(investigation_date,'+0 days')=investigation_date",
        "'requested'",
        "'pending'",
        "'completed'",
        "'cancelled'",
    ),
    "appointments": (
        "length(trim(appointment_id,' '||char(9)||char(10)||char(13)))>0",
        "length(trim(purpose,' '||char(9)||char(10)||char(13)))>0",
        "appointment_dateisnull",
        "typeof(appointment_date)='text'",
        "appointment_dateglob'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'",
        "date(appointment_date,'+0 days')=appointment_date",
        "'scheduled'",
        "'confirmed'",
        "'completed'",
        "'cancelled'",
        "'missed'",
        "'rescheduled'",
    ),
}


def _validate_migration_list(migrations: Sequence[Migration]) -> None:
    """Require a complete, uniquely numbered migration sequence."""
    if not isinstance(migrations, Sequence):
        raise TypeError("migrations must be an ordered sequence.")

    for expected_version, migration in enumerate(migrations, start=1):
        if not isinstance(migration, Migration):
            raise TypeError("Every migration must be a Migration object.")
        if isinstance(migration.version, bool) or not isinstance(
            migration.version, int
        ):
            raise MigrationError("Migration versions must be integers.")
        if migration.version != expected_version:
            raise MigrationError(
                "Migration versions must be unique, ordered, and contiguous "
                "starting at 1."
            )
        if not isinstance(migration.name, str) or not migration.name.strip():
            raise MigrationError(
                f"Migration version {migration.version} needs a nonblank name."
            )
        if not callable(migration.apply) or not callable(migration.verify):
            raise MigrationError(
                f"Migration version {migration.version} needs callable "
                "apply and verify functions."
            )


def _foreign_keys_for_table(
    connection: sqlite3.Connection, table_name: str
) -> tuple[tuple[str, tuple[tuple[str, str], ...], str], ...]:
    """Return foreign keys grouped by constraint, including composite keys."""
    escaped_table = table_name.replace('"', '""')
    rows = connection.execute(
        f'PRAGMA foreign_key_list("{escaped_table}")'
    ).fetchall()
    grouped: dict[int, list[sqlite3.Row]] = {}
    for row in rows:
        grouped.setdefault(row["id"], []).append(row)

    result = []
    for constraint_rows in grouped.values():
        ordered_rows = sorted(constraint_rows, key=lambda row: row["seq"])
        result.append(
            (
                ordered_rows[0]["table"],
                tuple(
                    (row["from"], row["to"])
                    for row in ordered_rows
                ),
                ordered_rows[0]["on_delete"].upper(),
            )
        )
    return tuple(sorted(result))


def _has_assessment_composite_unique(
    connection: sqlite3.Connection,
) -> bool:
    """Check the unique key required by appointments' composite foreign key."""
    indexes = connection.execute(
        'PRAGMA index_list("assessments")'
    ).fetchall()
    for index in indexes:
        if not index["unique"]:
            continue
        escaped_index = index["name"].replace('"', '""')
        columns = connection.execute(
            f'PRAGMA index_info("{escaped_index}")'
        ).fetchall()
        if tuple(row["name"] for row in columns) == (
            "assessment_id",
            "person_id",
        ):
            return True
    return False


def _normalize_sql(sql: str) -> str:
    """Remove SQL formatting whitespace while preserving quoted text."""
    normalized: list[str] = []
    in_string = False
    index = 0
    while index < len(sql):
        character = sql[index]
        if character == "'":
            normalized.append(character)
            if in_string and index + 1 < len(sql) and sql[index + 1] == "'":
                normalized.append("'")
                index += 2
                continue
            in_string = not in_string
        elif not character.isspace() or in_string:
            normalized.append(character.lower())
        index += 1
    return "".join(normalized)


def _validate_base_schema(connection: sqlite3.Connection) -> None:
    """Validate the existing v0 schema before adopting or extending it."""
    application_tables = {
        row["name"]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()
    }
    if application_tables != set(_BASE_COLUMNS):
        raise MigrationError(
            "Baseline schema mismatch: expected exactly the existing four "
            "application tables."
        )

    for table_name, expected_columns in _BASE_COLUMNS.items():
        table = connection.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,),
        ).fetchone()
        if table is None or table["sql"] is None:
            raise MigrationError(
                f"Baseline schema is incomplete: table '{table_name}' "
                "is missing."
            )

        actual_columns = tuple(
            (
                row["name"],
                row["type"].upper(),
                row["notnull"],
                row["dflt_value"],
                row["pk"],
            )
            for row in connection.execute(
                f'PRAGMA table_info("{table_name}")'
            ).fetchall()
        )
        if actual_columns != expected_columns:
            raise MigrationError(
                f"Baseline schema mismatch in table '{table_name}': "
                "columns, types, nullability, defaults, or primary keys "
                "differ from the supported schema."
            )

        normalized_sql = _normalize_sql(table["sql"])
        missing_fragments = [
            fragment
            for fragment in _BASE_CHECK_FRAGMENTS[table_name]
            if fragment not in normalized_sql
        ]
        if missing_fragments:
            raise MigrationError(
                f"Baseline schema mismatch in table '{table_name}': "
                "one or more required CHECK constraints are missing."
            )

        actual_foreign_keys = _foreign_keys_for_table(
            connection, table_name
        )
        if actual_foreign_keys != _BASE_FOREIGN_KEYS[table_name]:
            raise MigrationError(
                f"Baseline schema mismatch in table '{table_name}': "
                "foreign-key relationships or delete rules differ."
            )

    if not _has_assessment_composite_unique(connection):
        raise MigrationError(
            "Baseline schema mismatch: assessments must retain the unique "
            "(assessment_id, person_id) key."
        )

    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise MigrationError(
            "Baseline data contains foreign-key violations; migration "
            "was not applied."
        )


def _read_schema_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("PRAGMA user_version").fetchone()
    version = int(row[0])
    if version < 0:
        raise MigrationError("Database schema version cannot be negative.")
    return version


def migrate_database(
    database_manager: DatabaseManager,
    migrations: Sequence[Migration] = MIGRATIONS,
) -> int:
    """Apply pending migrations atomically and return the resulting version.

    The caller must initialize a fresh database first. Schema version 0 is
    the existing four-table schema. A single transaction covers all pending
    migrations, so any failure rolls back their schema changes and version
    updates together.
    """
    if not isinstance(database_manager, DatabaseManager):
        raise TypeError("database_manager must be a DatabaseManager.")
    _validate_migration_list(migrations)

    active_version: int | None = None
    migration_started = False
    try:
        with database_manager.connection() as connection:
            foreign_keys_enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]
            if foreign_keys_enabled != 1:
                raise MigrationError(
                    "SQLite foreign-key enforcement must be enabled before "
                    "migrations run."
                )

            connection.execute("BEGIN IMMEDIATE")
            current_version = _read_schema_version(connection)
            latest_supported_version = len(migrations)
            if current_version > latest_supported_version:
                raise MigrationError(
                    f"Database schema version {current_version} is newer "
                    f"than the latest supported version "
                    f"{latest_supported_version}."
                )

            if current_version == 0:
                _validate_base_schema(connection)
            else:
                migrations[current_version - 1].verify(connection)

            for migration in migrations[current_version:]:
                active_version = migration.version
                migration_started = True
                migration.apply(connection)
                migration.verify(connection)

                violations = connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()
                if violations:
                    raise MigrationError(
                        f"Migration {migration.version} "
                        f"('{migration.name}') caused foreign-key violations."
                    )

                connection.execute(
                    f"PRAGMA user_version = {migration.version}"
                )
                if _read_schema_version(connection) != migration.version:
                    raise MigrationError(
                        f"SQLite did not record schema version "
                        f"{migration.version}."
                    )
                active_version = None

            resulting_version = _read_schema_version(connection)
            if resulting_version > 0:
                migrations[resulting_version - 1].verify(connection)
            else:
                _validate_base_schema(connection)

            return resulting_version
    except Exception as error:
        if active_version is not None:
            migration = migrations[active_version - 1]
            raise MigrationError(
                f"Migration {active_version} ('{migration.name}') failed; "
                "all pending migration changes were rolled back."
            ) from error
        if migration_started:
            raise MigrationError(
                "Migration verification failed; all pending migration "
                "changes were rolled back."
            ) from error
        if isinstance(error, MigrationError):
            raise
        raise MigrationError(
            "Migration preflight or verification failed; no migration "
            "changes were committed."
        ) from error
