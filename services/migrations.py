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


_V1_FACILITY_COLUMNS = (
    ("facility_id", "TEXT", 1, None, 1),
    ("facility_code", "TEXT", 1, None, 0),
    ("facility_name", "TEXT", 1, None, 0),
    ("district", "TEXT", 0, None, 0),
    ("region", "TEXT", 0, None, 0),
    ("timezone", "TEXT", 1, None, 0),
    ("is_active", "INTEGER", 1, "1", 0),
    ("created_at", "TEXT", 1, None, 0),
)

_V1_WOMAN_COLUMNS = _BASE_COLUMNS["women"] + (
    ("data_origin", "TEXT", 1, "'unclassified'", 0),
)

_V1_SNAPSHOT_TABLES = {
    table_name: f"_migration_v1_snapshot_{table_name}"
    for table_name in _BASE_COLUMNS
}

_DEMO_MARKERS = {
    "person_id": "DEMO-WOMAN-",
    "contact_number": "UG-TEST-0700-TEST-",
    "assessment_id": "DEMO-ASSESSMENT-",
    "investigation_id": "DEMO-INV-",
    "appointment_id": "DEMO-APPT-",
}


def _has_demo_numeric_suffix(value: object, marker: str) -> bool:
    """Match a generated marker followed by at least three ASCII digits."""
    if not isinstance(value, str) or not value.startswith(marker):
        return False
    suffix = value[len(marker) :]
    return len(suffix) >= 3 and suffix.isascii() and suffix.isdigit()


def _snapshot_v0_records(connection: sqlite3.Connection) -> None:
    """Keep a transaction-local snapshot for the migration verification."""
    for table_name, columns in _BASE_COLUMNS.items():
        snapshot_name = _V1_SNAPSHOT_TABLES[table_name]
        column_names = ", ".join(f'"{column[0]}"' for column in columns)
        connection.execute(
            f'CREATE TEMP TABLE "{snapshot_name}" AS '
            f'SELECT {column_names} FROM "{table_name}"'
        )


def _classify_synthetic_demo_women(
    connection: sqlite3.Connection,
) -> None:
    """Classify only women with matching demo markers and complete links."""
    women = connection.execute(
        "SELECT person_id, contact_number FROM women"
    ).fetchall()
    for woman in women:
        person_id = woman["person_id"]
        contact_number = woman["contact_number"]
        if not (
            _has_demo_numeric_suffix(
                person_id, _DEMO_MARKERS["person_id"]
            )
            and _has_demo_numeric_suffix(
                contact_number, _DEMO_MARKERS["contact_number"]
            )
        ):
            continue

        assessments = connection.execute(
            """
            SELECT assessment_id, person_id
            FROM assessments
            WHERE person_id = ?
            """,
            (person_id,),
        ).fetchall()
        if len(assessments) != 1:
            continue

        assessment = assessments[0]
        assessment_id = assessment["assessment_id"]
        if (
            assessment["person_id"] != person_id
            or not _has_demo_numeric_suffix(
                assessment_id,
                _DEMO_MARKERS["assessment_id"],
            )
        ):
            continue

        investigations = connection.execute(
            """
            SELECT investigation_id, assessment_id
            FROM investigations
            WHERE assessment_id = ?
            """,
            (assessment_id,),
        ).fetchall()
        if len(investigations) != 2 or any(
            investigation["assessment_id"] != assessment_id
            or not _has_demo_numeric_suffix(
                investigation["investigation_id"],
                _DEMO_MARKERS["investigation_id"],
            )
            for investigation in investigations
        ):
            continue

        appointments = connection.execute(
            """
            SELECT appointment_id, person_id, assessment_id
            FROM appointments
            WHERE person_id = ?
            """,
            (person_id,),
        ).fetchall()
        if len(appointments) != 1:
            continue

        appointment = appointments[0]
        if not (
            appointment["person_id"] == person_id
            and appointment["assessment_id"] == assessment_id
            and _has_demo_numeric_suffix(
                appointment["appointment_id"],
                _DEMO_MARKERS["appointment_id"],
            )
        ):
            continue

        connection.execute(
            """
            UPDATE women
            SET data_origin = 'synthetic_demo'
            WHERE person_id = ? AND data_origin = 'unclassified'
            """,
            (person_id,),
        )


def _apply_stage1_migration(connection: sqlite3.Connection) -> None:
    """Add facilities and origin classification without changing records."""
    _snapshot_v0_records(connection)
    connection.execute(
        """
        CREATE TABLE facilities (
            facility_id TEXT PRIMARY KEY NOT NULL
                CHECK (
                    length(
                        trim(
                            facility_id,
                            ' ' || char(9) || char(10) || char(13)
                        )
                    ) > 0
                ),
            facility_code TEXT NOT NULL UNIQUE
                CHECK (
                    length(
                        trim(
                            facility_code,
                            ' ' || char(9) || char(10) || char(13)
                        )
                    ) > 0
                ),
            facility_name TEXT NOT NULL
                CHECK (
                    length(
                        trim(
                            facility_name,
                            ' ' || char(9) || char(10) || char(13)
                        )
                    ) > 0
                ),
            district TEXT,
            region TEXT,
            timezone TEXT NOT NULL
                CHECK (
                    length(
                        trim(
                            timezone,
                            ' ' || char(9) || char(10) || char(13)
                        )
                    ) > 0
                ),
            is_active INTEGER NOT NULL DEFAULT 1
                CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL
                CHECK (
                    length(
                        trim(
                            created_at,
                            ' ' || char(9) || char(10) || char(13)
                        )
                    ) > 0
                )
        )
        """
    )
    connection.execute(
        """
        ALTER TABLE women
        ADD COLUMN data_origin TEXT NOT NULL DEFAULT 'unclassified'
            CHECK (
                data_origin IN (
                    'synthetic_demo',
                    'operational',
                    'unclassified'
                )
            )
        """
    )
    _classify_synthetic_demo_women(connection)


