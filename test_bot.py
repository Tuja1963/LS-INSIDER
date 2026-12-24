import unittest
from unittest.mock import Mock, patch
from datetime import datetime
from zoneinfo import ZoneInfo

from bot import classify, collect, fetch_rockstar_posts, get_weekly_source, is_gta_online_post, is_preview_content, parse_rockstar_date, parse_source_window, weekly_window, ROCKSTAR_MAX_POSTS

TZ = ZoneInfo("Europe/Berlin")


class WeeklyWindowTests(unittest.TestCase):
    def test_christmas_rotation_starts_on_december_23(self):
        start, end = weekly_window(datetime(2026, 12, 24, 12, 0, tzinfo=TZ))
        self.assertEqual(start, datetime(2026, 12, 23, 0, 0, tzinfo=TZ))
        self.assertEqual(end, datetime(2026, 12, 30, 0, 0, tzinfo=TZ))

    def test_new_year_rotation_starts_on_december_30(self):
        start, end = weekly_window(datetime(2026, 12, 31, 12, 0, tzinfo=TZ))
        self.assertEqual(start, datetime(2026, 12, 30, 0, 0, tzinfo=TZ))
        self.assertEqual(end, datetime(2027, 1, 7, 0, 0, tzinfo=TZ))

    def test_normal_thursday_starts_new_week(self):
        start, end = weekly_window(datetime(2027, 1, 7, 12, 0, tzinfo=TZ))
        self.assertEqual(start, datetime(2027, 1, 7, 0, 0, tzinfo=TZ))
        self.assertEqual(end, datetime(2027, 1, 14, 0, 0, tzinfo=TZ))



class SourceWindowTests(unittest.TestCase):
    def test_current_explicit_date_range_is_parsed(self):
        window = parse_source_window(
            "GTA Online Weekly Update: December 23, 2026 – December 29, 2026",
            datetime(2026, 12, 24, 12, 0, tzinfo=TZ),
        )
        self.assertEqual(
            window,
            (
                datetime(2026, 12, 23, 0, 0, tzinfo=TZ),
                datetime(2026, 12, 30, 0, 0, tzinfo=TZ),
            ),
        )

    def test_expired_date_range_is_rejected(self):
        window = parse_source_window(
            "GTA Online Weekly Update: December 17, 2026 – December 22, 2026",
            datetime(2026, 12, 24, 12, 0, tzinfo=TZ),
        )
        self.assertIsNone(window)

    def test_current_dated_gtabase_title_confirms_current_week(self):
        window = parse_source_window(
            "GTA Online Weekly Update (December 24, 2026), Bonuses & Discounts",
            datetime(2026, 12, 24, 12, 0, tzinfo=TZ),
        )
        self.assertEqual(
            window,
            (
                datetime(2026, 12, 23, 0, 0, tzinfo=TZ),
                datetime(2026, 12, 30, 0, 0, tzinfo=TZ),
            ),
        )

    def test_old_dated_gtabase_title_is_rejected(self):
        window = parse_source_window(
            "GTA Online Weekly Update (December 23, 2026), Bonuses & Discounts",
            datetime(2026, 12, 24, 12, 0, tzinfo=TZ),
        )
        self.assertIsNone(window)

    def test_unrelated_or_ambiguous_dates_are_rejected(self):
        window = parse_source_window(
            "Latest news updated December 23, 2026",
            datetime(2026, 12, 24, 12, 0, tzinfo=TZ),
        )
        self.assertIsNone(window)

class RockstarBatchFetchTests(unittest.TestCase):
    @patch("bot.requests.post")
    def test_requests_large_newsire_batch_without_page_parameter(self, post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "data": {"posts": {"results": [{"title": "GTA Online update"}]}}
        }
        post.return_value = response

        posts, last_response = fetch_rockstar_posts()

        self.assertEqual(len(posts), 1)
        self.assertIs(last_response, response)
        post.assert_called_once()
        variables = post.call_args.kwargs["json"]["variables"]
        self.assertEqual(variables["locale"], "en_us")
        self.assertEqual(variables["limit"], ROCKSTAR_MAX_POSTS)
        self.assertNotIn("page", variables)
        self.assertNotIn("$page", post.call_args.kwargs["json"]["query"])

    @patch("bot.requests.post")
    def test_rejects_graphql_errors(self, post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"errors": [{"message": "bad query"}]}
        post.return_value = response

        with self.assertRaises(RuntimeError):
            fetch_rockstar_posts()

    @patch("bot.requests.post")
    def test_rejects_missing_results_list(self, post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"data": {"posts": {}}}
        post.return_value = response

        with self.assertRaises(RuntimeError):
            fetch_rockstar_posts()


class RockstarGameFilterTests(unittest.TestCase):
    def test_accepts_explicit_gta_online_title(self):
        self.assertTrue(is_gta_online_post("GTA Online Weekly Update"))

    def test_accepts_gta_online_slug_when_title_is_generic(self):
        self.assertTrue(is_gta_online_post("Weekly Update", "/gta-online/news/example"))

    def test_rejects_gta_plus_without_gta_online_reference(self):
        self.assertFalse(is_gta_online_post("GTA+ Members Get New Benefits"))

    def test_rejects_gta_vi(self):
        self.assertFalse(is_gta_online_post("Grand Theft Auto VI Trailer"))

    def test_rejects_red_dead(self):
        self.assertFalse(is_gta_online_post("Red Dead Online Update"))


