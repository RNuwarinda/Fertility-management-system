"""SQLite database setup and connection management for the application."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class DatabaseManager:
    """Create the application schema and manage SQLite connections."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        """Set the database path and ensure its parent directory exists."""
        if database_path is None:
            project_root = Path(__file__).resolve().parent.parent
            self.database_path = (
                project_root / "data" / "fertility_management.db"
            )
        else:
            self.database_path = Path(database_path)

        self.database_path.parent.mkdir(parents=True, exist_ok=True)

    def initialize_database(self) -> None:
        """Create the application's base tables if they do not exist.

        This method does not apply versioned migrations. Call the migration
        runner explicitly when a schema upgrade is approved.
        """
        with self.connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS women (
                    person_id TEXT PRIMARY KEY NOT NULL
                        CHECK (
                            length(
                                trim(
                                    person_id,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    full_name TEXT NOT NULL
                        CHECK (
                            length(
                                trim(
                                    full_name,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    date_of_birth TEXT NOT NULL
                        CHECK (
                            COALESCE(
                                typeof(date_of_birth) = 'text'
                                AND date_of_birth GLOB
                                    '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                                AND substr(date_of_birth, 1, 4) <> '0000'
                                AND date(date_of_birth, '+0 days') = date_of_birth,
                                0
                            )
                        ),
                    contact_number TEXT NOT NULL
                        CHECK (
                            length(
                                trim(
                                    contact_number,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        )
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS assessments (
                    assessment_id TEXT PRIMARY KEY NOT NULL
                        CHECK (
                            length(
                                trim(
                                    assessment_id,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    person_id TEXT NOT NULL,
                    assessment_date TEXT NOT NULL
                        CHECK (
                            COALESCE(
                                typeof(assessment_date) = 'text'
                                AND assessment_date GLOB
                                    '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                                AND substr(assessment_date, 1, 4) <> '0000'
                                AND date(assessment_date, '+0 days') = assessment_date,
                                0
                            )
                        ),
                    status TEXT NOT NULL
                        CHECK (
                            status IN (
                                'open',
                                'in_progress',
                                'completed',
                                'follow_up_required',
                                'cancelled'
                            )
                        ),
                    notes TEXT NOT NULL DEFAULT '',
                    UNIQUE (assessment_id, person_id),
                    FOREIGN KEY (person_id)
                        REFERENCES women (person_id)
                        ON DELETE RESTRICT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY NOT NULL
                        CHECK (
                            length(
                                trim(
                                    investigation_id,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    assessment_id TEXT NOT NULL,
                    investigation_name TEXT NOT NULL
                        CHECK (
                            length(
                                trim(
                                    investigation_name,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    investigation_date TEXT
                        CHECK (
                            investigation_date IS NULL
                            OR COALESCE(
                                typeof(investigation_date) = 'text'
                                AND investigation_date GLOB
                                    '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                                AND substr(investigation_date, 1, 4) <> '0000'
                                AND date(investigation_date, '+0 days')
                                    = investigation_date,
                                0
                            )
                        ),
                    status TEXT NOT NULL
                        CHECK (
                            status IN (
                                'requested',
                                'pending',
                                'completed',
                                'cancelled'
                            )
                        ),
                    result TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (assessment_id)
                        REFERENCES assessments (assessment_id)
                        ON DELETE RESTRICT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS appointments (
                    appointment_id TEXT PRIMARY KEY NOT NULL
                        CHECK (
                            length(
                                trim(
                                    appointment_id,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    person_id TEXT NOT NULL,
                    assessment_id TEXT,
                    purpose TEXT NOT NULL
                        CHECK (
                            length(
                                trim(
                                    purpose,
                                    ' ' || char(9) || char(10) || char(13)
                                )
                            ) > 0
                        ),
                    appointment_date TEXT
                        CHECK (
                            appointment_date IS NULL
                            OR COALESCE(
                                typeof(appointment_date) = 'text'
                                AND appointment_date GLOB
                                    '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                                AND substr(appointment_date, 1, 4) <> '0000'
                                AND date(appointment_date, '+0 days')
                                    = appointment_date,
                                0
                            )
                        ),
                    status TEXT NOT NULL
                        CHECK (
                            status IN (
                                'scheduled',
                                'confirmed',
                                'completed',
                                'cancelled',
                                'missed',
                                'rescheduled'
                            )
                        ),
                    notes TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (person_id)
                        REFERENCES women (person_id)
                        ON DELETE RESTRICT,
                    FOREIGN KEY (assessment_id, person_id)
                        REFERENCES assessments (assessment_id, person_id)
                        ON DELETE RESTRICT
                )
                """
            )

    def get_schema_version(self) -> int:
        """Return SQLite's application schema version for this database."""
        with self.connection() as connection:
            row = connection.execute("PRAGMA user_version").fetchone()
            return int(row[0])

    def get_connection(self) -> sqlite3.Connection:
        """Open a connection with foreign-key enforcement enabled."""
        connection = sqlite3.connect(str(self.database_path))
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error:
            connection.close()
            raise
        return connection

    def close_connection(
        self, connection: sqlite3.Connection | None
    ) -> None:
        """Close a connection if one was supplied."""
        if connection is not None:
            connection.close()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection that commits or rolls back and always closes.

        Use this method with a ``with`` block when performing database work.
        """
        connection = self.get_connection()
        try:
            with connection:
                yield connection
        finally:
            self.close_connection(connection)