def _verify_v1_record_preservation(
    connection: sqlite3.Connection,
) -> None:
    """Compare original v0 records to the transaction-local snapshots."""
    snapshot_names = {
        row["name"]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_temp_master
            WHERE type = 'table'
                AND name GLOB '_migration_v1_snapshot_*'
            """
        ).fetchall()
    }
    expected_names = set(_V1_SNAPSHOT_TABLES.values())
    if not snapshot_names:
        return
    if snapshot_names != expected_names:
        raise MigrationError(
            "Migration 1 record-preservation snapshots are incomplete."
        )

    for table_name, snapshot_name in _V1_SNAPSHOT_TABLES.items():
        column_names = ", ".join(
            f'"{column[0]}"' for column in _BASE_COLUMNS[table_name]
        )
        snapshot_differs = connection.execute(
            f"""
            SELECT EXISTS(
                SELECT {column_names} FROM temp."{snapshot_name}"
                EXCEPT
                SELECT {column_names} FROM main."{table_name}"
            ) OR EXISTS(
                SELECT {column_names} FROM main."{table_name}"
                EXCEPT
                SELECT {column_names} FROM temp."{snapshot_name}"
            )
            """
        ).fetchone()[0]
        if snapshot_differs:
            raise MigrationError(
                f"Migration 1 changed existing records in '{table_name}'."
            )


def _verify_stage1_migration(connection: sqlite3.Connection) -> None:
    """Validate Stage 1 schema, data-origin values, and preserved records."""
    tables = {
        row["name"]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()
    }
    if tables != set(_BASE_COLUMNS) | {"facilities"}:
        raise MigrationError(
            "Migration 1 schema mismatch: expected the base tables and "
            "facilities."
        )

    facility_columns = tuple(
        (
            row["name"],
            row["type"].upper(),
            row["notnull"],
            row["dflt_value"],
            row["pk"],
        )
        for row in connection.execute(
            'PRAGMA table_info("facilities")'
        ).fetchall()
    )
    if facility_columns != _V1_FACILITY_COLUMNS:
        raise MigrationError(
            "Migration 1 facilities columns do not match the required schema."
        )

    unique_code = False
    for index in connection.execute(
        'PRAGMA index_list("facilities")'
    ).fetchall():
        if not index["unique"]:
            continue
        index_name = index["name"].replace('"', '""')
        columns = tuple(
            row["name"]
            for row in connection.execute(
                f'PRAGMA index_info("{index_name}")'
            ).fetchall()
        )
        if columns == ("facility_code",):
            unique_code = True
            break
    if not unique_code:
        raise MigrationError(
            "Migration 1 facility_code must have a unique constraint."
        )

    facility_table = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'table' AND name = 'facilities'
        """
    ).fetchone()
    facility_sql = _normalize_sql(facility_table["sql"])
    facility_checks = (
        "length(trim(facility_id,' '||char(9)||char(10)||char(13)))>0",
        "length(trim(facility_code,' '||char(9)||char(10)||char(13)))>0",
        "length(trim(facility_name,' '||char(9)||char(10)||char(13)))>0",
        "length(trim(timezone,' '||char(9)||char(10)||char(13)))>0",
        "is_activein(0,1)",
        "length(trim(created_at,' '||char(9)||char(10)||char(13)))>0",
    )
    if any(fragment not in facility_sql for fragment in facility_checks):
        raise MigrationError(
            "Migration 1 facilities table is missing required constraints."
        )
    if _foreign_keys_for_table(connection, "facilities"):
        raise MigrationError(
            "Migration 1 facilities table must not have foreign keys."
        )

    woman_columns = tuple(
        (
            row["name"],
            row["type"].upper(),
            row["notnull"],
            row["dflt_value"],
            row["pk"],
        )
        for row in connection.execute(
            'PRAGMA table_info("women")'
        ).fetchall()
    )
    if woman_columns != _V1_WOMAN_COLUMNS:
        raise MigrationError(
            "Migration 1 women.data_origin does not match the required schema."
        )

    women_table = connection.execute(
        """
        SELECT sql
        FROM sqlite_master
        WHERE type = 'table' AND name = 'women'
        """
    ).fetchone()
    women_sql = _normalize_sql(women_table["sql"])
    if (
        "data_originin('synthetic_demo','operational','unclassified')"
        not in women_sql
    ):
        raise MigrationError(
            "Migration 1 women.data_origin is missing its allowed-value "
            "constraint."
        )
    invalid_origins = connection.execute(
        """
        SELECT COUNT(*)
        FROM women
        WHERE data_origin IS NULL
            OR data_origin NOT IN (
                'synthetic_demo',
                'operational',
                'unclassified'
            )
        """
    ).fetchone()[0]
    if invalid_origins:
        raise MigrationError(
            "Migration 1 found women with invalid data-origin values."
        )

    for table_name, expected_foreign_keys in _BASE_FOREIGN_KEYS.items():
        if _foreign_keys_for_table(connection, table_name) != (
            expected_foreign_keys
        ):
            raise MigrationError(
                f"Migration 1 changed foreign keys in '{table_name}'."
            )

    violations = connection.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise MigrationError(
            "Migration 1 found foreign-key violations."
        )

    _verify_v1_record_preservation(connection)


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version=1,
        name="facilities and woman data origin",
        apply=_apply_stage1_migration,
        verify=_verify_stage1_migration,
    ),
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
