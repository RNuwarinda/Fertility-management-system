"""Generate fictional, non-recommendatory investigation demo records."""

from datetime import date, timedelta

from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman
from services.database import DatabaseManager
from services.demo_assessment_generator import DEMO_ASSESSMENT_ID_PREFIX
from services.demo_data_generator import (
    DEMO_ID_PREFIX,
    DEMO_WOMAN_COUNT,
    TEST_CONTACT_PREFIX,
)


DEMO_INVESTIGATION_COUNT = 200
INVESTIGATIONS_PER_ASSESSMENT = 2
DEMO_INVESTIGATION_ID_PREFIX = "DEMO-INV-"
_MAX_INVESTIGATION_AGE_DAYS = 5 * 365

_INVESTIGATION_NAMES = (
    "Fictional demo: fertility hormone panel",
    "Fictional demo: pelvic ultrasound",
    "Fictional demo: semen analysis",
    "Fictional demo: tubal patency imaging",
    "Fictional demo: thyroid function test",
    "Fictional demo: prolactin test",
    "Fictional demo: ovarian reserve marker test",
    "Fictional demo: cycle-day hormone panel",
    "Fictional demo: uterine cavity imaging",
    "Fictional demo: general laboratory investigation",
)

_RESULT_TEXTS = (
    "Fictional demo result entry recorded for workflow display; "
    "no clinical measurements or interpretation.",
    "Fictional administrative result text entered for demonstration only; "
    "no clinical interpretation.",
)

