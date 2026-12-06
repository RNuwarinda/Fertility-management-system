import unittest
from datetime import date, datetime, timedelta

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.woman import Woman


class TestAppointment(unittest.TestCase):
    def setUp(self):
        self.woman = Woman(
            "W060",
            "Skyler Example",
            date(1994, 2, 11),
            "0700000000",
        )
        self.assessment = FertilityAssessment(
            "A060",
            self.woman,
            date.today(),
            "open",
        )
        self.appointment = Appointment(
            "AP060",
            self.woman,
            "Fictional consultation",
            status="scheduled",
            notes="Fictional scheduling note",
        )

    def test_valid_appointment_can_be_created(self):
        self.assertIsInstance(self.appointment, Appointment)
        self.assertEqual(self.appointment.appointment_id, "AP060")
        self.assertEqual(self.appointment.purpose, "Fictional consultation")
        self.assertEqual(self.appointment.status, "scheduled")
        self.assertEqual(self.appointment.notes, "Fictional scheduling note")

    def test_appointment_stores_the_supplied_woman(self):
        self.assertIs(self.appointment.woman, self.woman)

    def test_appointment_can_link_the_woman_and_assessment(self):
        appointment = Appointment(
            "AP061",
            self.woman,
            "Fictional assessment review",
            assessment=self.assessment,
        )

        self.assertIs(appointment.woman, self.woman)
        self.assertIs(appointment.assessment, self.assessment)

    def test_assessment_is_optional(self):
        self.assertIsNone(self.appointment.assessment)

    def test_none_appointment_date_is_accepted(self):
        self.assertIsNone(self.appointment.appointment_date)

    def test_past_and_future_appointment_dates_are_accepted(self):
        appointment_dates = (
            date.today() - timedelta(days=1),
            date.today() + timedelta(days=1),
        )

        for appointment_date in appointment_dates:
            with self.subTest(appointment_date=appointment_date):
                appointment = Appointment(
                    "AP062",
                    self.woman,
                    "Fictional appointment",
                    appointment_date=appointment_date,
                )
                self.assertEqual(appointment.appointment_date, appointment_date)

    def test_datetime_value_is_rejected_as_appointment_date(self):
        with self.assertRaises(TypeError):
            Appointment(
                "AP063",
                self.woman,
                "Fictional appointment",
                appointment_date=datetime.now(),
            )

    def test_blank_appointment_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            Appointment(
                "  ",
                self.woman,
                "Fictional appointment",
            )

    def test_non_string_appointment_id_raises_type_error(self):
        with self.assertRaises(TypeError):
            Appointment(
                64,
                self.woman,
                "Fictional appointment",
            )

    def test_invalid_woman_object_raises_type_error(self):
        with self.assertRaises(TypeError):
            Appointment(
                "AP064",
                "not a Woman",
                "Fictional appointment",
            )

    def test_blank_purpose_raises_value_error(self):
        with self.assertRaises(ValueError):
            Appointment(
                "AP065",
                self.woman,
                "   ",
            )

    def test_non_string_purpose_raises_type_error(self):
        with self.assertRaises(TypeError):
            Appointment(
                "AP066",
                self.woman,
                None,
            )

    def test_invalid_assessment_object_raises_type_error(self):
        with self.assertRaises(TypeError):
            Appointment(
                "AP067",
                self.woman,
                "Fictional appointment",
                assessment="not an assessment",
            )

    def test_assessment_for_a_different_woman_raises_value_error(self):
        another_woman = Woman(
            "W061",
            "Harper Example",
            date(1990, 8, 23),
            "0711111111",
        )

        with self.assertRaises(ValueError):
            Appointment(
                "AP068",
                another_woman,
                "Fictional appointment",
                assessment=self.assessment,
            )

    def test_unsupported_status_raises_value_error(self):
        with self.assertRaises(ValueError):
            Appointment(
                "AP069",
                self.woman,
                "Fictional appointment",
                status="unknown",
            )

    def test_surrounding_whitespace_in_status_is_trimmed(self):
        appointment = Appointment(
            "AP070",
            self.woman,
            "Fictional appointment",
            status="  confirmed  ",
        )

        self.assertEqual(appointment.status, "confirmed")

    def test_non_string_notes_raise_type_error(self):
        with self.assertRaises(TypeError):
            Appointment(
                "AP071",
                self.woman,
                "Fictional appointment",
                notes=123,
            )

    def test_surrounding_whitespace_in_notes_is_trimmed(self):
        appointment = Appointment(
            "AP072",
            self.woman,
            "Fictional appointment",
            notes="  Fictional note  ",
        )

        self.assertEqual(appointment.notes, "Fictional note")

    def test_empty_notes_are_accepted(self):
        appointment = Appointment(
            "AP073",
            self.woman,
            "Fictional appointment",
        )

        self.assertEqual(appointment.notes, "")

    def test_public_properties_cannot_be_reassigned(self):
        for property_name in (
            "appointment_id",
            "woman",
            "purpose",
            "assessment",
            "appointment_date",
            "status",
            "notes",
        ):
            with self.subTest(property_name=property_name):
                with self.assertRaises(AttributeError):
                    setattr(self.appointment, property_name, "changed")


if __name__ == "__main__":
    unittest.main()
