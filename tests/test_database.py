import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.database import DatabaseManager


class TestDatabaseManager(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.database_path = Path(self.temporary_directory.name) / "test.db"
        self.database_manager = DatabaseManager(self.database_path)

    def _initialize_database(self):
        self.database_manager.initialize_database()

    def _insert_woman(
        self,
        connection,
        person_id="woman-1",
        full_name="Fictional Example",
        date_of_birth="1990-05-14",
        contact_number="0700000000",
    ):
        connection.execute(
            """
            INSERT INTO women (
                person_id, full_name, date_of_birth, contact_number
            )
            VALUES (?, ?, ?, ?)
            """,
            (person_id, full_name, date_of_birth, contact_number),
        )

    def _insert_assessment(
        self,
        connection,
        assessment_id="assessment-1",
        person_id="woman-1",
        assessment_date="2026-01-15",
        status="open",
    ):
        connection.execute(
            """
            INSERT INTO assessments (
                assessment_id, person_id, assessment_date, status
            )
            VALUES (?, ?, ?, ?)
            """,
            (assessment_id, person_id, assessment_date, status),
        )

    def _insert_investigation(
        self,
        connection,
        investigation_id="investigation-1",
        assessment_id="assessment-1",
        investigation_name="Fictional laboratory test",
        investigation_date="2026-01-16",
        status="requested",
    ):
        connection.execute(
            """
            INSERT INTO investigations (
                investigation_id,
                assessment_id,
                investigation_name,
                investigation_date,
                status
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                investigation_id,
                assessment_id,
                investigation_name,
                investigation_date,
                status,
            ),
        )

    def _insert_appointment(
        self,
        connection,
        appointment_id="appointment-1",
        person_id="woman-1",
        assessment_id=None,
        purpose="Fictional consultation",
        appointment_date="2026-01-17",
        status="scheduled",
    ):
        connection.execute(
            """
            INSERT INTO appointments (
                appointment_id,
                person_id,
                assessment_id,
                purpose,
                appointment_date,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                appointment_id,
                person_id,
                assessment_id,
                purpose,
                appointment_date,
                status,
            ),
        )

    def _seed_target_record(self, connection, table, suffix):
        person_id = f"woman-{suffix}"
        assessment_id = f"assessment-{suffix}"

        if table == "women":
            self._insert_woman(connection, person_id=person_id)
            return "person_id", person_id

        self._insert_woman(connection, person_id=person_id)

        if table == "assessments":
            self._insert_assessment(
                connection,
                assessment_id=assessment_id,
                person_id=person_id,
            )
            return "assessment_id", assessment_id

        if table == "investigations":
            self._insert_assessment(
                connection,
                assessment_id=assessment_id,
                person_id=person_id,
            )
            investigation_id = f"investigation-{suffix}"
            self._insert_investigation(
                connection,
                investigation_id=investigation_id,
                assessment_id=assessment_id,
            )
            return "investigation_id", investigation_id

        if table == "appointments":
            appointment_id = f"appointment-{suffix}"
            self._insert_appointment(
                connection,
                appointment_id=appointment_id,
                person_id=person_id,
            )
            return "appointment_id", appointment_id

        raise AssertionError(f"Unexpected table name: {table}")

    def test_initialize_database_creates_all_four_tables(self):
        self._initialize_database()

        with self.database_manager.connection() as connection:
            table_names = {
                row["name"]
                for row in connection.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    """
                )
            }

        self.assertTrue(
            {"women", "assessments", "investigations", "appointments"}
            .issubset(table_names)
        )

    def test_foreign_key_enforcement_is_enabled_on_each_connection(self):
        self._initialize_database()

        for _ in range(2):
            connection = self.database_manager.get_connection()
            try:
                enabled = connection.execute(
                    "PRAGMA foreign_keys"
                ).fetchone()[0]
                self.assertEqual(enabled, 1)
            finally:
                self.database_manager.close_connection(connection)

    def test_valid_records_can_be_inserted_into_all_tables(self):
        self._initialize_database()

        with self.database_manager.connection() as connection:
            self._insert_woman(connection)
            self._insert_assessment(connection)
            self._insert_investigation(
                connection,
                status="completed",
            )
            self._insert_appointment(
                connection,
                assessment_id="assessment-1",
            )

            for table in (
                "women",
                "assessments",
                "investigations",
                "appointments",
            ):
                with self.subTest(table=table):
                    count = connection.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    ).fetchone()[0]
                    self.assertEqual(count, 1)

    def test_whitespace_only_required_text_values_are_rejected(self):
        self._initialize_database()
        required_fields = (
            ("women", "person_id"),
            ("women", "full_name"),
            ("women", "contact_number"),
            ("assessments", "assessment_id"),
            ("assessments", "status"),
            ("investigations", "investigation_id"),
            ("investigations", "investigation_name"),
            ("investigations", "status"),
            ("appointments", "appointment_id"),
            ("appointments", "purpose"),
            ("appointments", "status"),
        )
        whitespace_values = (" ", "\t", "\n", "\r", " \t\n\r ")
        case_number = 0

        for table, field in required_fields:
            for whitespace in whitespace_values:
                case_number += 1
                with self.subTest(table=table, field=field, value=repr(whitespace)):
                    with self.assertRaises(sqlite3.IntegrityError):
                        with self.database_manager.connection() as connection:
                            primary_key, record_id = self._seed_target_record(
                                connection, table, case_number
                            )
                            connection.execute(
                                f"UPDATE {table} SET {field} = ? "
                                f"WHERE {primary_key} = ?",
                                (whitespace, record_id),
                            )

    def test_valid_iso_dates_are_accepted_in_all_date_columns(self):
        self._initialize_database()
        date_columns = (
            ("women", "date_of_birth"),
            ("assessments", "assessment_date"),
            ("investigations", "investigation_date"),
            ("appointments", "appointment_date"),
        )
        valid_dates = ("2000-02-29", "2026-12-06")
        case_number = 0

        for table, field in date_columns:
            for value in valid_dates:
                case_number += 1
                with self.subTest(table=table, field=field, value=value):
                    with self.database_manager.connection() as connection:
                        primary_key, record_id = self._seed_target_record(
                            connection, table, f"valid-date-{case_number}"
                        )
                        connection.execute(
                            f"UPDATE {table} SET {field} = ? "
                            f"WHERE {primary_key} = ?",
                            (value, record_id),
                        )
                        stored_value = connection.execute(
                            f"SELECT {field} FROM {table} "
                            f"WHERE {primary_key} = ?",
                            (record_id,),
                        ).fetchone()[0]

                    self.assertEqual(stored_value, value)

    def test_invalid_or_misformatted_dates_are_rejected(self):
        self._initialize_database()
        date_columns = (
            ("women", "date_of_birth"),
            ("assessments", "assessment_date"),
            ("investigations", "investigation_date"),
            ("appointments", "appointment_date"),
        )
        invalid_dates = (
            "2026-02-30",
            "2026-02-29",
            "2026-2-03",
            "03-02-2026",
            "2026/02/03",
            "",
        )
        case_number = 0

        for table, field in date_columns:
            for value in invalid_dates:
                case_number += 1
                with self.subTest(table=table, field=field, value=value):
                    with self.assertRaises(sqlite3.IntegrityError):
                        with self.database_manager.connection() as connection:
                            primary_key, record_id = self._seed_target_record(
                                connection, table, f"invalid-date-{case_number}"
                            )
                            connection.execute(
                                f"UPDATE {table} SET {field} = ? "
                                f"WHERE {primary_key} = ?",
                                (value, record_id),
                            )

    def test_null_is_allowed_for_optional_dates(self):
        self._initialize_database()

        with self.database_manager.connection() as connection:
            _, investigation_id = self._seed_target_record(
                connection, "investigations", "nullable-investigation"
            )
            _, appointment_id = self._seed_target_record(
                connection, "appointments", "nullable-appointment"
            )
            connection.execute(
                """
                UPDATE investigations
                SET investigation_date = NULL
                WHERE investigation_id = ?
                """,
                (investigation_id,),
            )
            connection.execute(
                """
                UPDATE appointments
                SET appointment_date = NULL
                WHERE appointment_id = ?
                """,
                (appointment_id,),
            )

            investigation_date = connection.execute(
                """
                SELECT investigation_date
                FROM investigations
                WHERE investigation_id = ?
                """,
                (investigation_id,),
            ).fetchone()[0]
            appointment_date = connection.execute(
                """
                SELECT appointment_date
                FROM appointments
                WHERE appointment_id = ?
                """,
                (appointment_id,),
            ).fetchone()[0]

        self.assertIsNone(investigation_date)
        self.assertIsNone(appointment_date)

    def test_invalid_status_values_are_rejected_for_each_applicable_table(self):
        self._initialize_database()
        status_tables = ("assessments", "investigations", "appointments")
        invalid_values = ("unknown", "", "COMPLETED")
        case_number = 0

        for table in status_tables:
            for value in invalid_values:
                case_number += 1
                with self.subTest(table=table, status=value):
                    with self.assertRaises(sqlite3.IntegrityError):
                        with self.database_manager.connection() as connection:
                            primary_key, record_id = self._seed_target_record(
                                connection, table, f"invalid-status-{case_number}"
                            )
                            connection.execute(
                                f"UPDATE {table} SET status = ? "
                                f"WHERE {primary_key} = ?",
                                (value, record_id),
                            )

    def test_appointment_rejects_a_nonexistent_woman(self):
        self._initialize_database()

        with self.assertRaises(sqlite3.IntegrityError):
            with self.database_manager.connection() as connection:
                self._insert_appointment(
                    connection,
                    person_id="missing-woman",
                )

    def test_appointment_rejects_an_assessment_for_another_woman(self):
        self._initialize_database()

        with self.assertRaises(sqlite3.IntegrityError):
            with self.database_manager.connection() as connection:
                self._insert_woman(connection, person_id="woman-one")
                self._insert_woman(connection, person_id="woman-two")
                self._insert_assessment(
                    connection,
                    assessment_id="assessment-one",
                    person_id="woman-one",
                )
                self._insert_appointment(
                    connection,
                    appointment_id="appointment-two",
                    person_id="woman-two",
                    assessment_id="assessment-one",
                )

    def test_connection_context_manager_commits_successful_work(self):
        self._initialize_database()

        with self.database_manager.connection() as connection:
            self._insert_woman(connection)

        with self.database_manager.connection() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM women WHERE person_id = ?",
                ("woman-1",),
            ).fetchone()[0]

        self.assertEqual(count, 1)

    def test_connection_context_manager_rolls_back_on_exception(self):
        self._initialize_database()

        with self.assertRaisesRegex(RuntimeError, "force rollback"):
            with self.database_manager.connection() as connection:
                self._insert_woman(connection)
                raise RuntimeError("force rollback")

        with self.database_manager.connection() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM women WHERE person_id = ?",
                ("woman-1",),
            ).fetchone()[0]

        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
