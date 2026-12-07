"""Generate fictional workflow assessments for the demo women."""

from datetime import date, timedelta

from models.fertility_assessment import FertilityAssessment
from models.woman import Woman
from services.database import DatabaseManager
from services.demo_data_generator import (
    DEMO_ID_PREFIX,
    DEMO_WOMAN_COUNT,
    TEST_CONTACT_PREFIX,
)


DEMO_ASSESSMENT_ID_PREFIX = "DEMO-ASSESSMENT-"
_MAX_ASSESSMENT_AGE_DAYS = 5 * 365
_STATUSES = (
    "open",
    "in_progress",
    "completed",
    "follow_up_required",
    "cancelled",
)
_ADMINISTRATIVE_NOTES = (
    "Fictional demo entry: initial administrative assessment record created.",
    "Fictional demo entry: intake documentation recorded for workflow display.",
    "Fictional demo entry: assessment record opened for administrative review.",
    "Fictional demo entry: follow-up coordination noted for demonstration.",
    "Fictional demo entry: administrative consultation record created.",
    "Fictional demo entry: workflow status recorded for demonstration purposes.",
    "Fictional demo entry: assessment documentation prepared for review.",
    "Fictional demo entry: administrative details recorded; no clinical findings.",
    "Fictional demo entry: assessment timeline record created.",
    "Fictional demo entry: record prepared to demonstrate assessment tracking.",
)


def _parse_iso_date(value: str, field_name: str, record_id: str) -> date:
    """Parse a database date and require its canonical ISO representation."""
    try:
        parsed_date = date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"{field_name} for record '{record_id}' is not a valid date."
        ) from error
    if parsed_date.isoformat() != value:
        raise ValueError(
            f"{field_name} for record '{record_id}' is not in YYYY-MM-DD format."
        )
    return parsed_date


