import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.database import DatabaseManager
from services.migrations import (
    MIGRATIONS,
    Migration,
    MigrationError,
    migrate_database,
)


def _check_connection_is_usable(connection):
    connection.execute("SELECT 1")


_V0_RECORD_COLUMNS = {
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


class TestDatabaseMigrations(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        database_path = Path(self.temporary_directory.name) / "migration.db"
        self.database_manager = DatabaseManager(database_path)

    def _initialize_base_schema(self):
        self.database_manager.initialize_database()

    @staticmethod
    def _insert_person_with_records(
        connection,
        person_id,
        contact_number,
        assessment_id,
        investigation_ids,
        appointment_id,
    ):
        connection.execute(
            """
            INSERT INTO women (
                person_id, full_name, date_of_birth, contact_number
            )
            VALUES (?, 'Fictional Example', '1990-05-14', ?)
            """,
            (person_id, contact_number),
        )
        connection.execute(
            """
            INSERT INTO assessments (
                assessment_id, person_id, assessment_date, status, notes
            )
            VALUES (?, ?, '2026-01-15', 'open', 'fixture note')
            """,
            (assessment_id, person_id),
        )
        for investigation_id in investigation_ids:
            connection.execute(
                """
                INSERT INTO investigations (
                    investigation_id, assessment_id, investigation_name,
                    investigation_date, status, result
                )
                VALUES (?, ?, 'Fictional laboratory test',
                        '2026-01-16', 'requested', 'fixture result')
                """,
                (investigation_id, assessment_id),
            )
        connection.execute(
            """
            INSERT INTO appointments (
                appointment_id, person_id, assessment_id, purpose,
                appointment_date, status, notes
            )
            VALUES (?, ?, ?, 'Fictional follow-up', '2026-01-17',
                    'scheduled', 'fixture appointment')
            """,
            (appointment_id, person_id, assessment_id),
        )

    @staticmethod
    def _snapshot_base_records(connection):
        return {
            table_name: tuple(
                tuple(row)
                for row in connection.execute(
                    "SELECT "
                    + ", ".join(f'"{column}"' for column in columns)
                    + f' FROM "{table_name}" ORDER BY 1'
                )
            )
            for table_name, columns in _V0_RECORD_COLUMNS.items()
        }

    def _insert_classification_fixtures(self):
        with self.database_manager.connection() as connection:
            self._insert_person_with_records(
                connection,
                "DEMO-WOMAN-001",
                "UG-TEST-0700-TEST-042",
                "DEMO-ASSESSMENT-001",
                ("DEMO-INV-001", "DEMO-INV-002"),
                "DEMO-APPT-001",
            )
            self._insert_person_with_records(
                connection,
                "woman-unmarked",
                "0700000000",
                "assessment-unmarked",
                ("investigation-unmarked-1", "investigation-unmarked-2"),
                "appointment-unmarked",
            )
            self._insert_person_with_records(
                connection,
                "DEMO-WOMAN-003",
                "UG-TEST-0700-TEST-003",
                "DEMO-ASSESSMENT-003",
                ("DEMO-INV-003", "investigation-mismatched"),
                "DEMO-APPT-003",
            )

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

    def test_fresh_database_initializes_and_applies_version_one(self):
        self._initialize_base_schema()

        resulting_version = migrate_database(self.database_manager)

        self.assertEqual(resulting_version, 1)
        self.assertEqual(self.database_manager.get_schema_version(), 1)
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
                {
                    "women",
                    "assessments",
                    "investigations",
                    "appointments",
                    "facilities",
                }
                .issubset(tables)
            )
            self.assertEqual(
                tuple(
                    row["name"]
                    for row in connection.execute(
                        'PRAGMA table_info("women")'
                    )
                )[-1],
                "data_origin",
            )

    def test_baseline_tables_retain_expected_columns_and_relationships(self):
        self._initialize_base_schema()
        migrate_database(self.database_manager, migrations=())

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

    def test_stage_one_creates_constrained_empty_facilities_table(self):
        self._initialize_base_schema()
        migrate_database(self.database_manager)

        with self.database_manager.connection() as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM facilities"
                ).fetchone()[0],
                0,
            )
            columns = tuple(
                row["name"]
                for row in connection.execute(
                    'PRAGMA table_info("facilities")'
                )
            )
            self.assertEqual(
                columns,
                (
                    "facility_id",
                    "facility_code",
                    "facility_name",
                    "district",
                    "region",
                    "timezone",
                    "is_active",
                    "created_at",
                ),
            )
            connection.execute(
                """
                INSERT INTO facilities (
                    facility_id, facility_code, facility_name, district,
                    region, timezone, created_at
                )
                VALUES (
                    'facility-1', 'FAC-001', 'Fictional Facility',
                    NULL, NULL, 'Africa/Kampala', '2026-01-01T00:00:00Z'
                )
                """
            )
            self.assertEqual(
                connection.execute(
                    """
                    SELECT is_active FROM facilities
                    WHERE facility_id = 'facility-1'
                    """
                ).fetchone()[0],
                1,
            )

            invalid_facilities = (
                ("", "FAC-002", "Fictional Facility", "Africa/Kampala",
                 "2026-01-01T00:00:00Z", 1),
                ("facility-2", " ", "Fictional Facility", "Africa/Kampala",
                 "2026-01-01T00:00:00Z", 1),
                ("facility-3", "FAC-003", " ", "Africa/Kampala",
                 "2026-01-01T00:00:00Z", 1),
                ("facility-4", "FAC-004", "Fictional Facility", " ",
                 "2026-01-01T00:00:00Z", 1),
                ("facility-5", "FAC-005", "Fictional Facility",
                 "Africa/Kampala", " ", 1),
                ("facility-6", "FAC-006", "Fictional Facility",
                 "Africa/Kampala", "2026-01-01T00:00:00Z", 2),
            )
            for (
                facility_id,
                facility_code,
                facility_name,
                timezone,
                created_at,
                is_active,
            ) in invalid_facilities:
                with self.subTest(facility_id=facility_id):
                    with self.assertRaises(sqlite3.IntegrityError):
                        connection.execute(
                            """
                            INSERT INTO facilities (
                                facility_id, facility_code, facility_name,
                                timezone, created_at, is_active
                            )
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                facility_id,
                                facility_code,
                                facility_name,
                                timezone,
                                created_at,
                                is_active,
                            ),
                        )

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO facilities (
                        facility_id, facility_code, facility_name, timezone,
                        created_at
                    )
                    VALUES (
                        'facility-duplicate', 'FAC-001',
                        'Another Fictional Facility', 'Africa/Kampala',
                        '2026-01-02T00:00:00Z'
                    )
                    """
                )

    def test_data_origin_accepts_only_allowed_values_and_defaults_unclassified(
        self,
    ):
        self._initialize_base_schema()
        migrate_database(self.database_manager)

        with self.database_manager.connection() as connection:
            for index, data_origin in enumerate(
                ("synthetic_demo", "operational", "unclassified")
            ):
                connection.execute(
                    """
                    INSERT INTO women (
                        person_id, full_name, date_of_birth, contact_number,
                        data_origin
                    )
                    VALUES (?, 'Fictional Example', '1990-05-14', ?, ?)
                    """,
                    (
                        f"origin-{index}",
                        f"070000000{index}",
                        data_origin,
                    ),
                )
            connection.execute(
                """
                INSERT INTO women (
                    person_id, full_name, date_of_birth, contact_number
                )
                VALUES (
                    'origin-default', 'Fictional Example', '1990-05-14',
                    '0700000004'
                )
                """
            )
            self.assertEqual(
                connection.execute(
                    """
                    SELECT data_origin FROM women
                    WHERE person_id = 'origin-default'
                    """
                ).fetchone()[0],
                "unclassified",
            )

            for index, invalid_origin in enumerate(
                ("", "unknown", "SYNTHETIC_DEMO", None)
            ):
                with self.subTest(data_origin=invalid_origin):
                    with self.assertRaises(sqlite3.IntegrityError):
                        connection.execute(
                            """
                            INSERT INTO women (
                                person_id, full_name, date_of_birth,
                                contact_number, data_origin
                            )
                            VALUES (
                                ?, 'Fictional Example', '1990-05-14',
                                '0700000010', ?
                            )
                            """,
                            (f"invalid-origin-{index}", invalid_origin),
                        )

    def test_migration_conservatively_classifies_and_preserves_records(self):
        self._initialize_base_schema()
        self._insert_classification_fixtures()
        with self.database_manager.connection() as connection:
            records_before = self._snapshot_base_records(connection)

        resulting_version = migrate_database(self.database_manager)

        self.assertEqual(resulting_version, 1)
        with self.database_manager.connection() as connection:
            records_after = self._snapshot_base_records(connection)
            self.assertEqual(records_after, records_before)
            self.assertEqual(
                dict(
                    connection.execute(
                        """
                        SELECT person_id, data_origin
                        FROM women
                        ORDER BY person_id
                        """
                    ).fetchall()
                ),
                {
                    "DEMO-WOMAN-001": "synthetic_demo",
                    "DEMO-WOMAN-003": "unclassified",
                    "woman-unmarked": "unclassified",
                },
            )
            self.assertEqual(
                connection.execute("PRAGMA foreign_key_check").fetchall(),
                [],
            )
            self.assertNotIn(
                "facility_id",
                tuple(
                    row["name"]
                    for row in connection.execute(
                        'PRAGMA table_info("women")'
                    )
                ),
            )

    def test_incomplete_demo_relationships_remain_unclassified(self):
        self._initialize_base_schema()
        with self.database_manager.connection() as connection:
            self._insert_person_with_records(
                connection,
                "DEMO-WOMAN-010",
                "UG-TEST-0700-TEST-010",
                "DEMO-ASSESSMENT-010",
                ("DEMO-INV-010",),
                "DEMO-APPT-010",
            )
            connection.execute(
                """
                INSERT INTO appointments (
                    appointment_id, person_id, assessment_id, purpose, status
                )
                VALUES (
                    'DEMO-APPT-011', 'DEMO-WOMAN-010',
                    'DEMO-ASSESSMENT-010', 'Fictional extra appointment',
                    'scheduled'
                )
                """
            )

        migrate_database(self.database_manager)

        with self.database_manager.connection() as connection:
            origin = connection.execute(
                """
                SELECT data_origin FROM women
                WHERE person_id = 'DEMO-WOMAN-010'
                """
            ).fetchone()[0]
        self.assertEqual(origin, "unclassified")

    def test_malformed_demo_suffixes_remain_unclassified(self):
        self._initialize_base_schema()
        malformed_records = (
            (
                "DEMO-WOMAN-01",
                "UG-TEST-0700-TEST-011",
                "DEMO-ASSESSMENT-011",
                ("DEMO-INV-011", "DEMO-INV-012"),
                "DEMO-APPT-011",
            ),
            (
                "DEMO-WOMAN-012",
                "UG-TEST-0700-TEST-12A",
                "DEMO-ASSESSMENT-012",
                ("DEMO-INV-013", "DEMO-INV-014"),
                "DEMO-APPT-012",
            ),
            (
                "DEMO-WOMAN-013",
                "UG-TEST-0700-TEST-013",
                "DEMO-ASSESSMENT-13",
                ("DEMO-INV-015", "DEMO-INV-016"),
                "DEMO-APPT-013",
            ),
            (
                "DEMO-WOMAN-014",
                "UG-TEST-0700-TEST-014",
                "DEMO-ASSESSMENT-014",
                ("DEMO-INV-01X", "DEMO-INV-018"),
                "DEMO-APPT-014",
            ),
            (
                "DEMO-WOMAN-015",
                "UG-TEST-0700-TEST-015",
                "DEMO-ASSESSMENT-015",
                ("DEMO-INV-019", "DEMO-INV-020"),
                "DEMO-APPT-15",
            ),
        )
        with self.database_manager.connection() as connection:
            for record in malformed_records:
                self._insert_person_with_records(connection, *record)
            self._insert_person_with_records(
                connection,
                "DEMO-WOMAN-016",
                "UG-TEST-0700-TEST-999",
                "DEMO-ASSESSMENT-016",
                ("DEMO-INV-021", "DEMO-INV-022"),
                "DEMO-APPT-016",
            )

        migrate_database(self.database_manager)

        with self.database_manager.connection() as connection:
            origins = dict(
                connection.execute(
                    "SELECT person_id, data_origin FROM women"
                ).fetchall()
            )
        for record in malformed_records:
            with self.subTest(person_id=record[0]):
                self.assertEqual(origins[record[0]], "unclassified")
        self.assertEqual(origins["DEMO-WOMAN-016"], "synthetic_demo")

    def test_migration_is_not_applied_twice(self):
        self._initialize_base_schema()
        self._insert_classification_fixtures()

        first_version = migrate_database(self.database_manager)
        with self.database_manager.connection() as connection:
            records_after_first_run = self._snapshot_base_records(connection)
            origins_after_first_run = tuple(
                tuple(row)
                for row in connection.execute(
                    "SELECT person_id, data_origin FROM women ORDER BY person_id"
                )
            )

        second_version = migrate_database(self.database_manager)

        with self.database_manager.connection() as connection:
            self.assertEqual(
                self._snapshot_base_records(connection),
                records_after_first_run,
            )
            self.assertEqual(
                tuple(
                    tuple(row)
                    for row in connection.execute(
                        """
                        SELECT person_id, data_origin
                        FROM women ORDER BY person_id
                        """
                    )
                ),
                origins_after_first_run,
            )
        self.assertEqual(first_version, 1)
        self.assertEqual(second_version, 1)
        self.assertEqual(self.database_manager.get_schema_version(), 1)

    def test_stage_one_verification_failure_rolls_back_schema_and_data(self):
        self._initialize_base_schema()
        self._insert_classification_fixtures()
        with self.database_manager.connection() as connection:
            records_before = self._snapshot_base_records(connection)

        stage_one = MIGRATIONS[0]

        def fail_verification(connection):
            raise AssertionError("intentional verification failure")

        failing_migration = Migration(
            version=stage_one.version,
            name=stage_one.name,
            apply=stage_one.apply,
            verify=fail_verification,
        )
        with self.assertRaisesRegex(MigrationError, "rolled back"):
            migrate_database(
                self.database_manager,
                migrations=(failing_migration,),
            )

        self.assertEqual(self.database_manager.get_schema_version(), 0)
        with self.database_manager.connection() as connection:
            self.assertEqual(
                self._snapshot_base_records(connection),
                records_before,
            )
            tables = {
                row["name"]
                for row in connection.execute(
                    """
                    SELECT name FROM sqlite_master
                    WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                    """
                )
            }
            self.assertNotIn("facilities", tables)
            women_columns = {
                row["name"]
                for row in connection.execute(
                    'PRAGMA table_info("women")'
                )
            }
            self.assertNotIn("data_origin", women_columns)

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
