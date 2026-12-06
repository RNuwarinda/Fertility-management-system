from datetime import date

from models.person import Person


class Woman(Person):
    """Represent a woman using the identity and contact data of a Person."""

    def __init__(
        self,
        person_id: str,
        full_name: str,
        date_of_birth: date,
        contact_number: str,
    ) -> None:
        """Create a woman and validate shared fields through Person."""
        super().__init__(person_id, full_name, date_of_birth, contact_number)
