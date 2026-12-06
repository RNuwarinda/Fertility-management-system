from datetime import date, datetime

from models.fertility_assessment import FertilityAssessment


class Investigation:
    """Record an investigation linked to a fertility assessment.

    The class stores investigation details and any supplied result without
    interpreting the result or recommending a diagnosis or treatment.
    """

    def __init__(
        self,
        investigation_id: str,
        assessment: FertilityAssessment,
        investigation_name: str,
        investigation_date: date | None = None,
        status: str = "requested",
        result: str = "",
    ) -> None:
        """Create an investigation after validating its supplied details.

        Raises:
            TypeError: If an argument is not supplied using its required type.
            ValueError: If an ID or name is blank, a supplied date is in the
                future, or the status is not an allowed workflow status.
        """
        if not isinstance(investigation_id, str):
            raise TypeError("Investigation ID must be a string.")
        investigation_id = investigation_id.strip()
        if not investigation_id:
            raise ValueError("Investigation ID cannot be blank.")

        if not isinstance(assessment, FertilityAssessment):
            raise TypeError("Assessment must be a FertilityAssessment object.")

        if not isinstance(investigation_name, str):
            raise TypeError("Investigation name must be a string.")
        investigation_name = investigation_name.strip()
        if not investigation_name:
            raise ValueError("Investigation name cannot be blank.")

        if investigation_date is not None:
            if isinstance(investigation_date, datetime) or not isinstance(
                investigation_date, date
            ):
                raise TypeError(
                    "Investigation date must be a datetime.date value or None."
                )
            if investigation_date > date.today():
                raise ValueError("Investigation date cannot be in the future.")

        if not isinstance(status, str):
            raise TypeError("Investigation status must be a string.")
        status = status.strip()
        if status not in ("requested", "pending", "completed", "cancelled"):
            raise ValueError(
                "Status must be one of: requested, pending, completed, "
                "cancelled."
            )

        if not isinstance(result, str):
            raise TypeError("Investigation result must be a string.")
        result = result.strip()

        self.__investigation_id = investigation_id
        self.__assessment = assessment
        self.__investigation_name = investigation_name
        self.__investigation_date = investigation_date
        self.__status = status
        self.__result = result

    @property
    def investigation_id(self) -> str:
        """Return this investigation's identifier."""
        return self.__investigation_id

    @property
    def assessment(self) -> FertilityAssessment:
        """Return the assessment linked to this investigation."""
        return self.__assessment

    @property
    def investigation_name(self) -> str:
        """Return the name of this investigation."""
        return self.__investigation_name

    @property
    def investigation_date(self) -> date | None:
        """Return the investigation date, or None if it has not been set."""
        return self.__investigation_date

    @property
    def status(self) -> str:
        """Return this investigation's workflow status."""
        return self.__status

    @property
    def result(self) -> str:
        """Return the stored result text without interpreting it."""
        return self.__result
