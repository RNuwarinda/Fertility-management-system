from datetime import date, datetime

from models.woman import Woman


class FertilityAssessment:
    """Record a fertility assessment and its workflow information.

    The class stores assessment details linked to a Woman. It does not
    determine a diagnosis or recommend treatment.
    """

    def __init__(
        self,
        assessment_id: str,
        woman: Woman,
        assessment_date: date,
        status: str,
        notes: str = "",
    ) -> None:
        """Create an assessment after validating its supplied information.

        Raises:
            TypeError: If an argument is not supplied using its required type.
            ValueError: If the ID is blank, the date is in the future, or
                the status is not an allowed workflow status.
        """
        if not isinstance(assessment_id, str):
            raise TypeError("Assessment ID must be a string.")
        assessment_id = assessment_id.strip()
        if not assessment_id:
            raise ValueError("Assessment ID cannot be blank.")

        if not isinstance(woman, Woman):
            raise TypeError("Woman must be a Woman object.")

        if isinstance(assessment_date, datetime) or not isinstance(
            assessment_date, date
        ):
            raise TypeError("Assessment date must be a datetime.date value.")
        if assessment_date > date.today():
            raise ValueError("Assessment date cannot be in the future.")

        if not isinstance(status, str):
            raise TypeError("Assessment status must be a string.")
        status = status.strip()
        if status not in (
            "open",
            "in_progress",
            "completed",
            "follow_up_required",
            "cancelled",
        ):
            raise ValueError(
                "Status must be one of: open, in_progress, completed, "
                "follow_up_required, cancelled."
            )

        if not isinstance(notes, str):
            raise TypeError("Assessment notes must be a string.")
        notes = notes.strip()

        self.__assessment_id = assessment_id
        self.__woman = woman
        self.__assessment_date = assessment_date
        self.__status = status
        self.__notes = notes

    @property
    def assessment_id(self) -> str:
        """Return this assessment's identifier."""
        return self.__assessment_id

    @property
    def woman(self) -> Woman:
        """Return the Woman linked to this assessment."""
        return self.__woman

    @property
    def assessment_date(self) -> date:
        """Return the date of this assessment."""
        return self.__assessment_date

    @property
    def status(self) -> str:
        """Return this assessment's workflow status."""
        return self.__status

    @property
    def notes(self) -> str:
        """Return the assessment notes."""
        return self.__notes
