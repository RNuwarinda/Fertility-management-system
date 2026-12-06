import unittest
from datetime import date, timedelta

from models.person import Person
from models.woman import Woman


class TestWoman(unittest.TestCase):
    def test_woman_is_created_with_valid_fictional_data(self):
        woman = Woman(
            "W001",
            "Casey Example",
            date(1994, 3, 5),
            "0700000000",
        )

        self.assertIsInstance(woman, Woman)

    def test_woman_is_an_instance_of_person(self):
        woman = Woman(
            "W002",
            "Jordan Example",
            date(1993, 8, 14),
            "0711111111",
        )

        self.assertIsInstance(woman, Person)

    def test_inherited_properties_return_their_values(self):
        birth_date = date(1992, 6, 21)
        woman = Woman(
            "W003",
            "Morgan Example",
            birth_date,
            "+123456789",
        )

        self.assertEqual(woman.person_id, "W003")
        self.assertEqual(woman.full_name, "Morgan Example")
        self.assertEqual(woman.date_of_birth, birth_date)
        self.assertEqual(woman.contact_number, "+123456789")

    def test_blank_or_invalid_person_ids_are_rejected(self):
        invalid_ids = [
            ("   ", ValueError),
            (None, TypeError),
        ]

        for person_id, error_type in invalid_ids:
            with self.subTest(person_id=person_id):
                with self.assertRaises(error_type):
                    Woman(
                        person_id,
                        "Riley Example",
                        date(1990, 2, 10),
                        "0722222222",
                    )

    def test_blank_name_is_rejected(self):
        with self.assertRaises(ValueError):
            Woman(
                "W004",
                "  ",
                date(1990, 2, 10),
                "0722222222",
            )

    def test_blank_contact_number_is_rejected(self):
        with self.assertRaises(ValueError):
            Woman(
                "W005",
                "Riley Example",
                date(1990, 2, 10),
                "  ",
            )

    def test_future_date_of_birth_is_rejected(self):
        future_date = date.today() + timedelta(days=1)

        with self.assertRaises(ValueError):
            Woman(
                "W006",
                "Riley Example",
                future_date,
                "0722222222",
            )

    def test_incorrect_data_types_are_rejected(self):
        invalid_arguments = [
            ("W007", None, date(1990, 2, 10), "0722222222"),
            ("W008", "Riley Example", "1990-02-10", "0722222222"),
            ("W009", "Riley Example", date(1990, 2, 10), 722222222),
        ]

        for arguments in invalid_arguments:
            with self.subTest(arguments=arguments):
                with self.assertRaises(TypeError):
                    Woman(*arguments)


if __name__ == "__main__":
    unittest.main()
