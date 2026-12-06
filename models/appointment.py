from datetime import date, datetime

from models.fertility_assessment import FertilityAssessment
from models.woman import Woman


class Appointment:
    """Record an appointment for a Woman and its scheduling information."""

    def __init__(
        self,
        appointment_id: str,
        woman: Woman,
        purpose: str,
        assessment: FertilityAssessment | None = None,
        appointment_date: date | None = None,
        status: str = "scheduled",
        notes: str = "",
    ) -> None:
        """Create an appointment after validating the supplied information.

        Raises:
            TypeError: If a value does not have its required type.
            ValueError: If required text is blank, the status is unsupported,
                or the assessment belongs to a different Woman.
        """
        if not isinstance(appointment_id, str):
            raise TypeError("Appointment ID must be a string.")
        appointment_id = appointment_id.strip()
        if not appointment_id:
            raise ValueError("Appointment ID cannot be blank.")

        if not isinstance(woman, Woman):
            raise TypeError("Woman must be a Woman object.")

        if not isinstance(purpose, str):
            raise TypeError("Appointment purpose must be a string.")
        purpose = purpose.strip()
        if not purpose:
            raise ValueError("Appointment purpose cannot be blank.")

        if assessment is not None:
            if not isinstance(assessment, FertilityAssessment):
                raise TypeError(
                    "Assessment must be a FertilityAssessment object or None."
                )
            if assessment.woman is not woman:
                raise ValueError(
                    "Assessment must be linked to the same Woman as the appointment."
                )

        if appointment_date is not None and (
            isinstance(appointment_date, datetime)
            or not isinstance(appointment_date, date)
        ):
            raise TypeError(
                "Appointment date must be a datetime.date value or None."
            )

        if not isinstance(status, str):
            raise TypeError("Appointment status must be a string.")
        status = status.strip()
        if status not in (
            "scheduled",
            "confirmed",
            "completed",
            "cancelled",
            "missed",
            "rescheduled",
        ):
            raise ValueError(
                "Status must be one of: scheduled, confirmed, completed, "
                "cancelled, missed, rescheduled."
            )

        if not isinstance(notes, str):
            raise TypeError("Appointment notes must be a string.")
        notes = notes.strip()

        self.__appointment_id = appointment_id
        self.__woman = woman
        self.__purpose = purpose
        self.__assessment = assessment
        self.__appointment_date = appointment_date
        self.__status = status
        self.__notes = notes

    @property
    def appointment_id(self) -> str:
        """Return this appointment's identifier."""
        return self.__appointment_id

    @property
    def woman(self) -> Woman:
        """Return the Woman linked to this appointment."""
        return self.__woman

    @property
    def purpose(self) -> str:
        """Return the appointment's purpose."""
        return self.__purpose

    @property
    def assessment(self) -> FertilityAssessment | None:
        """Return the linked assessment, or None if there is no linked assessment."""
        return self.__assessment

    @property
    def appointment_date(self) -> date | None:
        """Return the appointment date, or None if it has not been set."""
        return self.__appointment_date

    @property
    def status(self) -> str:
        """Return this appointment's workflow status."""
        return self.__status

    @property
    def notes(self) -> str:
        """Return the appointment notes."""
        return self.__notes
