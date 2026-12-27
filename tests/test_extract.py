"""Tests that run without an API key: the validation pass is the risky part."""

import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.extract import ExtractionError, normalise_task, parse_response
from app.timeparse import clean_date, clean_time, human_date, resolve_relative

TODAY = date(2026, 12, 27)  # a Sunday


class ParseResponseTests(unittest.TestCase):
    def test_plain_json(self):
        raw = json.dumps({"tasks": [{"title": "Call Amma", "when_date": "2026-12-28", "when_time": "09:00"}], "confidence": "high"})
        parsed = parse_response(raw, TODAY)
        self.assertEqual(len(parsed["tasks"]), 1)
        self.assertEqual(parsed["tasks"][0]["when_date"], "2026-12-28")
        self.assertEqual(parsed["confidence"], "high")

    def test_fenced_json_is_unwrapped(self):
        raw = '```json\n{"tasks": [{"title": "Pay bill"}], "confidence": "medium"}\n```'
        parsed = parse_response(raw, TODAY)
        self.assertEqual(parsed["tasks"][0]["title"], "Pay bill")

    def test_prose_around_json_is_tolerated(self):
        raw = 'Here you go:\n{"tasks": [{"title": "Call Appa"}]}\nHope that helps.'
        self.assertEqual(len(parse_response(raw, TODAY)["tasks"]), 1)

    def test_invented_date_is_dropped(self):
        raw = json.dumps({"tasks": [{"title": "Call Amma", "when_date": "2019-04-02"}]})
        self.assertIsNone(parse_response(raw, TODAY)["tasks"][0]["when_date"])

    def test_far_future_date_is_dropped(self):
        raw = json.dumps({"tasks": [{"title": "Renew passport", "when_date": "2031-01-01"}]})
        self.assertIsNone(parse_response(raw, TODAY)["tasks"][0]["when_date"])

    def test_bad_time_is_dropped_and_good_time_normalised(self):
        raw = json.dumps({"tasks": [{"title": "Gym", "when_time": "6pm"}, {"title": "Bank", "when_time": "9:5"}]})
        tasks = parse_response(raw, TODAY)["tasks"]
        self.assertIsNone(tasks[0]["when_time"])
        self.assertIsNone(tasks[1]["when_time"])

    def test_single_digit_hour_is_padded(self):
        raw = json.dumps({"tasks": [{"title": "Gym", "when_time": "9:05"}]})
        self.assertEqual(parse_response(raw, TODAY)["tasks"][0]["when_time"], "09:05")

    def test_unknown_priority_falls_back_to_normal(self):
        raw = json.dumps({"tasks": [{"title": "Standup", "priority": "URGENT!!"}]})
        self.assertEqual(parse_response(raw, TODAY)["tasks"][0]["priority"], "normal")

    def test_empty_title_is_dropped(self):
        raw = json.dumps({"tasks": [{"title": "   "}, {"title": "Real task"}]})
        tasks = parse_response(raw, TODAY)["tasks"]
        self.assertEqual([t["title"] for t in tasks], ["Real task"])

    def test_trailing_full_stop_stripped(self):
        raw = json.dumps({"tasks": [{"title": "Call Amma."}]})
        self.assertEqual(parse_response(raw, TODAY)["tasks"][0]["title"], "Call Amma")

    def test_no_tasks(self):
        parsed = parse_response('{"tasks": [], "confidence": "low"}', TODAY)
        self.assertEqual(parsed["tasks"], [])
        self.assertEqual(parsed["confidence"], "low")

    def test_missing_tasks_key_is_empty_not_an_error(self):
        self.assertEqual(parse_response('{"confidence": "low"}', TODAY)["tasks"], [])

    def test_non_json_raises(self):
        with self.assertRaises(ExtractionError):
            parse_response("I could not find any tasks in that.", TODAY)

    def test_tasks_not_a_list_raises(self):
        with self.assertRaises(ExtractionError):
            parse_response('{"tasks": "Call Amma"}', TODAY)

    def test_null_strings_become_none(self):
        task = normalise_task({"title": "Call Amma", "person": "null", "place": "None"}, TODAY)
        self.assertIsNone(task["person"])
        self.assertIsNone(task["place"])


class TimeparseTests(unittest.TestCase):
    def test_clean_date_accepts_iso(self):
        self.assertEqual(clean_date("2026-12-31", TODAY), "2026-12-31")

    def test_clean_date_rejects_garbage(self):
        for value in ["tomorrow", "31-12-2026", "", None, 20261231]:
            self.assertIsNone(clean_date(value, TODAY), value)

    def test_clean_time(self):
        self.assertEqual(clean_time("09:30"), "09:30")
        self.assertEqual(clean_time("9:30"), "09:30")
        self.assertIsNone(clean_time("24:00"))
        self.assertIsNone(clean_time("9.30"))

    def test_tomorrow(self):
        self.assertEqual(resolve_relative("tomorrow", TODAY), "2026-12-28")

    def test_weekday_is_next_occurrence(self):
        # 27 Dec 2026 is a Sunday, so "monday" is the next day and "sunday" is a week out.
        self.assertEqual(resolve_relative("monday", TODAY), "2026-12-28")
        self.assertEqual(resolve_relative("sunday", TODAY), (TODAY + timedelta(days=7)).isoformat())

    def test_tamil_words(self):
        self.assertEqual(resolve_relative("நாளை", TODAY), "2026-12-28")
        self.assertEqual(resolve_relative("இன்று", TODAY), "2026-12-27")

    def test_human_date_labels(self):
        self.assertEqual(human_date("2026-12-27"), "Today")
        self.assertEqual(human_date("2026-12-28"), "Tomorrow")
        self.assertEqual(human_date("2027-01-02"), "Sat 2 Jan")
        self.assertEqual(human_date(None), "")


class PromptTests(unittest.TestCase):
    def test_prompt_carries_today_and_weekday(self):
        from app.extract import build_messages

        messages = build_messages("நாளைக்கு call பண்ணணும்", today=TODAY)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("2026-12-27", messages[0]["content"])
        self.assertIn("Sunday", messages[0]["content"])
        self.assertIn("நாளைக்கு call பண்ணணும்", messages[1]["content"])


if __name__ == "__main__":
    unittest.main()
