import unittest
from datetime import date

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman
from services.data_quality_checker import DataQualityChecker


class TestDataQualityChecker(unittest.TestCase):
    def setUp(self):
        self.woman = Woman(
            "W080",
            "Alex Example",
            date(1991, 5, 14),
            "0700000000",
        )
        self.assessment = FertilityAssessment(
            "A080",
            self.woman,
            date.today(),
            "open",
        )
        self.investigation = Investigation(
            "I080",
            self.assessment,
            "Fictional laboratory test",
            status="pending",
        )
        self.appointment = Appointment(
            "AP080",
            self.woman,
            "Fictional consultation",
            assessment=self.assessment,
        )

    def test_checker_can_be_created_without_arguments(self):
        checker = DataQualityChecker()

        self.assertEqual(checker.check_data_quality(), [])

    def test_checker_accepts_valid_collections(self):
        completed_investigation = Investigation(
            "I081",
            self.assessment,
            "Fictional imaging record",
            status="completed",
            result="Fictional result",
        )
        checker = DataQualityChecker(
            assessments=[self.assessment],
            investigations=[completed_investigation],
            appointments=[self.appointment],
        )

        self.assertEqual(checker.check_data_quality(), [])

    def test_checker_accepts_none_for_optional_collections(self):
        checker = DataQualityChecker(
            assessments=None,
            investigations=None,
            appointments=None,
        )

        self.assertEqual(checker.check_data_quality(), [])

    def test_non_list_collections_raise_type_error(self):
        for collection_name in (
            "assessments",
            "investigations",
            "appointments",
        ):
            with self.subTest(collection=collection_name):
                with self.assertRaises(TypeError):
                    DataQualityChecker(**{collection_name: ()})

    def test_incorrect_objects_inside_collections_raise_type_error(self):
        for collection_name in (
            "assessments",
            "investigations",
            "appointments",
        ):
            with self.subTest(collection=collection_name):
                with self.assertRaises(TypeError):
                    DataQualityChecker(**{collection_name: [object()]})

    def test_completed_investigation_with_empty_result_is_reported(self):
        investigation = Investigation(
            "I082",
            self.assessment,
            "Fictional laboratory test",
            status="completed",
        )
        checker = DataQualityChecker(
            assessments=[self.assessment],
            investigations=[investigation],
        )

        messages = checker.check_missing_investigation_results()

        self.assertEqual(len(messages), 1)
        self.assertIn("Investigation", messages[0])
        self.assertIn("I082", messages[0])
        self.assertIn("no result", messages[0])

    def test_completed_investigation_with_result_is_not_reported(self):
        investigation = Investigation(
            "I083",
            self.assessment,
            "Fictional laboratory test",
            status="completed",
            result="Fictional result",
        )
        checker = DataQualityChecker(investigations=[investigation])

        self.assertEqual(checker.check_missing_investigation_results(), [])

    def test_requested_investigation_is_reported_as_warning(self):
        investigation = Investigation(
            "I084",
            self.assessment,
            "Fictional laboratory test",
            status="requested",
        )
        checker = DataQualityChecker(investigations=[investigation])

        messages = checker.check_outstanding_investigations()

        self.assertEqual(len(messages), 1)
        self.assertTrue(messages[0].startswith("Warning:"))
        self.assertIn("I084", messages[0])
        self.assertIn("requested", messages[0])

    def test_pending_investigation_is_reported_as_warning(self):
        checker = DataQualityChecker(investigations=[self.investigation])

        messages = checker.check_outstanding_investigations()

        self.assertEqual(len(messages), 1)
        self.assertTrue(messages[0].startswith("Warning:"))
        self.assertIn("I080", messages[0])
        self.assertIn("pending", messages[0])

    def test_cancelled_investigation_is_not_reported_as_outstanding(self):
        investigation = Investigation(
            "I085",
            self.assessment,
            "Fictional laboratory test",
            status="cancelled",
        )
        checker = DataQualityChecker(investigations=[investigation])

        self.assertEqual(checker.check_outstanding_investigations(), [])

    def test_duplicate_assessment_ids_are_reported(self):
        duplicate = FertilityAssessment(
            self.assessment.assessment_id,
            self.woman,
            date.today(),
            "open",
        )
        checker = DataQualityChecker(
            assessments=[self.assessment, duplicate],
        )

        messages = checker.check_duplicate_ids()

        self.assertEqual(len(messages), 1)
        self.assertIn("FertilityAssessment", messages[0])
        self.assertIn("A080", messages[0])

    def test_duplicate_investigation_ids_are_reported(self):
        duplicate = Investigation(
            self.investigation.investigation_id,
            self.assessment,
            "Another fictional test",
        )
        checker = DataQualityChecker(
            investigations=[self.investigation, duplicate],
        )

        messages = checker.check_duplicate_ids()

        self.assertEqual(len(messages), 1)
        self.assertIn("Investigation", messages[0])
        self.assertIn("I080", messages[0])

    def test_duplicate_appointment_ids_are_reported(self):
        duplicate = Appointment(
            self.appointment.appointment_id,
            self.woman,
            "Another fictional appointment",
        )
        checker = DataQualityChecker(
            appointments=[self.appointment, duplicate],
        )

        messages = checker.check_duplicate_ids()

        self.assertEqual(len(messages), 1)
        self.assertIn("Appointment", messages[0])
        self.assertIn("AP080", messages[0])

    def test_ids_are_not_compared_across_model_types(self):
        shared_id = "SHARED080"
        assessment = FertilityAssessment(
            shared_id,
            self.woman,
            date.today(),
            "open",
        )
        investigation = Investigation(
            shared_id,
            assessment,
            "Fictional laboratory test",
        )
        appointment = Appointment(
            shared_id,
            self.woman,
            "Fictional consultation",
            assessment=assessment,
        )
        checker = DataQualityChecker(
            assessments=[assessment],
            investigations=[investigation],
            appointments=[appointment],
        )

        self.assertEqual(checker.check_duplicate_ids(), [])

    def test_investigation_assessment_missing_from_collection_is_reported(self):
        other_woman = Woman(
            "W081",
            "Jordan Example",
            date(1990, 3, 8),
            "0711111111",
        )
        other_assessment = FertilityAssessment(
            "A081",
            other_woman,
            date.today(),
            "open",
        )
        checker = DataQualityChecker(
            assessments=[other_assessment],
            investigations=[self.investigation],
        )

        messages = checker.check_invalid_relationships()

        self.assertEqual(len(messages), 1)
        self.assertIn("Investigation", messages[0])
        self.assertIn("I080", messages[0])
        self.assertIn("assessment", messages[0])

    def test_investigation_membership_check_is_skipped_when_assessments_is_none(
        self,
    ):
        checker = DataQualityChecker(investigations=[self.investigation])

        self.assertEqual(checker.check_invalid_relationships(), [])

    def test_investigation_membership_check_runs_for_empty_assessment_list(self):
        checker = DataQualityChecker(
            assessments=[],
            investigations=[self.investigation],
        )

        messages = checker.check_invalid_relationships()

        self.assertEqual(len(messages), 1)
        self.assertIn("I080", messages[0])

    def test_appointment_woman_not_represented_by_assessment_is_reported(self):
        other_woman = Woman(
            "W082",
            "Taylor Example",
            date(1990, 6, 12),
            "0722222222",
        )
        other_assessment = FertilityAssessment(
            "A082",
            other_woman,
            date.today(),
            "open",
        )
        checker = DataQualityChecker(
            assessments=[other_assessment],
            appointments=[self.appointment],
        )

        messages = checker.check_invalid_relationships()

        self.assertEqual(len(messages), 1)
        self.assertIn("Appointment", messages[0])
        self.assertIn("AP080", messages[0])
        self.assertIn("Woman", messages[0])

    def test_appointment_model_prevents_mismatched_assessment_relationship(self):
        another_woman = Woman(
            "W083",
            "Casey Example",
            date(1992, 1, 26),
            "0733333333",
        )

        with self.assertRaises(ValueError):
            Appointment(
                "AP081",
                another_woman,
                "Fictional consultation",
                assessment=self.assessment,
            )

    def test_optional_appointment_assessment_and_date_are_not_errors(self):
        appointment = Appointment(
            "AP082",
            self.woman,
            "Fictional consultation",
        )
        checker = DataQualityChecker(
            assessments=[self.assessment],
            appointments=[appointment],
        )

        self.assertEqual(checker.check_invalid_relationships(), [])
        self.assertEqual(checker.check_data_quality(), [])

    def test_no_issues_returns_an_empty_list(self):
        completed_investigation = Investigation(
            "I086",
            self.assessment,
            "Fictional laboratory test",
            status="completed",
            result="Fictional result",
        )
        appointment = Appointment(
            "AP083",
            self.woman,
            "Fictional consultation",
            assessment=self.assessment,
        )
        checker = DataQualityChecker(
            assessments=[self.assessment],
            investigations=[completed_investigation],
            appointments=[appointment],
        )

        self.assertEqual(checker.check_data_quality(), [])

    def test_checker_does_not_modify_original_records(self):
        before = (
            self.assessment.assessment_id,
            self.assessment.status,
            self.investigation.investigation_id,
            self.investigation.status,
            self.investigation.result,
            self.appointment.appointment_id,
            self.appointment.status,
            self.appointment.notes,
        )
        checker = DataQualityChecker(
            assessments=[self.assessment],
            investigations=[self.investigation],
            appointments=[self.appointment],
        )

        checker.check_data_quality()

        after = (
            self.assessment.assessment_id,
            self.assessment.status,
            self.investigation.investigation_id,
            self.investigation.status,
            self.investigation.result,
            self.appointment.appointment_id,
            self.appointment.status,
            self.appointment.notes,
        )
        self.assertEqual(after, before)

    def test_checker_uses_copies_of_supplied_collections(self):
        other_woman = Woman(
            "W084",
            "Riley Example",
            date(1993, 10, 4),
            "0744444444",
        )
        other_assessment = FertilityAssessment(
            "A084",
            other_woman,
            date.today(),
            "open",
        )
        investigation = Investigation(
            "I087",
            other_assessment,
            "Fictional laboratory test",
            status="requested",
        )
        appointment = Appointment(
            "AP084",
            self.woman,
            "Fictional consultation",
        )
        assessment_list = [other_assessment]
        investigation_list = [investigation]
        appointment_list = [appointment]
        checker = DataQualityChecker(
            assessments=assessment_list,
            investigations=investigation_list,
            appointments=appointment_list,
        )

        assessment_list.clear()
        investigation_list.clear()
        appointment_list.clear()

        messages = checker.check_data_quality()

        self.assertTrue(any("I087" in message for message in messages))
        self.assertTrue(any("AP084" in message for message in messages))
        self.assertFalse(
            any(
                "Investigation ID 'I087' references an assessment"
                in message
                for message in messages
            )
        )


if __name__ == "__main__":
    unittest.main()
