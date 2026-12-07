"""Generate a small, clearly fictional dataset for local demonstrations."""

from datetime import date, timedelta

from models.woman import Woman
from services.database import DatabaseManager


DEMO_WOMAN_COUNT = 100
DEMO_ID_PREFIX = "DEMO-WOMAN-"
TEST_CONTACT_PREFIX = "UG-TEST-0700-TEST-"

_GIVEN_NAMES = (
    "Aisha",
    "Annet",
    "Atim",
    "Brenda",
    "Esther",
    "Grace",
    "Immaculate",
    "Joan",
    "Miriam",
    "Sarah",
)

_FAMILY_NAMES = (
    "Akello",
    "Alupo",
    "Amony",
    "Atwine",
    "Kagoya",
    "Kiconco",
    "Kyomuhendo",
    "Namara",
    "Nansubuga",
    "Nanyonga",
)


def _subtract_years(value: date, years: int) -> date:
    """Subtract calendar years, using February 28 when needed for leap day."""
    try:
        return value.replace(year=value.year - years)
    except ValueError:
        return value.replace(year=value.year - years, day=28)


def generate_demo_women(database_manager: DatabaseManager) -> int:
    """Insert up to 100 fictional women into the existing women table.

    The operation is idempotent: existing records created by this generator
    count toward the 100-record target, while any occupied ID is skipped.
    All inserts are made in one DatabaseManager transaction.

    Contact values intentionally contain ``UG-TEST`` and are not dialable
    phone numbers. They are demonstration labels, not personal contact data.

    Raises:
        FileNotFoundError: If the configured database file does not exist.
        TypeError: If database_manager is not a DatabaseManager.
        sqlite3.Error: If the existing database cannot be read or written.
    """
    if not isinstance(database_manager, DatabaseManager):
        raise TypeError("database_manager must be a DatabaseManager.")

    if not database_manager.database_path.is_file():
        raise FileNotFoundError(
            "The existing database file was not found at "
            f"'{database_manager.database_path}'. Initialize the application "
            "database before generating demo records."
        )

    with database_manager.connection() as connection:
        existing_rows = connection.execute(
            "SELECT person_id, contact_number FROM women"
        ).fetchall()
        existing_ids = {row["person_id"] for row in existing_rows}
        already_generated = sum(
            row["person_id"].startswith(DEMO_ID_PREFIX)
            and row["contact_number"].startswith(TEST_CONTACT_PREFIX)
            for row in existing_rows
        )
        remaining_count = max(0, DEMO_WOMAN_COUNT - already_generated)
        if remaining_count == 0:
            return 0

        today = date.today()
        oldest_birth_date = date(today.year - 49, 1, 1)
        latest_birth_date = _subtract_years(today, 18)
        birth_date_span = (latest_birth_date - oldest_birth_date).days

        records = []
        next_id_number = 1
        while len(records) < remaining_count:
            person_id = f"{DEMO_ID_PREFIX}{next_id_number:03d}"
            next_id_number += 1
            if person_id in existing_ids:
                continue

            index = already_generated + len(records)
            given_name = _GIVEN_NAMES[index // len(_FAMILY_NAMES)]
            family_name = _FAMILY_NAMES[index % len(_FAMILY_NAMES)]
            birth_date_offset = (
                index * birth_date_span // (DEMO_WOMAN_COUNT - 1)
            )
            contact_number = f"{TEST_CONTACT_PREFIX}{index + 1:03d}"
            woman = Woman(
                person_id=person_id,
                full_name=f"{given_name} {family_name}",
                date_of_birth=oldest_birth_date
                + timedelta(days=birth_date_offset),
                contact_number=contact_number,
            )
            records.append(
                (
                    woman.person_id,
                    woman.full_name,
                    woman.date_of_birth.isoformat(),
                    woman.contact_number,
                )
            )
            existing_ids.add(person_id)

        connection.executemany(
            """
            INSERT INTO women (
                person_id, full_name, date_of_birth, contact_number
            )
            VALUES (?, ?, ?, ?)
            """,
            records,
        )

    return len(records)


def main() -> None:
    """Run the generator only when explicitly invoked as a module."""
    inserted_count = generate_demo_women(DatabaseManager())
    if inserted_count:
        print(f"Inserted {inserted_count} fictional demo women.")
    else:
        print("No women inserted; the 100-record demo dataset already exists.")


if __name__ == "__main__":
    main()
