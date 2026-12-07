import unittest
from datetime import date

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman
from services.report_generator import ReportGenerator


class TestReportGenerator(unittest.TestCase):
    def setUp(self):
        self.woman = Woman(
            "W090",
            "Avery Example",
            date(1992, 4, 17),
            "0700000000",
        )
        self.assessment = FertilityAssessment(
            "A090",
            self.woman,
            date(2026, 3, 10),
            "in_progress",
            "Fictional assessment notes",
        )
        self.investigation = Investigation(
            "I090",
            self.assessment,
            "Fictional laboratory test",
            date(2026, 3, 11),
            "completed",
            "Fictional result text",
        )
        self.appointment = Appointment(
            "AP090",
            self.woman,
            "Fictional follow-up discussion",
            assessment=self.assessment,
            appointment_date=date(2026, 4, 2),
            status="confirmed",
            notes="Fictional appointment notes",
        )
        self.generator = ReportGenerator(
            assessments=[self.assessment],
            investigations=[self.investigation],
            appointments=[self.appointment],
        )

    def test_generator_can_be_created_without_arguments(self):
        generator = ReportGenerator()

        self.assertIn(
            "No fertility assessments are available.",
            generator.generate_all_assessment_summaries(),
        )

    def test_generator_accepts_none_for_optional_collections(self):
        generator = ReportGenerator(
            assessments=None,
            investigations=None,
            appointments=None,
        )

        self.assertIn(
            "No fertility assessments are available.",
            generator.generate_all_assessment_summaries(),
        )

    def test_generator_accepts_valid_model_lists(self):
        generator = ReportGenerator(
            assessments=[self.assessment],
            investigations=[self.investigation],
            appointments=[self.appointment],
        )

        self.assertIn("A090", generator.generate_all_assessment_summaries())

    def test_non_list_collections_raise_type_error(self):
        for collection_name in (
            "assessments",
            "investigations",
            "appointments",
        ):
            with self.subTest(collection=collection_name):
                with self.assertRaises(TypeError):
                    ReportGenerator(**{collection_name: ()})

    def test_incorrect_objects_inside_collections_raise_type_error(self):
        for collection_name in (
            "assessments",
            "investigations",
            "appointments",
        ):
            with self.subTest(collection=collection_name):
                with self.assertRaises(TypeError):
                    ReportGenerator(**{collection_name: [object()]})

    def test_summary_includes_assessment_id_date_and_status(self):
        summary = self.generator.generate_assessment_summary(self.assessment)

        self.assertIn("Assessment ID: A090", summary)
        self.assertIn("Assessment date: 2026-03-10", summary)
        self.assertIn("Assessment status: in_progress", summary)

    def test_summary_includes_woman_details(self):
        summary = self.generator.generate_assessment_summary(self.assessment)

        self.assertIn("Person ID: W090", summary)
        self.assertIn("Name: Avery Example", summary)
        self.assertIn("Date of birth: 1992-04-17", summary)
        self.assertIn("Contact number: 0700000000", summary)

    def test_summary_includes_assessment_notes(self):
        summary = self.generator.generate_assessment_summary(self.assessment)

        self.assertIn("Fictional assessment notes", summary)

    def test_summary_includes_linked_investigation_details(self):
        summary = self.generator.generate_assessment_summary(self.assessment)

        self.assertIn("Investigation ID: I090", summary)
        self.assertIn("Fictional laboratory test", summary)
        self.assertIn("Date: 2026-03-11", summary)
        self.assertIn("Status: completed", summary)
        self.assertIn("Recorded result: Fictional result text", summary)

    def test_summary_reports_no_linked_investigations(self):
        generator = ReportGenerator(assessments=[self.assessment])

        summary = generator.generate_assessment_summary(self.assessment)

        self.assertIn("No investigations linked to this assessment.", summary)

    def test_summary_includes_linked_appointment_details(self):
        summary = self.generator.generate_assessment_summary(self.assessment)

        self.assertIn("Appointment ID: AP090", summary)
        self.assertIn("Date: 2026-04-02", summary)
        self.assertIn("Purpose: Fictional follow-up discussion", summary)
        self.assertIn("Status: confirmed", summary)

    def test_summary_reports_no_linked_appointments(self):
        generator = ReportGenerator(assessments=[self.assessment])

        summary = generator.generate_assessment_summary(self.assessment)

        self.assertIn("No appointments linked to this assessment.", summary)

    def test_summary_formats_appointment_without_date_as_not_set(self):
        appointment = Appointment(
            "AP091",
            self.woman,
            "Fictional consultation",
            assessment=self.assessment,
        )
        generator = ReportGenerator(
            assessments=[self.assessment],
            appointments=[appointment],
        )

        summary = generator.generate_assessment_summary(self.assessment)

        self.assertIn("Date: Not set", summary)

    def test_invalid_assessment_argument_raises_type_error(self):
        with self.assertRaises(TypeError):
            self.generator.generate_assessment_summary("not an assessment")

    def test_all_assessment_summaries_include_each_assessment(self):
        another_assessment = FertilityAssessment(
            "A091",
            self.woman,
            date(2026, 5, 6),
            "open",
        )
        generator = ReportGenerator(
            assessments=[self.assessment, another_assessment],
        )

        summaries = generator.generate_all_assessment_summaries()

        self.assertIn("Assessment ID: A090", summaries)
        self.assertIn("Assessment ID: A091", summaries)

    def test_no_assessments_returns_clear_message(self):
        generator = ReportGenerator()

        report = generator.generate_all_assessment_summaries()

        self.assertEqual(report, "No fertility assessments are available.")

    def test_requested_and_pending_investigations_are_listed(self):
        investigations = [
            Investigation(
                "I091",
                self.assessment,
                "Fictional requested test",
                status="requested",
            ),
            Investigation(
                "I092",
                self.assessment,
                "Fictional pending test",
                status="pending",
            ),
        ]
        generator = ReportGenerator(investigations=investigations)

        report = generator.generate_outstanding_follow_ups()

        with self.subTest(status="requested"):
            self.assertIn("I091", report)
            self.assertIn("requested", report)
        with self.subTest(status="pending"):
            self.assertIn("I092", report)
            self.assertIn("pending", report)

    def test_outstanding_appointment_statuses_are_listed(self):
        statuses = ("scheduled", "confirmed", "missed", "rescheduled")
        appointments = [
            Appointment(
                f"AP{index}",
                self.woman,
                "Fictional appointment",
                status=status,
            )
            for index, status in enumerate(statuses, start=92)
        ]
        generator = ReportGenerator(appointments=appointments)

        report = generator.generate_outstanding_follow_ups()

        for appointment, status in zip(appointments, statuses):
            with self.subTest(status=status):
                self.assertIn(appointment.appointment_id, report)
                self.assertIn("Avery Example", report)
                self.assertIn(status, report)

    def test_completed_and_cancelled_investigations_are_excluded(self):
        investigations = [
            Investigation(
                "I093",
                self.assessment,
                "Fictional completed test",
                status="completed",
                result="Fictional result",
            ),
            Investigation(
                "I094",
                self.assessment,
                "Fictional cancelled test",
                status="cancelled",
            ),
        ]
        generator = ReportGenerator(investigations=investigations)

        report = generator.generate_outstanding_follow_ups()

        self.assertNotIn("I093", report)
        self.assertNotIn("I094", report)

    def test_completed_and_cancelled_appointments_are_excluded(self):
        appointments = [
            Appointment(
                "AP093",
                self.woman,
                "Fictional completed appointment",
                status="completed",
            ),
            Appointment(
                "AP094",
                self.woman,
                "Fictional cancelled appointment",
                status="cancelled",
            ),
        ]
        generator = ReportGenerator(appointments=appointments)

        report = generator.generate_outstanding_follow_ups()

        self.assertNotIn("AP093", report)
        self.assertNotIn("AP094", report)

    def test_no_outstanding_follow_ups_returns_clear_message(self):
        generator = ReportGenerator()

        self.assertEqual(
            generator.generate_outstanding_follow_ups(),
            "No outstanding follow-ups.",
        )

    def test_aggregate_public_health_report_includes_counts_and_denominators(self):
        report = ReportGenerator.generate_aggregate_public_health_report(
            data_origin_label="Synthetic demonstration records",
            women_count=4,
            assessment_status_counts={
                "open": 1,
                "completed": 2,
                "cancelled": 0,
            },
            investigation_status_counts={
                "requested": 1,
                "pending": 1,
                "completed": 2,
                "cancelled": 0,
            },
            appointment_status_counts={
                "scheduled": 1,
                "missed": 1,
                "completed": 0,
            },
            completed_investigations_with_results=1,
            completed_investigations_without_results=1,
            unrecorded_date_counts={
                "assessments": 0,
                "investigations": 1,
                "appointments": 2,
            },
            unrecorded_date_denominators={
                "assessments": 3,
                "investigations": 4,
                "appointments": 2,
            },
            activity_start=date(2026, 3, 1),
            activity_end=date(2026, 3, 31),
        )

        self.assertIn("Facility Service Review", report)
        self.assertIn(
            "This is a system-level aggregate, not a facility-specific comparison.",
            report,
        )
        self.assertIn("Data origin: Synthetic demonstration records", report)
        self.assertIn(
            "Service activity date filter: 2026-03-01 through 2026-03-31",
            report,
        )
        self.assertIn("Women represented: 4", report)
        self.assertIn("Assessments recorded: 3", report)
        self.assertIn("Investigations recorded: 4", report)
        self.assertIn("Appointments recorded: 2", report)
        self.assertIn("Completed investigations used as denominator: 2", report)
        self.assertIn("With documented results: 50.0% (1/2)", report)
        self.assertIn("Without documented results: 50.0% (1/2)", report)
        self.assertIn("Outstanding requested or pending investigations: 2", report)
        self.assertIn("Missed appointments: 1", report)
        self.assertIn("- Investigations: 1 of 4 records", report)
        self.assertIn(
            "Completed investigations without documented results - Attention; "
            "count: 1; denominator: 2 completed investigations.",
            report,
        )
        self.assertIn("Suggested administrative response:", report)
        self.assertIn("Indicator definitions and limitations", report)
        self.assertIn(
            "An active period filter uses each record's stored service date",
            report,
        )
        self.assertNotIn("Avery Example", report)
        self.assertNotIn("A090", report)

    def test_aggregate_report_distinguishes_zero_from_unavailable_proportions(self):
        report = ReportGenerator.generate_aggregate_public_health_report(
            data_origin_label="Unclassified records",
            women_count=0,
            assessment_status_counts={},
            investigation_status_counts={},
            appointment_status_counts={},
            completed_investigations_with_results=0,
            completed_investigations_without_results=0,
            unrecorded_date_counts={
                "assessments": 0,
                "investigations": 0,
                "appointments": 0,
            },
        )

        self.assertIn("Assessments recorded: 0", report)
        self.assertIn("No records in this selection (0).", report)
        self.assertIn("Completed investigations used as denominator: 0", report)
        self.assertIn(
            "With documented results: Not available (no completed investigations)",
            report,
        )
        self.assertIn("- Appointments: 0", report)
        self.assertIn(
            "Completed investigations without documented results - "
            "Unavailable; count: 0; denominator: 0 completed investigations.",
            report,
        )
        self.assertIn(
            "Assessments with no recorded service date - Unavailable; "
            "count: 0; denominator: Unavailable",
            report,
        )

    def test_service_gap_findings_distinguish_zero_attention_and_unavailable(self):
        findings = ReportGenerator.generate_service_gap_findings(
            assessment_status_counts={
                "completed": 2,
                "follow_up_required": 0,
            },
            investigation_status_counts={
                "completed": 2,
                "requested": 1,
            },
            appointment_status_counts={"scheduled": 2},
            completed_investigations_with_results=2,
            completed_investigations_without_results=0,
            unrecorded_date_counts={
                "assessments": 0,
                "investigations": 1,
                "appointments": 0,
            },
            unrecorded_date_denominators={
                "assessments": 2,
                "investigations": 3,
                "appointments": 0,
            },
        )
        by_finding = {item["Finding"]: item for item in findings}

        self.assertEqual(
            by_finding["Assessments marked follow-up required"]["Status"],
            "No finding",
        )
        self.assertEqual(
            by_finding[
                "Completed investigations without documented results"
            ]["Status"],
            "No finding",
        )
        self.assertEqual(
            by_finding["Requested or pending investigations"]["Status"],
            "Attention",
        )
        self.assertEqual(
            by_finding["Investigations with no recorded service date"]["Count"],
            1,
        )
        self.assertEqual(
            by_finding["Appointments with no recorded service date"]["Status"],
            "Unavailable",
        )

    def test_aggregate_report_rejects_negative_counts_and_reversed_dates(self):
        arguments = {
            "data_origin_label": "All records",
            "women_count": 0,
            "assessment_status_counts": {},
            "investigation_status_counts": {},
            "appointment_status_counts": {},
            "completed_investigations_with_results": 0,
            "completed_investigations_without_results": 0,
            "unrecorded_date_counts": {},
        }

        with self.assertRaises(ValueError):
            ReportGenerator.generate_aggregate_public_health_report(
                **{**arguments, "women_count": -1}
            )
        with self.assertRaises(ValueError):
            ReportGenerator.generate_aggregate_public_health_report(
                **arguments,
                activity_start=date(2026, 4, 1),
                activity_end=date(2026, 3, 1),
            )

    def test_report_generation_does_not_modify_original_records(self):
        before = (
            self.assessment.assessment_id,
            self.assessment.status,
            self.assessment.notes,
            self.investigation.investigation_id,
            self.investigation.status,
            self.investigation.result,
            self.appointment.appointment_id,
            self.appointment.status,
            self.appointment.notes,
        )

        self.generator.generate_assessment_summary(self.assessment)
        self.generator.generate_all_assessment_summaries()
        self.generator.generate_outstanding_follow_ups()

        after = (
            self.assessment.assessment_id,
            self.assessment.status,
            self.assessment.notes,
            self.investigation.investigation_id,
            self.investigation.status,
            self.investigation.result,
            self.appointment.appointment_id,
            self.appointment.status,
            self.appointment.notes,
        )
        self.assertEqual(after, before)

    def test_changes_to_input_lists_do_not_affect_generator_copies(self):
        assessments = [self.assessment]
        investigations = [self.investigation]
        appointments = [self.appointment]
        generator = ReportGenerator(
            assessments=assessments,
            investigations=investigations,
            appointments=appointments,
        )

        assessments.clear()
        investigations.clear()
        appointments.clear()

        summaries = generator.generate_all_assessment_summaries()
        follow_ups = generator.generate_outstanding_follow_ups()

        self.assertIn("Assessment ID: A090", summaries)
        self.assertIn("Investigation ID: I090", summaries)
        self.assertIn("Appointment ID: AP090", summaries)
        self.assertIn("Appointment ID: AP090", follow_ups)


if __name__ == "__main__":
    unittest.main()