def generate_demo_assessments(database_manager: DatabaseManager) -> int:
    """Ensure each of the 100 generated demo women has exactly one assessment.

    Existing assessments linked to demo women are preserved and count toward
    the one-per-woman target. If a woman has multiple assessments, the demo
    women cannot be identified as exactly 100, or a linked record is invalid,
    the function raises before inserting any new records.

    The operation writes only to the existing assessments table, using one
    DatabaseManager transaction. It does not initialize or create a database.

    Raises:
        FileNotFoundError: If the configured database file does not exist.
        TypeError: If database_manager is not a DatabaseManager.
        ValueError: If demo records are missing, malformed, or inconsistent.
        sqlite3.Error: If the existing database cannot be read or written.
    """
    if not isinstance(database_manager, DatabaseManager):
        raise TypeError("database_manager must be a DatabaseManager.")

    if not database_manager.database_path.is_file():
        raise FileNotFoundError(
            "The existing database file was not found at "
            f"'{database_manager.database_path}'. Initialize the application "
            "database before generating demo assessments."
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
            if not (
                row["person_id"].startswith(DEMO_ID_PREFIX)
                and row["contact_number"].startswith(TEST_CONTACT_PREFIX)
            ):
                continue
            try:
                woman = Woman(
                    person_id=row["person_id"],
                    full_name=row["full_name"],
                    date_of_birth=_parse_iso_date(
                        row["date_of_birth"],
                        "Date of birth",
                        row["person_id"],
                    ),
                    contact_number=row["contact_number"],
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Demo woman '{row['person_id']}' could not be validated: "
                    f"{error}"
                ) from error
            demo_women.append(woman)

        if len(demo_women) != DEMO_WOMAN_COUNT:
            raise ValueError(
                f"Expected exactly {DEMO_WOMAN_COUNT} demo women matching "
                f"'{DEMO_ID_PREFIX}' and '{TEST_CONTACT_PREFIX}', but found "
                f"{len(demo_women)}. No assessments were inserted."
            )

        demo_women_by_id = {
            woman.person_id: woman for woman in demo_women
        }
        assessments_by_woman: dict[str, list[FertilityAssessment]] = {
            person_id: [] for person_id in demo_women_by_id
        }
        existing_assessment_ids = set()
        assessment_rows = connection.execute(
            """
            SELECT assessment_id, person_id, assessment_date, status, notes
            FROM assessments
            ORDER BY assessment_id
            """
        ).fetchall()

        for row in assessment_rows:
            existing_assessment_ids.add(row["assessment_id"])
            woman = demo_women_by_id.get(row["person_id"])
            if woman is None:
                continue
            if assessments_by_woman[woman.person_id]:
                raise ValueError(
                    f"Demo woman '{woman.person_id}' already has multiple "
                    "assessments. No assessments were inserted."
                )
            try:
                assessment = FertilityAssessment(
                    assessment_id=row["assessment_id"],
                    woman=woman,
                    assessment_date=_parse_iso_date(
                        row["assessment_date"],
                        "Assessment date",
                        row["assessment_id"],
                    ),
                    status=row["status"],
                    notes=row["notes"],
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Existing assessment '{row['assessment_id']}' for demo "
                    f"woman '{woman.person_id}' is invalid: {error}"
                ) from error
            assessments_by_woman[woman.person_id].append(assessment)

        missing_women = [
            woman
            for woman in demo_women
            if not assessments_by_woman[woman.person_id]
        ]
        if not missing_women:
            return 0

        today = date.today()
        status_counts = {
            status: sum(
                assessment.status == status
                for existing in assessments_by_woman.values()
                for assessment in existing
            )
            for status in _STATUSES
        }
        status_order = {status: index for index, status in enumerate(_STATUSES)}
        records = []
        next_assessment_id = 1
        woman_positions = {
            woman.person_id: index for index, woman in enumerate(demo_women)
        }

        for woman in missing_women:
            while True:
                assessment_id = (
                    f"{DEMO_ASSESSMENT_ID_PREFIX}{next_assessment_id:03d}"
                )
                next_assessment_id += 1
                if assessment_id not in existing_assessment_ids:
                    existing_assessment_ids.add(assessment_id)
                    break

            status = min(
                _STATUSES,
                key=lambda candidate: (
                    status_counts[candidate],
                    status_order[candidate],
                ),
            )
            status_counts[status] += 1

            position = woman_positions[woman.person_id]
            days_ago = 1 + (
                position
                * (_MAX_ASSESSMENT_AGE_DAYS - 1)
                // (DEMO_WOMAN_COUNT - 1)
            )
            assessment_date = today - timedelta(days=days_ago)
            notes = _ADMINISTRATIVE_NOTES[
                position % len(_ADMINISTRATIVE_NOTES)
            ]
            try:
                assessment = FertilityAssessment(
                    assessment_id=assessment_id,
                    woman=woman,
                    assessment_date=assessment_date,
                    status=status,
                    notes=notes,
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Generated assessment for demo woman '{woman.person_id}' "
                    f"failed model validation: {error}"
                ) from error

            records.append(
                (
                    assessment.assessment_id,
                    assessment.woman.person_id,
                    assessment.assessment_date.isoformat(),
                    assessment.status,
                    assessment.notes,
                )
            )

        connection.executemany(
            """
            INSERT INTO assessments (
                assessment_id, person_id, assessment_date, status, notes
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            records,
        )

        person_ids = list(demo_women_by_id)
        placeholders = ", ".join("?" for _ in person_ids)
        assessment_counts = connection.execute(
            f"""
            SELECT person_id, COUNT(*) AS assessment_count
            FROM assessments
            WHERE person_id IN ({placeholders})
            GROUP BY person_id
            """,
            person_ids,
        ).fetchall()
        counts_by_person_id = {
            row["person_id"]: row["assessment_count"]
            for row in assessment_counts
        }
        inconsistent_person_ids = [
            person_id
            for person_id in person_ids
            if counts_by_person_id.get(person_id, 0) != 1
        ]
        if inconsistent_person_ids:
            raise ValueError(
                "Could not ensure exactly one assessment for every demo "
                "woman. No assessments were committed."
            )

    return len(records)


def main() -> None:
    """Run the generator only when explicitly invoked as a module."""
    inserted_count = generate_demo_assessments(DatabaseManager())
    if inserted_count:
        print(
            f"Inserted {inserted_count} demo assessments; each demo woman "
            "now has exactly one."
        )
    else:
        print(
            "No assessments inserted; each of the 100 demo women already "
            "has exactly one."
        )


if __name__ == "__main__":
    main()