class RockstarDateTests(unittest.TestCase):
    def test_rockstar_date_format_is_parsed(self):
        parsed = parse_rockstar_date("12/23/26, 3:00 PM")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.year, 2026)
        self.assertEqual(parsed.month, 12)
        self.assertEqual(parsed.day, 23)

    def test_rockstar_display_date_keeps_timezone_unknown(self):
        parsed = parse_rockstar_date("12/23/26, 3:00 PM")
        self.assertIsNone(parsed.tzinfo)

    def test_iso_date_with_timezone_is_parsed(self):
        parsed = parse_rockstar_date("2026-12-23T15:00:00Z")
        self.assertIsNotNone(parsed.tzinfo)
        self.assertEqual(parsed.hour, 16)

    def test_iso_date_without_timezone_stays_naive(self):
        parsed = parse_rockstar_date("2026-12-23T15:00:00")
        self.assertIsNone(parsed.tzinfo)

    def test_invalid_date_is_ignored(self):
        self.assertIsNone(parse_rockstar_date("not a date"))


class SourcePriorityTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 24, 12, 0, tzinfo=TZ)
        self.current_window = weekly_window(self.now)

    def test_gtabase_is_not_loaded_when_gta_boom_has_current_window(self):
        fetch_page = Mock(return_value={
            "name": "GTA BOOM",
            "blocks": [],
            "window": self.current_window,
        })
        result = get_weekly_source(fetch_page, now=self.now)
        self.assertEqual(result["name"], "GTA BOOM")
        fetch_page.assert_called_once_with(
            "GTA BOOM",
            "https://www.gtaboom.com/gta-online-weekly-updates",
        )

    def test_gtabase_is_used_when_gta_boom_fails(self):
        fetch_page = Mock(side_effect=[
            None,
            {
                "name": "GTABase",
                "blocks": [],
                "window": self.current_window,
            },
        ])
        result = get_weekly_source(fetch_page, now=self.now)
        self.assertEqual(result["name"], "GTABase")
        self.assertEqual(fetch_page.call_count, 2)
        fetch_page.assert_any_call(
            "GTABase",
            "https://www.gtabase.com/gta-online/weekly-update-bonuses-discounts",
        )

    def test_stale_weekly_page_is_rejected(self):
        stale_window = (
            datetime(2026, 12, 17, 0, 0, tzinfo=TZ),
            datetime(2026, 12, 23, 0, 0, tzinfo=TZ),
        )
        fetch_page = Mock(side_effect=[
            {"name": "GTA BOOM", "blocks": [], "window": stale_window},
            {"name": "GTABase", "blocks": [], "window": stale_window},
        ])
        result = get_weekly_source(fetch_page, now=self.now)
        self.assertIsNone(result)
        self.assertEqual(fetch_page.call_count, 2)


class PreviewContentTests(unittest.TestCase):
    def test_editorial_disclaimer_is_not_a_preview(self):
        self.assertFalse(is_preview_content(
            "Individual dates and payout rates are not confirmed."
        ))

    def test_confirmed_announcement_remains_a_preview(self):
        self.assertTrue(is_preview_content(
            "GTA Online: New bonuses coming this week"
        ))


class EditorialNoiseTests(unittest.TestCase):
    def test_generic_page_intro_is_rejected(self):
        from bot import is_editorial_noise
        self.assertTrue(is_editorial_noise(
            "On this page, you can always stay up to date with the latest GTA Online weekly update."
        ))

    def test_navigation_heading_is_rejected(self):
        from bot import is_editorial_noise
        self.assertTrue(is_editorial_noise("GTA$ & RP Bonuses"))

    def test_short_fragment_is_rejected(self):
        from bot import is_editorial_noise
        self.assertTrue(is_editorial_noise("Main Info"))

    def test_real_offer_is_not_editorial_noise(self):
        from bot import is_editorial_noise
        self.assertFalse(is_editorial_noise("Pizza This... pays 5x GTA$ and RP this week."))

    def test_heading_context_does_not_turn_generic_text_into_bonus(self):
        self.assertIsNone(classify(
            "Complete selected missions to earn extra rewards.",
            ["Rockstar Newswire", "GTA Online Weekly Update", "Weekly Bonuses"],
        ))


class ClassificationContextTests(unittest.TestCase):
    def test_rockstar_section_heading_classifies_article_paragraph(self):
        category = classify(
            "Complete selected missions to earn extra rewards.",
            ["Rockstar Newswire", "GTA Online Weekly Update", "Weekly Bonuses"],
        )
        self.assertEqual(category, "💰 Boni und GTA$ / RP")


class CollectionTests(unittest.TestCase):
    def test_preview_item_is_also_kept_in_main_collection(self):
        sources = [{
            "name": "Rockstar Newswire",
            "blocks": [{
                "text": "GTA Online: New bonuses coming this week",
                "context": ["Rockstar Newswire"],
                "preview": True,
                "url": "https://www.rockstargames.com/newswire/example",
            }],
        }]
        items, previews = collect(sources)
        self.assertTrue(previews)
        self.assertTrue(items)

    def test_preview_disclaimer_is_not_collected(self):
        sources = [{
            "name": "GTA BOOM",
            "blocks": [{
                "text": "Individual dates and payout rates are not confirmed.",
                "context": ["Announced Boosts"],
                "preview": True,
            }],
        }]
        items, previews = collect(sources)
        self.assertFalse(previews)

    def test_identical_text_from_two_sources_is_deduplicated(self):
        text = "Double GTA$ on selected missions this week"
        sources = [
            {"name": "Rockstar Newswire", "blocks": [
                {"text": text, "context": [], "preview": False}
            ]},
            {"name": "GTA BOOM", "blocks": [
                {"text": text, "context": [], "preview": False}
            ]},
        ]
        items, _ = collect(sources)
        self.assertEqual(len(items), 1)
        entry = next(iter(items.values()))
        self.assertEqual(set(entry["sources"]), {"Rockstar Newswire", "GTA BOOM"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
