"""Generate fictional appointment records for the demo dataset."""

from datetime import date, timedelta

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.woman import Woman
from services.database import DatabaseManager
from services.demo_assessment_generator import (
    DEMO_ASSESSMENT_ID_PREFIX,
)
from services.demo_data_generator import (
    DEMO_ID_PREFIX,
    DEMO_WOMAN_COUNT,
    TEST_CONTACT_PREFIX,
)


DEMO_APPOINTMENT_COUNT = DEMO_WOMAN_COUNT
DEMO_APPOINTMENT_ID_PREFIX = "DEMO-APPT-"

_STATUSES = (
    "scheduled",
    "confirmed",
    "completed",
    "missed",
    "rescheduled",
    "cancelled",
)

_PURPOSES = (
    "Fictional demo: assessment administration appointment",
    "Fictional demo: records coordination appointment",
    "Fictional demo: investigation scheduling appointment",
    "Fictional demo: follow-up administration appointment",
    "Fictional demo: appointment details confirmation",
    "Fictional demo: assessment documentation appointment",
)

_NOTES = (
    "Fictional administrative appointment entry for workflow demonstration.",
    "Fictional demo note: scheduling details recorded for display only.",
    "Fictional demo note: appointment status included for tracking display.",
    "Fictional demo note: no clinical findings or recommendations recorded.",
)


def _parse_iso_date(value: str, record_id: str) -> date:
    """Parse a database date and require its canonical ISO representation."""
    try:
        parsed_date = date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Appointment date for record '{record_id}' is not a valid date."
        ) from error
    if parsed_date.isoformat() != value:
        raise ValueError(
            f"Appointment date for record '{record_id}' is not in "
            "YYYY-MM-DD format."
        )
    return parsed_date


def _appointment_date(position: int, status: str, today: date) -> date | None:
    """Return a varied past, future, or unset date for a demo appointment."""
    if position % 13 == 12:
        return None
    if status in ("completed", "missed", "cancelled"):
        return today - timedelta(days=1 + position % 365)
    return today + timedelta(days=1 + position % 90)


