from datetime import date, datetime


class Person:
    """Store a person's basic identity and contact information.

    Text fields are stripped of surrounding whitespace. The date of birth
    must be a ``datetime.date`` and cannot be in the future.
    """

    def __init__(
        self,
        person_id: str,
        full_name: str,
        date_of_birth: date,
        contact_number: str,
    ) -> None:
        """Create a person after validating each supplied value.

        Raises:
            TypeError: If a value is not supplied using its required type.
            ValueError: If a text field is blank or the birth date is in
                the future.
        """
        if not isinstance(person_id, str):
            raise TypeError("Person ID must be a string.")
        person_id = person_id.strip()
        if not person_id:
            raise ValueError("Person ID cannot be blank.")

        if not isinstance(full_name, str):
            raise TypeError("Full name must be a string.")
        full_name = full_name.strip()
        if not full_name:
            raise ValueError("Full name cannot be blank.")

        if isinstance(date_of_birth, datetime) or not isinstance(
            date_of_birth, date
        ):
            raise TypeError("Date of birth must be a datetime.date value.")
        if date_of_birth > date.today():
            raise ValueError("Date of birth cannot be in the future.")

        if not isinstance(contact_number, str):
            raise TypeError("Contact number must be a string.")
        contact_number = contact_number.strip()
        if not contact_number:
            raise ValueError("Contact number cannot be blank.")

        self.__person_id = person_id
        self.__full_name = full_name
        self.__date_of_birth = date_of_birth
        self.__contact_number = contact_number

    @property
    def person_id(self) -> str:
        """Return this person's identifier."""
        return self.__person_id

    @property
    def full_name(self) -> str:
        """Return this person's full name."""
        return self.__full_name

    @property
    def date_of_birth(self) -> date:
        """Return this person's date of birth."""
        return self.__date_of_birth

    @property
    def contact_number(self) -> str:
        """Return this person's contact number as text."""
        return self.__contact_number