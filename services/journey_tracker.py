"""Build administrative record timelines for a registered woman."""

from dataclasses import dataclass, field
from datetime import date

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman


@dataclass(frozen=True)
class JourneyEvent:
    """Describe one saved record or administrative event in a journey."""

    event_date: date | None
    date_label: str
    record_type: str
    record_id: str
    title: str
    status: str
    details: str
    _sort_date: date | None = field(default=None, repr=False, compare=False)
    _sort_order: int = field(default=0, repr=False, compare=False)


class JourneyTracker:
    """Create a chronological administrative view from existing model records."""

    def __init__(
        self,
        woman: Woman,
        assessments: list[FertilityAssessment] | None = None,
        investigations: list[Investigation] | None = None,
        appointments: list[Appointment] | None = None,
    ) -> None:
        """Store only records related to the supplied Woman object."""
        if not isinstance(woman, Woman):
            raise TypeError("woman must be a Woman object.")

        collections = (
            ("assessments", assessments, FertilityAssessment),
            ("investigations", investigations, Investigation),
            ("appointments", appointments, Appointment),
        )
        validated_collections = {}
        for name, records, expected_type in collections:
            if records is None:
                validated_collections[name] = []
                continue
            if not isinstance(records, list):
                raise TypeError(f"{name} must be a list or None.")
            if any(not isinstance(record, expected_type) for record in records):
                raise TypeError(
                    f"{name} must contain only {expected_type.__name__} objects."
                )
            validated_collections[name] = list(records)

        self.__woman = woman
        self.__assessments = [
            assessment
            for assessment in validated_collections["assessments"]
            if assessment.woman is woman
        ]
        assessment_object_ids = {id(assessment) for assessment in self.__assessments}
        self.__investigations = [
            investigation
            for investigation in validated_collections["investigations"]
            if id(investigation.assessment) in assessment_object_ids
        ]
        self.__appointments = [
            appointment
            for appointment in validated_collections["appointments"]
            if appointment.woman is woman
        ]

    def get_timeline(self) -> list[JourneyEvent]:
        """Return saved journey events in chronological order where dated.

        Registration, investigation-result entry, and actual appointment
        outcome timestamps are not stored, so those events remain undated.
        """
        events = [
            JourneyEvent(
                event_date=None,
                date_label="Registration date",
                record_type="Woman",
                record_id=self.__woman.person_id,
                title="Woman profile registered",
                status="Recorded",
                details="The database does not store a registration date.",
                _sort_order=-1,
            )
        ]

        for assessment in self.__assessments:
            events.append(
                JourneyEvent(
                    event_date=assessment.assessment_date,
                    date_label="Assessment date",
                    record_type="Fertility assessment",
                    record_id=assessment.assessment_id,
                    title="Fertility assessment recorded",
                    status=assessment.status,
                    details=f"Assessment status: {assessment.status}.",
                    _sort_date=assessment.assessment_date,
                    _sort_order=10,
                )
            )

        investigation_titles = {
            "requested": "Investigation requested",
            "pending": "Investigation pending",
            "completed": "Investigation completed",
            "cancelled": "Investigation cancelled",
        }
        for investigation in self.__investigations:
            events.append(
                JourneyEvent(
                    event_date=investigation.investigation_date,
                    date_label="Investigation date",
                    record_type="Investigation",
                    record_id=investigation.investigation_id,
                    title=investigation_titles[investigation.status],
                    status=investigation.status,
                    details=(
                        f"{investigation.investigation_name}; linked assessment "
                        f"{investigation.assessment.assessment_id}."
                    ),
                    _sort_date=investigation.investigation_date,
                    _sort_order=20,
                )
            )
            if investigation.result:
                events.append(
                    JourneyEvent(
                        event_date=None,
                        date_label="Result-entry date",
                        record_type="Investigation result",
                        record_id=investigation.investigation_id,
                        title="Investigation result recorded",
                        status="Recorded",
                        details=(
                            "A result is saved; the result-entry date is not "
                            "stored."
                        ),
                        _sort_date=investigation.investigation_date,
                        _sort_order=21,
                    )
                )

        appointment_titles = {
            "scheduled": "Appointment scheduled",
            "confirmed": "Appointment confirmed",
            "completed": "Appointment marked completed",
            "cancelled": "Appointment cancelled",
            "missed": "Appointment marked missed",
            "rescheduled": "Appointment rescheduled",
        }
        for appointment in self.__appointments:
            details = f"Purpose: {appointment.purpose}."
            if appointment.status in ("completed", "missed"):
                details += (
                    " The appointment date is the scheduled date; the actual "
                    "outcome date is not stored."
                )
            events.append(
                JourneyEvent(
                    event_date=appointment.appointment_date,
                    date_label="Scheduled appointment date",
                    record_type="Appointment",
                    record_id=appointment.appointment_id,
                    title=appointment_titles[appointment.status],
                    status=appointment.status,
                    details=details,
                    _sort_date=appointment.appointment_date,
                    _sort_order=30,
                )
            )

        def sort_key(event: JourneyEvent) -> tuple[int, date, int, str]:
            if event.record_type == "Woman":
                return (0, date.min, event._sort_order, event.record_id)
            sort_date = event._sort_date or event.event_date
            if sort_date is None:
                return (2, date.max, event._sort_order, event.record_id)
            return (1, sort_date, event._sort_order, event.record_id)

        return sorted(events, key=sort_key)

    def get_outstanding_follow_ups(self) -> list[JourneyEvent]:
        """Return administrative investigation and appointment follow-ups."""
        follow_ups = []
        for investigation in self.__investigations:
            if investigation.status in ("requested", "pending"):
                follow_ups.append(
                    JourneyEvent(
                        event_date=investigation.investigation_date,
                        date_label="Investigation date",
                        record_type="Investigation",
                        record_id=investigation.investigation_id,
                        title="Outstanding investigation follow-up",
                        status=investigation.status,
                        details=(
                            f"{investigation.investigation_name}; linked "
                            f"assessment {investigation.assessment.assessment_id}."
                        ),
                    )
                )

        outstanding_appointment_statuses = (
            "scheduled",
            "confirmed",
            "missed",
            "rescheduled",
        )
        for appointment in self.__appointments:
            if appointment.status in outstanding_appointment_statuses:
                follow_ups.append(
                    JourneyEvent(
                        event_date=appointment.appointment_date,
                        date_label="Scheduled appointment date",
                        record_type="Appointment",
                        record_id=appointment.appointment_id,
                        title="Outstanding appointment follow-up",
                        status=appointment.status,
                        details=f"Purpose: {appointment.purpose}.",
                    )
                )

        return sorted(
            follow_ups,
            key=lambda event: (
                event.event_date is None,
                (
                    event.event_date
                    if event.event_date is not None
                    else date.max
                ),
                event.record_type,
                event.record_id,
            ),
        )

    def get_unrecorded_stages(self) -> list[str]:
        """List stages with no linked records, without implying they are required."""
        unrecorded = []
        if not self.__assessments:
            unrecorded.append("Fertility assessment")
        if not self.__investigations:
            unrecorded.append("Investigation")
        if not self.__appointments:
            unrecorded.append("Appointment")
        return unrecorded
