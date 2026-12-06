from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation


class DataQualityChecker:
    """Inspect assessment, investigation, and appointment records for issues."""

    def __init__(
        self,
        assessments: list[FertilityAssessment] | None = None,
        investigations: list[Investigation] | None = None,
        appointments: list[Appointment] | None = None,
    ) -> None:
        """Store validated copies of the supplied record collections.

        Raises:
            TypeError: If a collection is not a list or contains an object
                of the wrong model type.
        """
        if assessments is not None and not isinstance(assessments, list):
            raise TypeError("assessments must be a list or None.")
        if assessments is not None and any(
            not isinstance(assessment, FertilityAssessment)
            for assessment in assessments
        ):
            raise TypeError(
                "assessments must contain only FertilityAssessment objects."
            )

        if investigations is not None and not isinstance(investigations, list):
            raise TypeError("investigations must be a list or None.")
        if investigations is not None and any(
            not isinstance(investigation, Investigation)
            for investigation in investigations
        ):
            raise TypeError("investigations must contain only Investigation objects.")

        if appointments is not None and not isinstance(appointments, list):
            raise TypeError("appointments must be a list or None.")
        if appointments is not None and any(
            not isinstance(appointment, Appointment)
            for appointment in appointments
        ):
            raise TypeError("appointments must contain only Appointment objects.")

        self.__assessments = list(assessments) if assessments is not None else []
        self.__investigations = (
            list(investigations) if investigations is not None else []
        )
        self.__appointments = list(appointments) if appointments is not None else []
        self.__assessments_were_supplied = assessments is not None

    def check_missing_investigation_results(self) -> list[str]:
        """Report completed investigations that have no result recorded."""
        return [
            f"Error: Investigation ID '{investigation.investigation_id}' is "
            "marked completed but has no result recorded."
            for investigation in self.__investigations
            if investigation.status == "completed" and not investigation.result
        ]

    def check_outstanding_investigations(self) -> list[str]:
        """Report investigations that are requested or pending as warnings."""
        return [
            f"Warning: Investigation ID '{investigation.investigation_id}' is "
            f"outstanding with status '{investigation.status}'."
            for investigation in self.__investigations
            if investigation.status in ("requested", "pending")
        ]

    @staticmethod
    def _duplicate_id_messages(record_type: str, record_ids: list[str]) -> list[str]:
        """Return one error message for each duplicated ID in a record type."""
        seen_ids: set[str] = set()
        reported_ids: set[str] = set()
        messages = []

        for record_id in record_ids:
            if record_id in seen_ids and record_id not in reported_ids:
                messages.append(
                    f"Error: {record_type} ID '{record_id}' is duplicated."
                )
                reported_ids.add(record_id)
            seen_ids.add(record_id)

        return messages

    def check_duplicate_ids(self) -> list[str]:
        """Report duplicate IDs within each model type, without cross-comparing."""
        messages = []
        messages.extend(
            self._duplicate_id_messages(
                "FertilityAssessment",
                [assessment.assessment_id for assessment in self.__assessments],
            )
        )
        messages.extend(
            self._duplicate_id_messages(
                "Investigation",
                [
                    investigation.investigation_id
                    for investigation in self.__investigations
                ],
            )
        )
        messages.extend(
            self._duplicate_id_messages(
                "Appointment",
                [appointment.appointment_id for appointment in self.__appointments],
            )
        )
        return messages

    def check_invalid_relationships(self) -> list[str]:
        """Report links to assessments or women that are inconsistent."""
        messages = []

        if self.__assessments_were_supplied:
            for investigation in self.__investigations:
                if not any(
                    investigation.assessment is assessment
                    for assessment in self.__assessments
                ):
                    messages.append(
                        f"Error: Investigation ID '{investigation.investigation_id}' "
                        "references an assessment that is not in the supplied "
                        "assessments collection."
                    )

        for appointment in self.__appointments:
            if self.__assessments_were_supplied and not any(
                assessment.woman is appointment.woman
                for assessment in self.__assessments
            ):
                messages.append(
                    f"Error: Appointment ID '{appointment.appointment_id}' "
                    "references a Woman who is not represented in the supplied "
                    "assessments collection."
                )

            if (
                appointment.assessment is not None
                and appointment.assessment.woman is not appointment.woman
            ):
                messages.append(
                    f"Error: Appointment ID '{appointment.appointment_id}' "
                    "links to an assessment belonging to a different Woman."
                )

        return messages

    def check_data_quality(self) -> list[str]:
        """Return all data-quality errors and warnings without changing records."""
        messages = []
        messages.extend(self.check_missing_investigation_results())
        messages.extend(self.check_outstanding_investigations())
        messages.extend(self.check_duplicate_ids())
        messages.extend(self.check_invalid_relationships())
        return messages