def generate_demo_appointments(database_manager: DatabaseManager) -> int:
    """Ensure every demo assessment has one valid demo appointment.

    Demo women are identified by the markers used by the demo-woman
    generator. Each must have exactly one valid assessment with the expected
    demo assessment ID prefix. Existing valid appointments with the demo
    appointment ID prefix count toward the one-per-assessment target and are
    preserved.

    All new appointments are validated through the Appointment model and
    inserted together inside a DatabaseManager transaction. Inconsistent
    demo records or a failed verification aborts the transaction.

    Raises:
        FileNotFoundError: If the configured database file does not exist.
        TypeError: If database_manager is not a DatabaseManager.
        ValueError: If demo records are missing, malformed, or inconsistent.
    """
    if not isinstance(database_manager, DatabaseManager):
        raise TypeError("database_manager must be a DatabaseManager.")

    if not database_manager.database_path.is_file():
        raise FileNotFoundError(
            "The existing database file was not found at "
            f"'{database_manager.database_path}'. Initialize the application "
            "database before generating demo appointments."
        )

    with database_manager.connection() as connection:
        woman_rows = connection.execute(
            """
            SELECT person_id, full_name, date_of_birth, contact_number
            FROM women
            ORDER BY person_id
            """
        ).fetchall()
        demo_women = []
        for row in woman_rows:
            person_id = row["person_id"]
            contact_number = row["contact_number"]
            has_demo_id = (
                isinstance(person_id, str)
                and person_id.startswith(DEMO_ID_PREFIX)
            )
            has_demo_contact = (
                isinstance(contact_number, str)
                and contact_number.startswith(TEST_CONTACT_PREFIX)
            )
            if not has_demo_id and not has_demo_contact:
                continue
            if not has_demo_id or not has_demo_contact:
                raise ValueError(
                    "A woman has only one of the demo identity markers. "
                    "No appointments were inserted."
                )

            try:
                woman = Woman(
                    person_id=person_id,
                    full_name=row["full_name"],
                    date_of_birth=_parse_iso_date(
                        row["date_of_birth"],
                        person_id,
                    ),
                    contact_number=contact_number,
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Demo woman '{person_id}' could not be validated: "
                    f"{error}"
                ) from error
            demo_women.append(woman)

        if len(demo_women) != DEMO_WOMAN_COUNT:
            raise ValueError(
                f"Expected exactly {DEMO_WOMAN_COUNT} demo women matching "
                f"'{DEMO_ID_PREFIX}' and '{TEST_CONTACT_PREFIX}', but found "
                f"{len(demo_women)}. No appointments were inserted."
            )

        women_by_id = {woman.person_id: woman for woman in demo_women}
        assessments_by_woman: dict[str, list[FertilityAssessment]] = {
            person_id: [] for person_id in women_by_id
        }
        person_id_placeholders = ", ".join("?" for _ in women_by_id)
        assessment_rows = connection.execute(
            f"""
            SELECT assessment_id, person_id, assessment_date, status, notes
            FROM assessments
            WHERE person_id IN ({person_id_placeholders})
            ORDER BY assessment_id
            """,
            list(women_by_id),
        ).fetchall()

        for row in assessment_rows:
            woman = women_by_id[row["person_id"]]
            try:
                assessment = FertilityAssessment(
                    assessment_id=row["assessment_id"],
                    woman=woman,
                    assessment_date=_parse_iso_date(
                        row["assessment_date"],
                        row["assessment_id"],
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Assessment '{row['assessment_id']}' for demo woman "
                    f"'{woman.person_id}' is invalid: {error}"
                ) from error
            assessments_by_woman[woman.person_id].append(assessment)

        demo_assessments = []
        for woman in demo_women:
            woman_assessments = assessments_by_woman[woman.person_id]
            if (
                len(woman_assessments) != 1
                or not woman_assessments[0].assessment_id.startswith(
                    DEMO_ASSESSMENT_ID_PREFIX
                )
            ):
                raise ValueError(
                    "Expected exactly one valid demo assessment for each "
                    f"demo woman; '{woman.person_id}' is inconsistent. "
                    "No appointments were inserted."
                )
            demo_assessments.append(woman_assessments[0])

        if len(demo_assessments) != DEMO_APPOINTMENT_COUNT:
            raise ValueError(
                f"Expected exactly {DEMO_APPOINTMENT_COUNT} demo "
                "assessments. No appointments were inserted."
            )

        assessments_by_id = {
            assessment.assessment_id: assessment
            for assessment in demo_assessments
        }
        existing_appointment_ids = set()
        existing_demo_appointments: dict[str, Appointment] = {}
        appointment_rows = connection.execute(
            """
            SELECT
                appointment_id,
                person_id,
                assessment_id,
                purpose,
                appointment_date,
                status,
                notes
            FROM appointments
            ORDER BY appointment_id
            """
        ).fetchall()

        for row in appointment_rows:
            appointment_id = row["appointment_id"]
            existing_appointment_ids.add(appointment_id)
            if not appointment_id.startswith(DEMO_APPOINTMENT_ID_PREFIX):
                continue

            assessment = assessments_by_id.get(row["assessment_id"])
            if assessment is None:
                raise ValueError(
                    f"Demo appointment '{appointment_id}' is not linked to "
                    "a demo assessment. No appointments were inserted."
                )
            woman = assessment.woman
            if row["person_id"] != woman.person_id:
                raise ValueError(
                    f"Demo appointment '{appointment_id}' is linked to the "
                    "wrong woman. No appointments were inserted."
                )
            appointment_date = (
                _parse_iso_date(
                    row["appointment_date"],
                    appointment_id,
                )
                if row["appointment_date"] is not None
                else None
            )
            try:
                appointment = Appointment(
                    appointment_id=appointment_id,
                    woman=woman,
                    purpose=row["purpose"],
                    assessment=assessment,
                    appointment_date=appointment_date,
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Demo appointment '{appointment_id}' is invalid: {error}"
                ) from error

            if assessment.assessment_id in existing_demo_appointments:
                raise ValueError(
                    f"Demo assessment '{assessment.assessment_id}' already "
                    "has multiple demo appointments. No appointments were "
                    "inserted."
                )
            existing_demo_appointments[assessment.assessment_id] = appointment

        records = []
        today = date.today()
        next_appointment_number = 1

        for position, assessment in enumerate(demo_assessments):
            if assessment.assessment_id in existing_demo_appointments:
                continue

            while True:
                appointment_id = (
                    f"{DEMO_APPOINTMENT_ID_PREFIX}"
                    f"{next_appointment_number:03d}"
                )
                next_appointment_number += 1
                if appointment_id not in existing_appointment_ids:
                    existing_appointment_ids.add(appointment_id)
                    break

            status = _STATUSES[position % len(_STATUSES)]
            appointment = Appointment(
                appointment_id=appointment_id,
                woman=assessment.woman,
                purpose=_PURPOSES[position % len(_PURPOSES)],
                assessment=assessment,
                appointment_date=_appointment_date(position, status, today),
                status=status,
                notes=_NOTES[position % len(_NOTES)],
            )
            records.append(
                (
                    appointment.appointment_id,
                    appointment.woman.person_id,
                    appointment.assessment.assessment_id,
                    appointment.purpose,
                    (
                        appointment.appointment_date.isoformat()
                        if appointment.appointment_date is not None
                        else None
                    ),
                    appointment.status,
                    appointment.notes,
                )
            )

        if not records:
            return 0

        connection.executemany(
            """
            INSERT INTO appointments (
                appointment_id,
                person_id,
                assessment_id,
                purpose,
                appointment_date,
                status,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            records,
        )

        generated_rows = connection.execute(
            """
            SELECT appointment_id, person_id, assessment_id
            FROM appointments
            WHERE substr(appointment_id, 1, ?) = ?
            """,
            (len(DEMO_APPOINTMENT_ID_PREFIX), DEMO_APPOINTMENT_ID_PREFIX),
        ).fetchall()
        appointment_counts = {
            assessment.assessment_id: 0
            for assessment in demo_assessments
        }
        for row in generated_rows:
            assessment = assessments_by_id.get(row["assessment_id"])
            if (
                assessment is None
                or row["person_id"] != assessment.woman.person_id
            ):
                raise ValueError(
                    "A demo appointment is linked to a non-demo or incorrect "
                    "assessment. No appointments were committed."
                )
            appointment_counts[assessment.assessment_id] += 1

        if any(
            appointment_counts[assessment.assessment_id] != 1
            for assessment in demo_assessments
        ):
            raise ValueError(
                "Could not ensure exactly one demo appointment for every "
                "demo assessment. No appointments were committed."
            )

    return len(records)


def main() -> None:
    """Run the generator only when explicitly invoked as a module."""
    inserted_count = generate_demo_appointments(DatabaseManager())
    if inserted_count:
        print(
            f"Inserted {inserted_count} demo appointments; each demo "
            "assessment now has exactly one."
        )
    else:
        print(
            "No appointments inserted; each of the 100 demo assessments "
            "already has one."
        )


if __name__ == "__main__":
    main()
