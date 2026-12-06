import unittest
from datetime import date, datetime, timedelta

from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman


class TestInvestigation(unittest.TestCase):
    def setUp(self):
        self.woman = Woman(
            "W040",
            "Robin Example",
            date(1992, 9, 17),
            "0700000000",
        )
        self.assessment = FertilityAssessment(
            "A040",
            self.woman,
            date.today(),
            "open",
        )
        self.investigation = Investigation(
            "I040",
            self.assessment,
            "Fictional laboratory test",
        )

    def test_valid_investigation_can_be_created(self):
        self.assertIsInstance(self.investigation, Investigation)
        self.assertEqual(self.investigation.investigation_id, "I040")
        self.assertEqual(
            self.investigation.investigation_name,
            "Fictional laboratory test",
        )
        self.assertEqual(self.investigation.status, "requested")
        self.assertEqual(self.investigation.result, "")

    def test_investigation_stores_exact_assessment_object(self):
        self.assertIs(self.investigation.assessment, self.assessment)

    def test_linked_assessment_provides_the_correct_woman(self):
        self.assertIs(self.investigation.assessment.woman, self.woman)

    def test_none_investigation_date_is_accepted(self):
        self.assertIsNone(self.investigation.investigation_date)

    def test_valid_investigation_date_is_accepted(self):
        investigation = Investigation(
            "I041",
            self.assessment,
            "Fictional imaging record",
            investigation_date=date.today(),
        )

        self.assertEqual(investigation.investigation_date, date.today())

    def test_datetime_value_is_rejected_as_investigation_date(self):
        with self.assertRaises(TypeError):
            Investigation(
                "I042",
                self.assessment,
                "Fictional laboratory test",
                investigation_date=datetime.now(),
            )

    def test_future_investigation_date_raises_value_error(self):
        future_date = date.today() + timedelta(days=1)

        with self.assertRaises(ValueError):
            Investigation(
                "I043",
                self.assessment,
                "Fictional laboratory test",
                investigation_date=future_date,
            )

    def test_blank_investigation_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            Investigation(
                "   ",
                self.assessment,
                "Fictional laboratory test",
            )

    def test_non_string_investigation_id_raises_type_error(self):
        with self.assertRaises(TypeError):
            Investigation(
                404,
                self.assessment,
                "Fictional laboratory test",
            )

    def test_non_assessment_object_raises_type_error(self):
        with self.assertRaises(TypeError):
            Investigation(
                "I044",
                "not an assessment",
                "Fictional laboratory test",
            )

    def test_blank_investigation_name_raises_value_error(self):
        with self.assertRaises(ValueError):
            Investigation(
                "I045",
                self.assessment,
                "   ",
            )

    def test_non_string_investigation_name_raises_type_error(self):
        with self.assertRaises(TypeError):
            Investigation(
                "I046",
                self.assessment,
                None,
            )

    def test_unsupported_status_raises_value_error(self):
        with self.assertRaises(ValueError):
            Investigation(
                "I047",
                self.assessment,
                "Fictional laboratory test",
                status="unknown",
            )

    def test_surrounding_whitespace_in_status_is_trimmed(self):
        investigation = Investigation(
            "I048",
            self.assessment,
            "Fictional laboratory test",
            status="  pending  ",
        )

        self.assertEqual(investigation.status, "pending")

    def test_non_string_result_raises_type_error(self):
        with self.assertRaises(TypeError):
            Investigation(
                "I049",
                self.assessment,
                "Fictional laboratory test",
                result=123,
            )

    def test_surrounding_whitespace_in_result_is_trimmed(self):
        investigation = Investigation(
            "I050",
            self.assessment,
            "Fictional laboratory test",
            result="  Fictional result recorded  ",
        )

        self.assertEqual(investigation.result, "Fictional result recorded")

    def test_empty_result_is_accepted(self):
        self.assertEqual(self.investigation.result, "")

    def test_public_properties_cannot_be_reassigned(self):
        for property_name in (
            "investigation_id",
            "assessment",
            "investigation_name",
            "investigation_date",
            "status",
            "result",
        ):
            with self.subTest(property_name=property_name):
                with self.assertRaises(AttributeError):
                    setattr(self.investigation, property_name, "changed")


if __name__ == "__main__":
    unittest.main()
