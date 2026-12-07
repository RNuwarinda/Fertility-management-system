import unittest
from datetime import date

from models.appointment import Appointment
from models.fertility_assessment import FertilityAssessment
from models.investigation import Investigation
from models.woman import Woman
from services.journey_tracker import JourneyTracker


class TestJourneyTracker(unittest.TestCase):
    def setUp(self):
        self.woman = Woman(
            "W-JOURNEY-01",
            "Fictional Journey Person",
            date(1985, 6, 12),
            "0700000000",
        )
        self.assessment = FertilityAssessment(
            "A-JOURNEY-01",
            self.woman,
            date(2025, 2, 10),
            "in_progress",
        )
        self.investigation = Investigation(
            "I-JOURNEY-01",
            self.assessment,
            "Fictional laboratory test",
            date(2025, 2, 18),
            "completed",
            "Fictional recorded result",
        )
        self.appointment = Appointment(
            "AP-JOURNEY-01",
            self.woman,
            "Administrative follow-up",
            self.assessment,
            date(2025, 3, 5),
            "missed",
        )

    def test_timeline_includes_undated_profile_and_chronological_records(self):
        tracker = JourneyTracker(
            self.woman,
            [self.assessment],
            [self.investigation],
            [self.appointment],
        )

        timeline = tracker.get_timeline()

        self.assertEqual(timeline[0].record_type, "Woman")
        self.assertIsNone(timeline[0].event_date)
        dated_events = [
            event for event in timeline if event.event_date is not None
        ]
        self.assertEqual(
            [event.event_date for event in dated_events],
            [date(2025, 2, 10), date(2025, 2, 18), date(2025, 3, 5)],
        )

    def test_result_event_does_not_invent_a_result_entry_date(self):
        tracker = JourneyTracker(
            self.woman,
            [self.assessment],
            [self.investigation],
            [self.appointment],
        )

        result_event = next(
            event
            for event in tracker.get_timeline()
            if event.record_type == "Investigation result"
        )

        self.assertIsNone(result_event.event_date)
        self.assertIn("entry date is not stored", result_event.details)

    def test_records_for_other_women_are_not_included(self):
        other_woman = Woman(
            "W-JOURNEY-02",
            "Another Fictional Person",
            date(1988, 3, 4),
            "0700000001",
        )
        other_assessment = FertilityAssessment(
            "A-JOURNEY-02",
            other_woman,
            date(2025, 2, 12),
            "open",
        )
        other_investigation = Investigation(
            "I-JOURNEY-02",
            other_assessment,
            "Another fictional test",
        )
        other_appointment = Appointment(
            "AP-JOURNEY-02",
            other_woman,
            "Another fictional purpose",
        )
        tracker = JourneyTracker(
            self.woman,
            [self.assessment, other_assessment],
            [self.investigation, other_investigation],
            [self.appointment, other_appointment],
        )

        record_ids = {event.record_id for event in tracker.get_timeline()}

        self.assertIn("A-JOURNEY-01", record_ids)
        self.assertIn("I-JOURNEY-01", record_ids)
        self.assertIn("AP-JOURNEY-01", record_ids)
        self.assertNotIn("A-JOURNEY-02", record_ids)
        self.assertNotIn("I-JOURNEY-02", record_ids)
        self.assertNotIn("AP-JOURNEY-02", record_ids)

    def test_outstanding_follow_ups_include_only_active_statuses(self):
        requested_investigation = Investigation(
            "I-JOURNEY-02",
            self.assessment,
            "Another fictional test",
            status="requested",
        )
        scheduled_appointment = Appointment(
            "AP-JOURNEY-02",
            self.woman,
            "Fictional scheduled review",
            status="scheduled",
        )
        completed_appointment = Appointment(
            "AP-JOURNEY-03",
            self.woman,
            "Fictional completed review",
            status="completed",
        )
        tracker = JourneyTracker(
            self.woman,
            [self.assessment],
            [self.investigation, requested_investigation],
            [self.appointment, scheduled_appointment, completed_appointment],
        )

        follow_ups = tracker.get_outstanding_follow_ups()

        self.assertEqual(
            {event.record_id for event in follow_ups},
            {"I-JOURNEY-02", "AP-JOURNEY-01", "AP-JOURNEY-02"},
        )

    def test_unrecorded_stages_are_reported_without_marking_them_required(self):
        tracker = JourneyTracker(self.woman)

        self.assertEqual(
            tracker.get_unrecorded_stages(),
            [
                "Fertility assessment",
                "Investigation",
                "Appointment",
            ],
        )
        self.assertEqual(len(tracker.get_timeline()), 1)

    def test_invalid_collection_types_raise_type_error(self):
        with self.assertRaises(TypeError):
            JourneyTracker(self.woman, assessments=(self.assessment,))


if __name__ == "__main__":
    unittest.main()