_STATUS_AND_RESULT_PLAN = (
    ("completed", _RESULT_TEXTS[0]),
    ("completed", ""),
    ("requested", ""),
    ("pending", ""),
    ("cancelled", ""),
    ("completed", _RESULT_TEXTS[1]),
    ("requested", ""),
    ("pending", ""),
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


def generate_demo_investigations(database_manager: DatabaseManager) -> int:
    """Ensure each demo assessment has exactly two linked investigations.

    The function identifies the 100 demo women by the markers used by the
    demo-woman generator, then requires exactly one prefixed demo assessment
    for each woman. Existing investigations linked to those assessments count
    toward the two-per-assessment target and are never changed.

    All missing investigations are model-validated before one parameterized
    batch insert inside a DatabaseManager transaction. If the demo records are
    inconsistent or any check fails, no new investigations are committed.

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
            "database before generating demo investigations."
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
                f"{len(demo_women)}. No investigations were inserted."
            )

        demo_women_by_id = {
            woman.person_id: woman for woman in demo_women
        }
        assessments_by_woman: dict[str, list[FertilityAssessment]] = {
            person_id: [] for person_id in demo_women_by_id
        }
        assessments_by_id = {}
        assessment_rows = connection.execute(
            """
            SELECT assessment_id, person_id, assessment_date, status, notes
            FROM assessments
            ORDER BY assessment_id
            """
        ).fetchall()
        for row in assessment_rows:
            woman = demo_women_by_id.get(row["person_id"])
            if woman is None:
                continue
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
                    f"Assessment '{row['assessment_id']}' for demo woman "
                    f"'{woman.person_id}' is invalid: {error}"
                ) from error
            assessments_by_woman[woman.person_id].append(assessment)
            if assessment.assessment_id.startswith(
                DEMO_ASSESSMENT_ID_PREFIX
            ):
                assessments_by_id[assessment.assessment_id] = assessment

        inconsistent_women = []
        for woman in demo_women:
            woman_assessments = assessments_by_woman[woman.person_id]
            if (
                len(woman_assessments) != 1
                or not woman_assessments[0].assessment_id.startswith(
                    DEMO_ASSESSMENT_ID_PREFIX
                )
            ):
                inconsistent_women.append(woman.person_id)
        if inconsistent_women or len(assessments_by_id) != DEMO_WOMAN_COUNT:
            raise ValueError(
                "Expected exactly one valid demo assessment for each of the "
                f"{DEMO_WOMAN_COUNT} demo women. No investigations were "
                "inserted."
            )

        investigations_by_assessment: dict[str, list[Investigation]] = {
            assessment_id: [] for assessment_id in assessments_by_id
        }
        existing_investigation_ids = set()
        investigation_rows = connection.execute(
            """
            SELECT
                investigation_id,
                assessment_id,
                investigation_name,
                investigation_date,
                status,
                result
            FROM investigations
            ORDER BY investigation_id
            """
        ).fetchall()
        for row in investigation_rows:
            existing_investigation_ids.add(row["investigation_id"])
            assessment = assessments_by_id.get(row["assessment_id"])
            if assessment is None:
                continue
            if (
                len(investigations_by_assessment[assessment.assessment_id])
                >= INVESTIGATIONS_PER_ASSESSMENT
            ):
                raise ValueError(
                    f"Demo assessment '{assessment.assessment_id}' already "
                    "has more than two investigations. No investigations "
                    "were inserted."
                )
            investigation_date = (
                _parse_iso_date(
                    row["investigation_date"],
                    "Investigation date",
                    row["investigation_id"],
                )
                if row["investigation_date"] is not None
                else None
            )
            try:
                investigation = Investigation(
                    investigation_id=row["investigation_id"],
                    assessment=assessment,
                    investigation_name=row["investigation_name"],
                    investigation_date=investigation_date,
                    status=row["status"],
                    result=row["result"],
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Existing investigation '{row['investigation_id']}' "
                    f"for demo assessment '{assessment.assessment_id}' is "
                    f"invalid: {error}"
                ) from error
            investigations_by_assessment[assessment.assessment_id].append(
                investigation
            )

        missing_slots = []
        for assessment_index, assessment in enumerate(
            assessments_by_id.values()
        ):
            existing_count = len(
                investigations_by_assessment[assessment.assessment_id]
            )
            for slot in range(
                existing_count, INVESTIGATIONS_PER_ASSESSMENT
            ):
                missing_slots.append((assessment_index, slot, assessment))

        records = []
        next_investigation_id = 1
        today = date.today()
        for new_index, (assessment_index, slot, assessment) in enumerate(
            missing_slots
        ):
            while True:
                investigation_id = (
                    f"{DEMO_INVESTIGATION_ID_PREFIX}"
                    f"{next_investigation_id:03d}"
                )
                next_investigation_id += 1
                if investigation_id not in existing_investigation_ids:
                    existing_investigation_ids.add(investigation_id)
                    break

            status, result = _STATUS_AND_RESULT_PLAN[
                new_index % len(_STATUS_AND_RESULT_PLAN)
            ]
            dataset_position = (
                assessment_index * INVESTIGATIONS_PER_ASSESSMENT + slot
            )
            investigation_date = None
            if dataset_position % 10 != 9:
                days_ago = 1 + (
                    dataset_position
                    * (_MAX_INVESTIGATION_AGE_DAYS - 1)
                    // (DEMO_INVESTIGATION_COUNT - 1)
                )
                investigation_date = today - timedelta(days=days_ago)

            investigation = Investigation(
                investigation_id=investigation_id,
                assessment=assessment,
                investigation_name=_INVESTIGATION_NAMES[
                    dataset_position % len(_INVESTIGATION_NAMES)
                ],
                investigation_date=investigation_date,
                status=status,
                result=result,
            )
            records.append(
                (
                    investigation.investigation_id,
                    investigation.assessment.assessment_id,
                    investigation.investigation_name,
                    (
                        investigation.investigation_date.isoformat()
                        if investigation.investigation_date is not None
                        else None
                    ),
                    investigation.status,
                    investigation.result,
                )
            )

        if not records:
            return 0

        connection.executemany(
            """
            INSERT INTO investigations (
                investigation_id,
                assessment_id,
                investigation_name,
                investigation_date,
                status,
                result
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            records,
        )

        assessment_ids = list(assessments_by_id)
        placeholders = ", ".join("?" for _ in assessment_ids)
        investigation_counts = connection.execute(
            f"""
            SELECT assessment_id, COUNT(*) AS investigation_count
            FROM investigations
            WHERE assessment_id IN ({placeholders})
            GROUP BY assessment_id
            """,
            assessment_ids,
        ).fetchall()
        counts_by_assessment_id = {
            row["assessment_id"]: row["investigation_count"]
            for row in investigation_counts
        }
        inconsistent_assessment_ids = [
            assessment_id
            for assessment_id in assessment_ids
            if counts_by_assessment_id.get(assessment_id, 0)
            != INVESTIGATIONS_PER_ASSESSMENT
        ]
        if inconsistent_assessment_ids:
            raise ValueError(
                "Could not ensure exactly two investigations for every demo "
                "assessment. No investigations were committed."
            )

    return len(records)


def main() -> None:
    """Run the generator only when explicitly invoked as a module."""
    inserted_count = generate_demo_investigations(DatabaseManager())
    if inserted_count:
        print(
            f"Inserted {inserted_count} demo investigations; each demo "
            "assessment now has exactly two."
        )
    else:
        print(
            "No investigations inserted; each of the 100 demo assessments "
            "already has exactly two."
        )


if __name__ == "__main__":
    main()
