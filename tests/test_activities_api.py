"""API-first activities: core_courseformat_get_state conversion, opens/due merge from the course page,
and the HTML-scraper fallback. No network."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_activities_api.py
from tests import support
from kntu import common
from kntu.vc import VC, state_activities, merge_activity_dates


class Resp:
    def __init__(self, text):
        self.text = text


class TestStateActivities(unittest.TestCase):
    def test_kntu_fixture(self):
        acts, room_cms = state_activities(support.fixture_json("kntu_state.json"))
        self.assertEqual(len(acts), 12)                          # 13 cms minus the adobeconnect room
        self.assertEqual([(r["cmid"], r["mod"]) for r in room_cms], [(217, "adobeconnect")])
        self.assertEqual([a["cmid"] for a in acts][:3], [4294, 3793, 4571])   # cm order, room excluded
        mods = [a["mod"] for a in acts]
        self.assertEqual((mods.count("assign"), mods.count("resource"), mods.count("url")), (7, 4, 1))
        hw1 = acts[1]
        self.assertEqual(hw1["name"], "HW 1")
        self.assertTrue(hw1["url"].endswith("id=3793"))
        self.assertEqual(set(hw1), {"cmid", "mod", "name", "url", "opens", "due"})   # same keys as the scraper
        self.assertTrue(all(a["opens"] is None and a["due"] is None for a in acts))  # dates merged later

    def test_skips_label_invisible_and_broken(self):
        state = {"cm": [
            {"id": "1", "module": "label", "name": "note", "uservisible": True},
            {"id": "2", "module": "assign", "name": "hidden", "uservisible": False},
            {"id": "oops", "module": "assign", "name": "bad id"},
            {"id": 3, "module": "assign", "name": "kept"},
        ]}
        acts, rooms = state_activities(state)
        self.assertEqual([a["cmid"] for a in acts], [3])
        self.assertEqual(rooms, [])

    def test_empty_and_missing_cm(self):
        self.assertEqual(state_activities({}), ([], []))
        self.assertEqual(state_activities({"cm": []}), ([], []))

    def test_state_as_json_string_or_bytes(self):
        """The real API answers with the state as a JSON string, not an object — same result either way."""
        text = support.fixture("kntu_state.json")
        parsed = json.loads(text)
        self.assertEqual(state_activities(text), state_activities(parsed))
        self.assertEqual(state_activities(text.encode("utf-8")), state_activities(parsed))


class TestMergeActivityDates(unittest.TestCase):
    def test_merge_by_data_id(self):
        soup = support.fixture_soup("course_page_dates.html")
        acts = [{"cmid": 3793, "opens": None, "due": None},
                {"cmid": 4571, "opens": None, "due": None},
                {"cmid": 9999, "opens": None, "due": None}]
        merge_activity_dates(soup, acts)
        self.assertEqual(acts[0]["opens"], common.parse_fa_datetime("20 مهر 1405، 11:59 عصر"))
        self.assertEqual(acts[0]["due"], common.parse_fa_datetime("27 مهر 1405، 23:59 عصر"))
        self.assertEqual((acts[1]["opens"], acts[1]["due"]), (None, None))    # no dates block: stays empty
        self.assertEqual((acts[2]["opens"], acts[2]["due"]), (None, None))    # not on the page: stays empty


class TestActivitiesWiring(unittest.TestCase):
    """VC.activities(): state API first, one course-page fetch for dates + adobevc, scraper on API failure."""

    def vc_with(self, ajax, get):
        vc = VC()
        vc.ajax = ajax
        vc.get = get
        return vc

    def test_kntu_api_used_page_fetched_once_dates_merged(self):
        gets = []

        def get(path):
            gets.append(path)
            return Resp(support.fixture("course_page_dates.html"))

        # the real API answers with the state as a JSON string, so the wiring runs on that shape
        vc = self.vc_with(lambda m, a: support.fixture("kntu_state.json"), get)
        acts = vc.activities(165)
        self.assertEqual(gets, ["/course/view.php?id=165"])       # exactly one page fetch per course
        self.assertEqual(len(acts), 12)
        self.assertEqual(acts[1]["opens"], common.parse_fa_datetime("20 مهر 1405، 11:59 عصر"))
        self.assertEqual(acts[1]["due"], common.parse_fa_datetime("27 مهر 1405، 23:59 عصر"))
        self.assertIsNone(acts[2]["due"])
        self.assertEqual([(r["course_id"], r["cmid"], r["mod"]) for r in vc.rooms],
                         [(165, 217, "adobeconnect")])            # room from state, keys as today

    def test_ajax_raises_falls_back_to_scraper(self):
        vc = self.vc_with(lambda m, a: (_ for _ in ()).throw(RuntimeError("servicenotavailable")),
                          lambda p: Resp(support.fixture("course_page_fallback.html")))
        from unittest import mock
        with mock.patch.object(common, "BASE", "https://vc.example.ac.ir"):   # independent of the machine's config
            acts = vc.activities(77)
        self.assertEqual([a["cmid"] for a in acts], [101])        # label skipped, as today
        self.assertEqual(acts[0]["url"], "https://vc.example.ac.ir/mod/assign/view.php?id=101")   # relative href made absolute
        self.assertEqual(acts[0]["opens"], None)
        self.assertEqual(acts[0]["due"], common.parse_fa_datetime("5 آبان 1405، 23:59 عصر"))
        self.assertEqual([(r["course_id"], r["cmid"], r["mod"]) for r in vc.rooms],
                         [(77, 202, "adobeconnect")])

    def test_vadana_empty_state_room_from_page(self):
        vc = self.vc_with(lambda m, a: {"cm": []},
                          lambda p: Resp(support.fixture("vadana_course_page.html")))
        acts = vc.activities(1634)
        self.assertEqual(acts, [])                                # Vadana state has no activities
        self.assertEqual(len(vc.rooms), 1)
        room = vc.rooms[0]
        self.assertEqual((room["course_id"], room["cmid"], room["mod"]), (1634, -1634, "adobevc"))
        self.assertEqual(room["guess"]["days"], ["Wednesday"])   # block text through explicit_guess: exact as written
        self.assertEqual(room["guess"]["start"], "14:45")
        self.assertEqual(room["guess"]["minutes"], 180)
        self.assertTrue(room["guess"]["sure"])
        self.assertEqual(room["schedule_url"], common.BASE + "/local/courseschedule/meetings/class_info.php?courseid=1634")

    def test_page_fetch_failure_keeps_api_result(self):
        vc = self.vc_with(lambda m, a: support.fixture("kntu_state.json"),
                          lambda p: (_ for _ in ()).throw(RuntimeError("timeout")))
        acts = vc.activities(165)
        self.assertEqual(len(acts), 12)
        self.assertTrue(all(a["opens"] is None and a["due"] is None for a in acts))
        self.assertEqual(len(vc.rooms), 1)                        # state rooms survive without the page


if __name__ == "__main__":
    unittest.main()