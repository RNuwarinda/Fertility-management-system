import unittest
from datetime import date, timedelta

from models.person import Person


class TestPerson(unittest.TestCase):
    def test_person_is_created_with_valid_fictional_data(self):
        birth_date = date(1992, 4, 12)

        person = Person(
            "TEST001",
            "Alex Example",
            birth_date,
            "0700000000",
        )

        self.assertEqual(person.person_id, "TEST001")
        self.assertEqual(person.full_name, "Alex Example")
        self.assertEqual(person.date_of_birth, birth_date)
        self.assertEqual(person.contact_number, "0700000000")

    def test_surrounding_spaces_are_trimmed_from_text_fields(self):
        person = Person(
            "  TEST002  ",
            "  Taylor Example  ",
            date(1991, 6, 8),
            "  +123456789  ",
        )

        self.assertEqual(person.person_id, "TEST002")
        self.assertEqual(person.full_name, "Taylor Example")
        self.assertEqual(person.contact_number, "+123456789")

    def test_blank_person_id_raises_value_error(self):
        with self.assertRaises(ValueError):
            Person("   ", "Alex Example", date(1992, 4, 12), "0700000000")

    def test_blank_full_name_raises_value_error(self):
        with self.assertRaises(ValueError):
            Person("TEST003", "  ", date(1992, 4, 12), "0700000000")

    def test_blank_contact_number_raises_value_error(self):
        with self.assertRaises(ValueError):
            Person("TEST004", "Alex Example", date(1992, 4, 12), "  ")

    def test_future_date_of_birth_raises_value_error(self):
        future_date = date.today() + timedelta(days=1)

        with self.assertRaises(ValueError):
            Person("TEST005", "Alex Example", future_date, "0700000000")

    def test_incorrect_field_types_raise_type_error(self):
        invalid_arguments = [
            (123, "Alex Example", date(1992, 4, 12), "0700000000"),
            ("TEST006", None, date(1992, 4, 12), "0700000000"),
            ("TEST007", "Alex Example", "1992-04-12", "0700000000"),
            ("TEST008", "Alex Example", date(1992, 4, 12), 700000000),
        ]

        for arguments in invalid_arguments:
            with self.subTest(arguments=arguments):
                with self.assertRaises(TypeError):
                    Person(*arguments)

    def test_public_properties_are_read_only(self):
        person = Person(
            "TEST009",
            "Alex Example",
            date(1992, 4, 12),
            "0700000000",
        )

        for property_name in (
            "person_id",
            "full_name",
            "date_of_birth",
            "contact_number",
        ):
            with self.subTest(property_name=property_name):
                with self.assertRaises(AttributeError):
                    setattr(person, property_name, "changed")


if __name__ == "__main__":
    unittest.main()
