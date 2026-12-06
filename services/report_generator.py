from datetime import date

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman


class ReportGenerator:
    """Create readable summaries and follow-up reports from model records."""

    def __init__(
        self,
        assessments: list[FertilityAssessment] | None = None,
        investigations: list[Investigation] | None = None,
        appointments: list[Appointment] | None = None,
    ) -> None:
        """Store validated copies of the supplied model collections.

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

    @staticmethod
    def _format_date(value: date | None) -> str:
        """Format a date value or describe a date that has not been set."""
        return value.isoformat() if value is not None else "Not set"

    def generate_assessment_summary(
        self, assessment: FertilityAssessment
    ) -> str:
        """Return a readable summary of one assessment and its linked records.

        Raises:
            TypeError: If assessment is not a FertilityAssessment object.
        """
        if not isinstance(assessment, FertilityAssessment):
            raise TypeError("assessment must be a FertilityAssessment object.")

        woman = assessment.woman
        lines = [
            "Fertility Assessment Summary",
            f"Assessment ID: {assessment.assessment_id}",
            f"Assessment date: {self._format_date(assessment.assessment_date)}",
            f"Assessment status: {assessment.status}",
            "",
            "Woman",
            f"Person ID: {woman.person_id}",
            f"Name: {woman.full_name}",
            f"Date of birth: {woman.date_of_birth.isoformat()}",
            f"Contact number: {woman.contact_number}",
            "",
            "Assessment notes",
            assessment.notes or "None recorded",
            "",
            "Investigations",
        ]

        linked_investigations = [
            investigation
            for investigation in self.__investigations
            if investigation.assessment is assessment
        ]
        if linked_investigations:
            for investigation in linked_investigations:
                lines.extend(
                    [
                        f"- Investigation ID: {investigation.investigation_id}",
                        f"  Name: {investigation.investigation_name}",
                        "  Date: "
                        f"{self._format_date(investigation.investigation_date)}",
                        f"  Status: {investigation.status}",
                        f"  Recorded result: {investigation.result or 'Not recorded'}",
                    ]
                )
        else:
            lines.append("No investigations linked to this assessment.")

        lines.append("")
        lines.append("Appointments")
        linked_appointments = [
            appointment
            for appointment in self.__appointments
            if appointment.assessment is assessment
        ]
        if linked_appointments:
            for appointment in linked_appointments:
                lines.extend(
                    [
                        f"- Appointment ID: {appointment.appointment_id}",
                        "  Date: "
                        f"{self._format_date(appointment.appointment_date)}",
                        f"  Purpose: {appointment.purpose}",
                        f"  Status: {appointment.status}",
                    ]
                )
        else:
            lines.append("No appointments linked to this assessment.")

        return "\n".join(lines)

    def generate_all_assessment_summaries(self) -> str:
        """Return summaries for all assessments, or a clear empty-state message."""
        if not self.__assessments:
            return "No fertility assessments are available."

        return "\n\n".join(
            self.generate_assessment_summary(assessment)
            for assessment in self.__assessments
        )

    def generate_outstanding_follow_ups(self) -> str:
        """Return a report of outstanding investigations and appointments."""
        outstanding_investigations = [
            investigation
            for investigation in self.__investigations
            if investigation.status in ("requested", "pending")
        ]
        outstanding_appointments = [
            appointment
            for appointment in self.__appointments
            if appointment.status
            in ("scheduled", "confirmed", "missed", "rescheduled")
        ]
        if not outstanding_investigations and not outstanding_appointments:
            return "No outstanding follow-ups."

        lines = ["Outstanding Follow-ups"]
        if outstanding_investigations:
            lines.append("")
            lines.append("Investigations")
            for investigation in outstanding_investigations:
                woman_name = investigation.assessment.woman.full_name
                lines.append(
                    f"- Investigation ID: {investigation.investigation_id} | "
                    f"Woman: {woman_name} | Status: {investigation.status}"
                )

        if outstanding_appointments:
            lines.append("")
            lines.append("Appointments")
            for appointment in outstanding_appointments:
                lines.append(
                    f"- Appointment ID: {appointment.appointment_id} | "
                    f"Date: {self._format_date(appointment.appointment_date)} | "
                    f"Woman: {appointment.woman.full_name} | "
                    f"Status: {appointment.status}"
                )

        return "\n".join(lines)
