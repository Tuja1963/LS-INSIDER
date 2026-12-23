import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from bot import collect, source_label, weekly_window

TZ = ZoneInfo("Europe/Berlin")


class WeeklyWindowTests(unittest.TestCase):
    def test_wednesday_preview_uses_current_gta_week(self):
        now = datetime(2026, 12, 23, 12, 0, tzinfo=TZ)
        start, end = weekly_window(now)
        self.assertEqual(start, datetime(2026, 12, 17, 0, 0, tzinfo=TZ))
        self.assertEqual(end, datetime(2026, 12, 24, 0, 0, tzinfo=TZ))

    def test_thursday_starts_new_gta_week(self):
        now = datetime(2026, 12, 24, 12, 0, tzinfo=TZ)
        start, end = weekly_window(now)
        self.assertEqual(start, datetime(2026, 12, 24, 0, 0, tzinfo=TZ))
        self.assertEqual(end, datetime(2026, 12, 31, 0, 0, tzinfo=TZ))


class CollectionTests(unittest.TestCase):
    def test_same_item_from_two_sources_is_merged(self):
        text = "2x GTA$ and RP on selected activities"
        sources = [
            {"name": "Rockstar Newswire", "blocks": [
                {"text": text, "context": ["Rockstar Newswire"], "preview": False}
            ]},
            {"name": "GTA BOOM", "blocks": [
                {"text": text, "context": ["Weekly Bonuses"], "preview": False}
            ]},
        ]

        items, _ = collect(sources)
        self.assertEqual(len(items), 1)
        entry = next(iter(items.values()))
        self.assertEqual(set(entry["sources"]), {"Rockstar Newswire", "GTA BOOM"})

    def test_preview_item_is_also_kept_in_full_collection(self):
        text = "Free vehicle arriving this week"
        sources = [{"name": "GTA BOOM", "blocks": [
            {"text": text, "context": ["Upcoming Bonuses"], "preview": True}
        ]}]

        items, preview = collect(sources)
        self.assertEqual(len(preview), 1)
        self.assertEqual(len(items), 1)

    def test_official_source_label_does_not_claim_fan_confirmation(self):
        self.assertEqual(source_label(["Rockstar Newswire"]), "Rockstar offiziell")
        self.assertEqual(
            source_label(["Rockstar Newswire", "GTA BOOM"]),
            "Rockstar offiziell | ergänzt durch GTA BOOM",
        )


if __name__ == "__main__":
    unittest.main()
