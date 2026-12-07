from datetime import date, datetime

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

    @staticmethod
    def generate_service_gap_findings(
        *,
        assessment_status_counts: dict[str, int],
        investigation_status_counts: dict[str, int],
        appointment_status_counts: dict[str, int],
        completed_investigations_with_results: int,
        completed_investigations_without_results: int,
        unrecorded_date_counts: dict[str, int],
        unrecorded_date_denominators: dict[str, int] | None = None,
    ) -> list[dict[str, str | int]]:
        """Return aggregate attention items using only existing indicators."""
        completed_investigations = (
            completed_investigations_with_results
            + completed_investigations_without_results
        )
        total_assessments = sum(assessment_status_counts.values())
        total_investigations = sum(investigation_status_counts.values())
        total_appointments = sum(appointment_status_counts.values())

        def finding(
            label: str,
            count: int,
            denominator: int | None,
            denominator_label: str,
            response: str,
            period_note: str = "",
        ) -> dict[str, str | int]:
            if denominator is None:
                status = "Attention" if count else "Unavailable"
                denominator_text = "Unavailable"
            elif denominator == 0:
                status = "Unavailable"
                denominator_text = f"0 {denominator_label}"
            else:
                status = "Attention" if count else "No finding"
                denominator_text = f"{denominator:,} {denominator_label}"
            if period_note:
                denominator_text += f" ({period_note})"
            return {
                "Finding": label,
                "Status": status,
                "Count": count,
                "Denominator": denominator_text,
                "Suggested administrative response": response,
            }

        findings = [
            finding(
                "Assessments marked follow-up required",
                assessment_status_counts.get("follow_up_required", 0),
                total_assessments,
                "assessments",
                "Review whether an administrative follow-up is assigned and "
                "recorded under the local workflow.",
            ),
            finding(
                "Completed investigations without documented results",
                completed_investigations_without_results,
                completed_investigations,
                "completed investigations",
                "Review the record for documentation completeness; do not "
                "infer a clinical finding.",
            ),
            finding(
                "Requested or pending investigations",
                investigation_status_counts.get("requested", 0)
                + investigation_status_counts.get("pending", 0),
                total_investigations,
                "investigations",
                "Review administrative status and follow-up ownership under "
                "the local workflow.",
            ),
            finding(
                "Missed appointments",
                appointment_status_counts.get("missed", 0),
                total_appointments,
                "appointments",
                "Review scheduling and recorded status; do not infer the "
                "reason or label a person lost to follow-up.",
            ),
        ]
        date_responses = {
            "assessments": (
                "Verify the assessment date from source documentation; do not "
                "estimate it."
            ),
            "investigations": (
                "Verify the investigation date from source documentation; do "
                "not estimate it."
            ),
            "appointments": (
                "Verify the scheduled appointment date from source "
                "documentation; do not estimate it."
            ),
        }
        for record_type in ("assessments", "investigations", "appointments"):
            denominator = (
                None
                if unrecorded_date_denominators is None
                else unrecorded_date_denominators.get(record_type)
            )
            findings.append(
                finding(
                    f"{record_type.title()} with no recorded service date",
                    unrecorded_date_counts.get(record_type, 0),
                    denominator,
                    record_type,
                    date_responses[record_type],
                    "all records for selected origin; not period-filtered",
                )
            )
        return findings

    @staticmethod
    def generate_aggregate_public_health_report(
        *,
        data_origin_label: str,
        women_count: int,
        assessment_status_counts: dict[str, int],
        investigation_status_counts: dict[str, int],
        appointment_status_counts: dict[str, int],
        completed_investigations_with_results: int,
        completed_investigations_without_results: int,
        unrecorded_date_counts: dict[str, int],
        activity_start: date | None = None,
        activity_end: date | None = None,
        unrecorded_date_denominators: dict[str, int] | None = None,
    ) -> str:
        """Format an aggregate facility service review without patient details."""
        if not isinstance(data_origin_label, str) or not data_origin_label.strip():
            raise ValueError("data_origin_label must be a nonblank string.")

        def validate_count(name: str, value: int) -> None:
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer.")
            if value < 0:
                raise ValueError(f"{name} cannot be negative.")

        def validate_counts(name: str, counts: dict[str, int]) -> None:
            if not isinstance(counts, dict):
                raise TypeError(f"{name} must be a dictionary.")
            for key, value in counts.items():
                if not isinstance(key, str):
                    raise TypeError(f"{name} keys must be strings.")
                validate_count(f"{name}[{key!r}]", value)

        validate_count("women_count", women_count)
        validate_counts("assessment_status_counts", assessment_status_counts)
        validate_counts("investigation_status_counts", investigation_status_counts)
        validate_counts("appointment_status_counts", appointment_status_counts)
        validate_counts("unrecorded_date_counts", unrecorded_date_counts)
        if unrecorded_date_denominators is not None:
            validate_counts(
                "unrecorded_date_denominators",
                unrecorded_date_denominators,
            )
        validate_count(
            "completed_investigations_with_results",
            completed_investigations_with_results,
        )
        validate_count(
            "completed_investigations_without_results",
            completed_investigations_without_results,
        )

        for field_name, value in (
            ("activity_start", activity_start),
            ("activity_end", activity_end),
        ):
            if value is not None and (
                isinstance(value, datetime) or not isinstance(value, date)
            ):
                raise TypeError(f"{field_name} must be a datetime.date or None.")
        if (
            activity_start is not None
            and activity_end is not None
            and activity_start > activity_end
        ):
            raise ValueError("activity_start cannot be after activity_end.")

        if activity_start is None and activity_end is None:
            date_filter = "No date filter (all records)"
        elif activity_start is None:
            date_filter = f"Through {activity_end.isoformat()}"
        elif activity_end is None:
            date_filter = f"From {activity_start.isoformat()}"
        else:
            date_filter = (
                f"{activity_start.isoformat()} through "
                f"{activity_end.isoformat()}"
            )

        def add_status_distribution(
            lines: list[str],
            title: str,
            counts: dict[str, int],
            expected_statuses: tuple[str, ...],
        ) -> None:
            lines.append(title)
            if sum(counts.values()) == 0:
                lines.append("- No records in this selection (0).")
            statuses = tuple(
                dict.fromkeys((*expected_statuses, *counts.keys()))
            )
            lines.extend(
                f"- {status.replace('_', ' ').title()}: "
                f"{counts.get(status, 0)}"
                for status in statuses
            )

        completed_investigation_count = (
            completed_investigations_with_results
            + completed_investigations_without_results
        )
        outstanding_investigation_count = sum(
            investigation_status_counts.get(status, 0)
            for status in ("requested", "pending")
        )
        service_gap_findings = ReportGenerator.generate_service_gap_findings(
            investigation_status_counts=investigation_status_counts,
            appointment_status_counts=appointment_status_counts,
            assessment_status_counts=assessment_status_counts,
            completed_investigations_with_results=(
                completed_investigations_with_results
            ),
            completed_investigations_without_results=(
                completed_investigations_without_results
            ),
            unrecorded_date_counts=unrecorded_date_counts,
            unrecorded_date_denominators=unrecorded_date_denominators,
        )
        if completed_investigation_count:
            with_results_proportion = (
                completed_investigations_with_results
                / completed_investigation_count
                * 100
            )
            without_results_proportion = (
                completed_investigations_without_results
                / completed_investigation_count
                * 100
            )
            result_proportions = (
                f"With documented results: "
                f"{with_results_proportion:.1f}% "
                f"({completed_investigations_with_results}/"
                f"{completed_investigation_count})",
                f"Without documented results: "
                f"{without_results_proportion:.1f}% "
                f"({completed_investigations_without_results}/"
                f"{completed_investigation_count})",
            )
        else:
            result_proportions = (
                "With documented results: Not available "
                "(no completed investigations)",
                "Without documented results: Not available "
                "(no completed investigations)",
            )

        lines = [
            "Facility Service Review",
            f"Data origin: {data_origin_label.strip()}",
            f"Service activity date filter: {date_filter}",
            "Facility attribution is unavailable: the existing schema does "
            "not link these records to facilities. This is a system-level "
            "aggregate, not a facility-specific comparison.",
            "",
            f"Women represented: {women_count}",
            "This count is not filtered by activity dates because a woman "
            "registration date is not stored.",
            "",
            "Service activity counts",
            f"Assessments recorded: {sum(assessment_status_counts.values())}",
            f"Investigations recorded: {sum(investigation_status_counts.values())}",
            f"Appointments recorded: {sum(appointment_status_counts.values())}",
            "",
        ]
        add_status_distribution(
            lines,
            "Assessment status distribution",
            assessment_status_counts,
            (
                "open",
                "in_progress",
                "completed",
                "follow_up_required",
                "cancelled",
            ),
        )
        lines.append("")
        add_status_distribution(
            lines,
            "Investigation status distribution",
            investigation_status_counts,
            ("requested", "pending", "completed", "cancelled"),
        )
        lines.append("")
        add_status_distribution(
            lines,
            "Appointment status distribution",
            appointment_status_counts,
            (
                "scheduled",
                "confirmed",
                "completed",
                "cancelled",
                "missed",
                "rescheduled",
            ),
        )
        lines.extend(
            [
                "",
                "Completed investigation result documentation (current record status)",
                f"Completed investigations used as denominator: "
                f"{completed_investigation_count}",
                f"With documented results: "
                f"{completed_investigations_with_results}",
                f"Without documented results: "
                f"{completed_investigations_without_results}",
                *result_proportions,
                "These counts describe current saved records; result-entry "
                "dates are not stored.",
                "",
                "Outstanding requested or pending investigations: "
                f"{outstanding_investigation_count}",
                "Missed appointments: "
                f"{appointment_status_counts.get('missed', 0)}",
                "",
                "Records with unrecorded service dates (counts are not "
                "restricted by the selected date filter)",
            ]
        )
        for record_type in ("assessments", "investigations", "appointments"):
            lines.append(
                f"- {record_type.title()}: "
                f"{unrecorded_date_counts.get(record_type, 0)}"
                + (
                    f" of {unrecorded_date_denominators[record_type]} "
                    "records for the selected origin"
                    if unrecorded_date_denominators is not None
                    and record_type in unrecorded_date_denominators
                    else " (denominator unavailable)"
                )
            )
        lines.extend(["", "Service Gaps and Management Attention"])
        for item in service_gap_findings:
            lines.extend(
                [
                    f"- {item['Finding']} - {item['Status']}; count: "
                    f"{item['Count']}; denominator: {item['Denominator']}.",
                    f"  Suggested administrative response: "
                    f"{item['Suggested administrative response']}",
                ]
            )
        lines.extend(
            [
                "",
                "Indicator definitions and limitations",
                "- Service counts and status distributions include records "
                "linked to women in the selected data origin. An active "
                "period filter uses each record's stored service date; "
                "undated records are excluded from that filtered selection.",
                "- Completed-result documentation is the current count of "
                "completed investigations with a nonblank result, divided "
                "by all completed investigations in the selected origin and "
                "service-date range. It is not a historical entry-rate.",
                "- Outstanding investigations are records with requested or "
                "pending status; this is not a clinical urgency measure.",
                "- Missed appointments use the saved appointment status and "
                "scheduled date; status does not establish attendance date "
                "or the reason for non-attendance.",
                "- Missing-date counts cover all records for the selected "
                "origin because records without dates cannot be attributed "
                "to the selected period.",
                "- Women represented is not period-filtered because a "
                "registration date is not stored.",
                "- No population denominator is available for service "
                "coverage or population-utilisation rates.",
            ]
        )
        lines.append(
            "Service date filters use assessment_date, investigation_date, "
            "and appointment_date. They are not registration, result-entry, "
            "or attendance dates."
        )
        return "\n".join(lines)
