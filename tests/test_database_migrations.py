import tempfile
import unittest
from pathlib import Path

from services.database import DatabaseManager
from services.migrations import (
    Migration,
    MigrationError,
    migrate_database,
)


def _check_connection_is_usable(connection):
    connection.execute("SELECT 1")


class TestDatabaseMigrations(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        database_path = Path(self.temporary_directory.name) / "migration.db"
        self.database_manager = DatabaseManager(database_path)

    def _initialize_base_schema(self):
        self.database_manager.initialize_database()

    @staticmethod
    def _migration_one():
        def apply(connection):
            connection.execute(
                """
                CREATE TABLE migration_marker (
                    marker_id TEXT PRIMARY KEY NOT NULL,
                    value TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO migration_marker (marker_id, value)
                VALUES ('once', 'applied')
                """
            )

        def verify(connection):
            table = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table' AND name = 'migration_marker'
                """
            ).fetchone()
            if table is None:
                raise AssertionError("Migration marker table is missing.")

        return Migration(
            version=1,
            name="test marker migration",
            apply=apply,
            verify=verify,
        )

    def test_fresh_database_initializes_at_baseline_schema(self):
        self._initialize_base_schema()

        resulting_version = migrate_database(self.database_manager)

        self.assertEqual(resulting_version, 0)
        self.assertEqual(self.database_manager.get_schema_version(), 0)
        with self.database_manager.connection() as connection:
            tables = {
                row["name"]
                for row in connection.execute(
                    """
                    SELECT name FROM sqlite_master WHERE type = 'table'
                    """
                )
            }
        self.assertTrue(
            {"women", "assessments", "investigations", "appointments"}
            .issubset(tables)
        )

    def test_baseline_tables_retain_expected_columns_and_relationships(self):
        self._initialize_base_schema()
        migrate_database(self.database_manager)

        expected_columns = {
            "women": (
                "person_id",
                "full_name",
                "date_of_birth",
                "contact_number",
            ),
            "assessments": (
                "assessment_id",
                "person_id",
                "assessment_date",
                "status",
                "notes",
            ),
            "investigations": (
                "investigation_id",
                "assessment_id",
                "investigation_name",
                "investigation_date",
                "status",
                "result",
            ),
            "appointments": (
                "appointment_id",
                "person_id",
                "assessment_id",
                "purpose",
                "appointment_date",
                "status",
                "notes",
            ),
        }

        with self.database_manager.connection() as connection:
            for table, columns in expected_columns.items():
                with self.subTest(table=table):
                    actual = tuple(
                        row["name"]
                        for row in connection.execute(
                            f'PRAGMA table_info("{table}")'
                        )
                    )
                    self.assertEqual(actual, columns)

            assessment_fks = connection.execute(
                'PRAGMA foreign_key_list("assessments")'
            ).fetchall()
            self.assertEqual(len(assessment_fks), 1)
            self.assertEqual(assessment_fks[0]["table"], "women")
            self.assertEqual(assessment_fks[0]["on_delete"], "RESTRICT")

            appointment_fks = connection.execute(
                'PRAGMA foreign_key_list("appointments")'
            ).fetchall()
            self.assertEqual(len(appointment_fks), 3)
            self.assertTrue(
                all(row["on_delete"] == "RESTRICT" for row in appointment_fks)
            )

            assessment_indexes = connection.execute(
                'PRAGMA index_list("assessments")'
            ).fetchall()
            composite_unique = False
            for index in assessment_indexes:
                if not index["unique"]:
                    continue
                escaped_name = index["name"].replace('"', '""')
                index_columns = tuple(
                    row["name"]
                    for row in connection.execute(
                        f'PRAGMA index_info("{escaped_name}")'
                    )
                )
                if index_columns == ("assessment_id", "person_id"):
                    composite_unique = True
            self.assertTrue(composite_unique)

    def test_successful_migration_records_schema_version(self):
        self._initialize_base_schema()

        version = migrate_database(
            self.database_manager,
            migrations=(self._migration_one(),),
        )

        self.assertEqual(version, 1)
        self.assertEqual(self.database_manager.get_schema_version(), 1)

    def test_migration_is_not_applied_twice(self):
        self._initialize_base_schema()
        migration = self._migration_one()

        migrate_database(self.database_manager, migrations=(migration,))
        migrate_database(self.database_manager, migrations=(migration,))

        with self.database_manager.connection() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM migration_marker"
            ).fetchone()[0]
        self.assertEqual(count, 1)
        self.assertEqual(self.database_manager.get_schema_version(), 1)

    def test_failed_migration_rolls_back_schema_and_version(self):
        self._initialize_base_schema()

        def fail_after_ddl(connection):
            connection.execute(
                "CREATE TABLE temporary_change (value TEXT NOT NULL)"
            )
            raise RuntimeError("intentional test failure")

        migration = Migration(
            version=1,
            name="failing test migration",
            apply=fail_after_ddl,
            verify=_check_connection_is_usable,
        )

        with self.assertRaisesRegex(MigrationError, "rolled back"):
            migrate_database(
                self.database_manager,
                migrations=(migration,),
            )

        self.assertEqual(self.database_manager.get_schema_version(), 0)
        with self.database_manager.connection() as connection:
            table = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name = 'temporary_change'
                """
            ).fetchone()
        self.assertIsNone(table)

    def test_migration_errors_from_callbacks_report_rollback(self):
        self._initialize_base_schema()

        def fail_with_migration_error(connection):
            connection.execute(
                "CREATE TABLE temporary_change (value TEXT NOT NULL)"
            )
            raise MigrationError("intentional migration error")

        migration = Migration(
            version=1,
            name="migration error test",
            apply=fail_with_migration_error,
            verify=_check_connection_is_usable,
        )

        with self.assertRaisesRegex(MigrationError, "rolled back"):
            migrate_database(
                self.database_manager,
                migrations=(migration,),
            )

        self.assertEqual(self.database_manager.get_schema_version(), 0)
        with self.database_manager.connection() as connection:
            table = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name = 'temporary_change'
                """
            ).fetchone()
        self.assertIsNone(table)

    def test_foreign_key_enforcement_remains_enabled_after_migration(self):
        self._initialize_base_schema()
        migrate_database(self.database_manager)

        connection = self.database_manager.get_connection()
        try:
            enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]
        finally:
            self.database_manager.close_connection(connection)

        self.assertEqual(enabled, 1)

    def test_existing_records_and_relationships_survive_migration(self):
        self._initialize_base_schema()
        with self.database_manager.connection() as connection:
            connection.execute(
                """
                INSERT INTO women (
                    person_id, full_name, date_of_birth, contact_number
                )
                VALUES ('woman-1', 'Fictional Example', '1990-05-14',
                        '0700000000')
                """
            )
            connection.execute(
                """
                INSERT INTO assessments (
                    assessment_id, person_id, assessment_date, status
                )
                VALUES ('assessment-1', 'woman-1', '2026-01-15', 'open')
                """
            )
            connection.execute(
                """
                INSERT INTO investigations (
                    investigation_id, assessment_id, investigation_name,
                    status
                )
                VALUES (
                    'investigation-1', 'assessment-1',
                    'Fictional laboratory test', 'requested'
                )
                """
            )
            connection.execute(
                """
                INSERT INTO appointments (
                    appointment_id, person_id, assessment_id, purpose, status
                )
                VALUES (
                    'appointment-1', 'woman-1', 'assessment-1',
                    'Fictional follow-up', 'scheduled'
                )
                """
            )

        migrate_database(
            self.database_manager,
            migrations=(self._migration_one(),),
        )

        with self.database_manager.connection() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT person_id FROM women"
                ).fetchone()[0],
                "woman-1",
            )
            self.assertEqual(
                connection.execute(
                    "SELECT person_id FROM assessments"
                ).fetchone()[0],
                "woman-1",
            )
            self.assertEqual(
                connection.execute(
                    "SELECT assessment_id FROM investigations"
                ).fetchone()[0],
                "assessment-1",
            )
            appointment = connection.execute(
                """
                SELECT person_id, assessment_id
                FROM appointments
                WHERE appointment_id = 'appointment-1'
                """
            ).fetchone()
            self.assertEqual(
                (appointment["person_id"], appointment["assessment_id"]),
                ("woman-1", "assessment-1"),
            )
            self.assertEqual(
                connection.execute("PRAGMA foreign_key_check").fetchall(),
                [],
            )

    def test_unsupported_schema_version_is_rejected_without_changes(self):
        self._initialize_base_schema()
        with self.database_manager.connection() as connection:
            connection.execute("PRAGMA user_version = 99")

        with self.assertRaisesRegex(MigrationError, "newer"):
            migrate_database(
                self.database_manager,
                migrations=(self._migration_one(),),
            )

        self.assertEqual(self.database_manager.get_schema_version(), 99)
        with self.database_manager.connection() as connection:
            table = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name = 'migration_marker'
                """
            ).fetchone()
        self.assertIsNone(table)

    def test_inconsistent_baseline_schema_is_rejected(self):
        with self.database_manager.connection() as connection:
            connection.execute(
                "CREATE TABLE women (person_id TEXT PRIMARY KEY)"
            )

        with self.assertRaisesRegex(MigrationError, "Baseline schema"):
            migrate_database(self.database_manager)

        self.assertEqual(self.database_manager.get_schema_version(), 0)

    def test_migration_versions_must_be_contiguous_and_ordered(self):
        self._initialize_base_schema()
        migration = Migration(
            version=2,
            name="skipped version",
            apply=_check_connection_is_usable,
            verify=_check_connection_is_usable,
        )

        with self.assertRaisesRegex(MigrationError, "contiguous"):
            migrate_database(
                self.database_manager,
                migrations=(migration,),
            )

        self.assertEqual(self.database_manager.get_schema_version(), 0)

    def test_database_connection_context_still_commits_and_rolls_back(self):
        self._initialize_base_schema()

        with self.database_manager.connection() as connection:
            connection.execute(
                """
                INSERT INTO women (
                    person_id, full_name, date_of_birth, contact_number
                )
                VALUES ('committed', 'Fictional Example', '1990-05-14',
                        '0700000000')
                """
            )

        with self.database_manager.connection() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM women WHERE person_id = 'committed'"
                ).fetchone()[0],
                1,
            )

        with self.assertRaisesRegex(RuntimeError, "rollback test"):
            with self.database_manager.connection() as connection:
                connection.execute(
                    """
                    INSERT INTO women (
                        person_id, full_name, date_of_birth, contact_number
                    )
                    VALUES ('rolled-back', 'Fictional Example',
                            '1990-05-14', '0700000001')
                    """
                )
                raise RuntimeError("rollback test")

        with self.database_manager.connection() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM women "
                    "WHERE person_id = 'rolled-back'"
                ).fetchone()[0],
                0,
            )


if __name__ == "__main__":
    unittest.main()
