import unittest
from datetime import date, datetime, timedelta

from models.fertility_assessment import FertilityAssessment
from models.woman import Woman


class TestFertilityAssessment(unittest.TestCase):
    def setUp(self):
        self.woman = Woman(
            "W020",
            "Jamie Example",
            date(1993, 7, 16),
            "0700000000",
        )
        self.assessment_date = date(2025, 3, 12)
        self.assessment = FertilityAssessment(
            "A020",
            self.woman,
            self.assessment_date,
            "open",
            "Initial fictional consultation",
        )

    def test_valid_assessment_can_be_created(self):
        self.assertIsInstance(self.assessment, FertilityAssessment)
        self.assertEqual(self.assessment.assessment_id, "A020")
        self.assertEqual(self.assessment.assessment_date, self.assessment_date)
        self.assertEqual(self.assessment.status, "open")
        self.assertEqual(
            self.assessment.notes,
            "Initial fictional consultation",
        )

    def test_assessment_stores_the_exact_woman_object(self):
        self.assertIs(self.assessment.woman, self.woman)

    def test_two_assessments_can_reference_the_same_woman(self):
        another_assessment = FertilityAssessment(
            "A021",
            self.woman,
            date(2025, 6, 18),
            "in_progress",
        )

        self.assertIs(self.assessment.woman, self.woman)
        self.assertIs(another_assessment.woman, self.woman)
        self.assertIsNot(self.assessment, another_assessment)

    def test_assessment_id_surrounding_whitespace_is_trimmed(self):
        assessment = FertilityAssessment(
            "  A022  ",
            self.woman,
            self.assessment_date,
            "open",
        )

        self.assertEqual(assessment.assessment_id, "A022")

    def test_blank_assessment_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            FertilityAssessment(
                "   ",
                self.woman,
                self.assessment_date,
                "open",
            )

    def test_non_woman_value_raises_type_error(self):
        with self.assertRaises(TypeError):
            FertilityAssessment(
                "A023",
                "not a Woman",
                self.assessment_date,
                "open",
            )

    def test_datetime_assessment_date_raises_type_error(self):
        with self.assertRaises(TypeError):
            FertilityAssessment(
                "A024",
                self.woman,
                datetime(2025, 3, 12, 9, 30),
                "open",
            )

    def test_future_assessment_date_raises_value_error(self):
        future_date = date.today() + timedelta(days=1)

        with self.assertRaises(ValueError):
            FertilityAssessment(
                "A025",
                self.woman,
                future_date,
                "open",
            )

    def test_invalid_workflow_status_raises_value_error(self):
        with self.assertRaises(ValueError):
            FertilityAssessment(
                "A026",
                self.woman,
                self.assessment_date,
                "unknown",
            )

    def test_valid_status_surrounding_whitespace_is_trimmed(self):
        assessment = FertilityAssessment(
            "A027",
            self.woman,
            self.assessment_date,
            "  follow_up_required  ",
        )

        self.assertEqual(assessment.status, "follow_up_required")

    def test_non_string_notes_raise_type_error(self):
        with self.assertRaises(TypeError):
            FertilityAssessment(
                "A028",
                self.woman,
                self.assessment_date,
                "open",
                notes=123,
            )

    def test_notes_surrounding_whitespace_is_trimmed(self):
        assessment = FertilityAssessment(
            "A029",
            self.woman,
            self.assessment_date,
            "open",
            notes="  Follow-up information recorded.  ",
        )

        self.assertEqual(assessment.notes, "Follow-up information recorded.")

    def test_public_properties_cannot_be_reassigned(self):
        for property_name in (
            "assessment_id",
            "woman",
            "assessment_date",
            "status",
            "notes",
        ):
            with self.subTest(property_name=property_name):
                with self.assertRaises(AttributeError):
                    setattr(self.assessment, property_name, "changed")


if __name__ == "__main__":
    unittest.main()
