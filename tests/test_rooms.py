"""Generic rooms as data: the ROOM_RULES table, link-room detection with its negatives, room urls
on every room kind, and fill_classes storing the url. No network."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_rooms.py
from bs4 import BeautifulSoup

from tests import support
from kntu import common
from kntu.vc import VC, ROOM_RULES, ONLINE_MODS, abs_url, link_rooms


class Resp:
    def __init__(self, text):
        self.text = text


class TestRoomRules(unittest.TestCase):
    def test_online_mods_unchanged(self):
        self.assertEqual(ONLINE_MODS, {"adobeconnect", "bigbluebuttonbn", "skyroom", "zoom", "jitsi", "webinar"})
        self.assertIs(ROOM_RULES["mods"], ONLINE_MODS)          # one place for both

    def test_chat_links_never_rooms(self):
        for href in ("https://ble.ir/joinchannel/abc", "https://t.me/+xyz", "https://web.whatsapp.com/x",
                     "https://wa.me/989120000000", "https://eitaa.com/joinchat/1", "https://rubika.ir/x"):
            self.assertRegex(href, ROOM_RULES["never_re"], href)

    def test_plain_mods_never_rooms(self):
        for href in ("/mod/url/view.php?id=5", "/mod/resource/view.php?id=6", "/mod/forum/view.php?id=7",
                     "/mod/adobeconnect/view.php?id=1", "/mod/bigbluebuttonbn/view.php?id=2",
                     "/mod/webinar/view.php?id=3"):
            self.assertRegex(href, ROOM_RULES["never_re"], href)

    def test_room_url_patterns(self):
        for href in ("/local/adobevc/join.php?courseid=1", "https://bbb.uni.ac.ir/bigbluebutton/play",
                     "/local/skyroom/join.php?id=2", "/mod/webinar/join.php?id=3", "/meeting/join/abc",
                     "https://zoom.us/j/123456789", "/local/zoom/join.php?id=4"):
            self.assertRegex(href, ROOM_RULES["url_re"], href)

    def test_bare_join_php_is_not_a_url_pattern(self):
        for href in ("/join.php", "/group/join.php", "/enrol/x/join.php"):
            self.assertIsNone(ROOM_RULES["url_re"].search(href), href)

    def test_join_php_restriction_patterns(self):
        # join.php counts only under /local/ or /blocks/, and only with a class-ish path word
        for href in ("/local/vc/join.php?id=1", "/local/live/join.php", "/blocks/class/join.php",
                     "/local/meeting/join.php", "local/adobevc/join.php"):
            self.assertIsNotNone(ROOM_RULES["join_re"].search(href), href)
            self.assertIsNotNone(ROOM_RULES["classish_re"].search(href.split("?", 1)[0]), href)
        for href in ("/local/group/join.php", "/blocks/group/join.php", "/enrol/self/join.php", "/group/join.php"):
            if href.startswith(("/local", "/blocks")):      # under the right prefix, but no class-ish word
                self.assertIsNotNone(ROOM_RULES["join_re"].search(href), href)
            else:
                self.assertIsNone(ROOM_RULES["join_re"].search(href), href)
            self.assertIsNone(ROOM_RULES["classish_re"].search(href.split("?", 1)[0]), href)

    def test_strong_link_texts(self):
        soup = BeautifulSoup('<a href="/x">ورود به کلاس</a>', "html.parser")
        self.assertTrue(any("ورود به کلاس" in a.get_text() for a in soup.select("a")))
        self.assertIn("ورود به کلاس", ROOM_RULES["texts_fa"])
        self.assertIn("جلسه آنلاین", ROOM_RULES["texts_fa"])
        self.assertIn("join meeting", ROOM_RULES["texts_en"])

    def test_abs_url(self):
        self.assertEqual(abs_url("https://x.ac.ir/join"), "https://x.ac.ir/join")
        self.assertEqual(abs_url("/local/adobevc/join.php?id=1"), common.BASE + "/local/adobevc/join.php?id=1")
        self.assertEqual(abs_url("course/view.php?id=1"), common.BASE + "/course/view.php?id=1")


class TestLinkRooms(unittest.TestCase):
    def test_bbb_local_plugin_room_and_negatives(self):
        soup = support.fixture_soup("bbb_local_plugin_page.html")
        rooms = list(link_rooms(soup, 1634))
        self.assertEqual(len(rooms), 1)                          # bale/t.me/«لینک گروه بله»/mod pages excluded
        rm = rooms[0]
        self.assertEqual((rm["course_id"], rm["cmid"], rm["mod"]), (1634, -1634, "link"))
        self.assertEqual(rm["url"], common.BASE + "/local/bigbluebutton/join.php?courseid=1634")
        self.assertEqual(rm["name"], "ورود به کلاس آنلاین")

    def test_url_pattern_hit_without_strong_text(self):
        soup = BeautifulSoup('<a href="/meeting/join/abc">۱۲۳۴</a>', "html.parser")
        rooms = list(link_rooms(soup, 7))
        self.assertEqual(len(rooms), 1)
        self.assertEqual(rooms[0]["url"], common.BASE + "/meeting/join/abc")

    def test_text_hit_without_url_pattern(self):
        soup = BeautifulSoup('<a href="/local/xkcd/view">جلسه آنلاین</a>', "html.parser")
        self.assertEqual(len(list(link_rooms(soup, 7))), 1)

    def test_pure_negative_page(self):
        html = ('<a href="https://ble.ir/joinchannel/a">لینک گروه بله</a>'
                '<a href="https://t.me/x">تلگرام</a>'
                '<a href="/mod/url/view.php?id=1">لینک</a>')
        self.assertEqual(list(link_rooms(BeautifulSoup(html, "html.parser"), 1)), [])

    def test_join_php_negatives(self):
        # enrol/group join pages are not rooms: no /local//blocks/ prefix, or no class-ish word and no strong text
        for html in ('<a href="/enrol/self/join.php">ثبت‌نام</a>',
                     '<a href="/group/join.php">عضویت در گروه</a>',
                     '<a href="/local/group/join.php">گروه</a>',
                     '<a href="/blocks/group/join.php">ابزار</a>'):
            self.assertEqual(list(link_rooms(BeautifulSoup(html, "html.parser"), 1)), [], html)

    def test_join_php_with_classish_word(self):
        soup = BeautifulSoup('<a href="/local/vc/join.php?id=1">کلاس</a>', "html.parser")
        rooms = list(link_rooms(soup, 3))
        self.assertEqual(len(rooms), 1)
        self.assertEqual(rooms[0]["url"], common.BASE + "/local/vc/join.php?id=1")

    def test_join_php_with_strong_text_only(self):
        # /local/anything/join.php has no class-ish path word — the strong link text carries it
        soup = BeautifulSoup('<a href="/local/anything/join.php">ورود به کلاس</a>', "html.parser")
        rooms = list(link_rooms(soup, 3))
        self.assertEqual(len(rooms), 1)
        self.assertEqual(rooms[0]["url"], common.BASE + "/local/anything/join.php")

    def test_order_is_document_order(self):
        html = '<a href="/local/skyroom/join.php?id=2">دوم</a><a href="/local/bigbluebutton/join.php?id=1">اول</a>'
        rooms = list(link_rooms(BeautifulSoup(html, "html.parser"), 9))
        self.assertEqual([r["name"] for r in rooms], ["دوم", "اول"])   # caller keeps the first


class TestRoomsWiring(unittest.TestCase):
    def vc_with(self, ajax, get):
        vc = VC()
        vc.ajax = ajax
        vc.get = get
        return vc

    def test_kntu_state_room_unchanged_plus_url(self):
        vc = self.vc_with(lambda m, a: support.fixture_json("kntu_state.json"),
                          lambda p: Resp(support.fixture("course_page_dates.html")))
        vc.activities(165)
        self.assertEqual(len(vc.rooms), 1)                       # «لینک گروه بله» url activity is NOT a room
        rm = vc.rooms[0]
        self.assertEqual((rm["course_id"], rm["cmid"], rm["mod"]), (165, 217, "adobeconnect"))
        self.assertTrue(rm["name"].startswith("کلاس مجازي"))
        self.assertEqual(rm["url"], "https://vc.kntu.ac.ir/mod/adobeconnect/view.php?id=217")

    def test_vadana_adobevc_room_has_url(self):
        vc = self.vc_with(lambda m, a: {"cm": []},
                          lambda p: Resp(support.fixture("vadana_course_page.html")))
        vc.activities(1634)
        rm = vc.rooms[0]
        self.assertEqual((rm["course_id"], rm["cmid"], rm["mod"]), (1634, -1634, "adobevc"))
        self.assertEqual(rm["url"], common.BASE + "/local/adobevc/join.php?courseid=1634")

    def test_bbb_link_room_via_api_path(self):
        vc = self.vc_with(lambda m, a: {"cm": []},
                          lambda p: Resp(support.fixture("bbb_local_plugin_page.html")))
        acts = vc.activities(1634)
        self.assertEqual(acts, [])
        rm = vc.rooms[0]
        self.assertEqual((rm["mod"], rm["cmid"]), ("link", -1634))
        self.assertEqual(rm["url"], common.BASE + "/local/bigbluebutton/join.php?courseid=1634")

    def test_first_link_room_wins(self):
        html = ('<a href="/local/bigbluebutton/join.php?id=1">اول</a>'
                '<a href="/local/skyroom/join.php?id=2">دوم</a>')
        vc = self.vc_with(lambda m, a: {"cm": []}, lambda p: Resp(html))
        vc.activities(5)
        self.assertEqual(len(vc.rooms), 1)
        self.assertEqual(vc.rooms[0]["name"], "اول")

    def test_scraper_fallback_room_has_url(self):
        vc = self.vc_with(lambda m, a: (_ for _ in ()).throw(RuntimeError("down")),
                          lambda p: Resp(support.fixture("course_page_fallback.html")))
        vc.activities(77)
        rm = vc.rooms[0]
        self.assertEqual((rm["cmid"], rm["mod"]), (202, "adobeconnect"))
        self.assertEqual(rm["url"], common.BASE + "/mod/adobeconnect/view.php?id=202")


class TestFillClassesStoresUrl(unittest.TestCase):
    def test_link_room_class_entry_has_url(self):
        from kntu import schedule_guess
        rooms = [{"course_id": 1634, "cmid": -1634, "mod": "link", "name": "کلاس", "course": "درس نمونه",
                  "url": "https://x.ac.ir/local/bbb/join.php?courseid=1634",
                  "guess": {"days": ["Wednesday"], "start": "14:45", "minutes": 180, "sure": True}}]
        cfg = {}
        with mock.patch.object(common, "load_config", return_value=cfg), \
                mock.patch.object(common, "save_config"), \
                mock.patch("kntu.osutil.install_tasks"):
            added = schedule_guess.fill_classes(rooms)
        self.assertEqual(added, ["درس نمونه"])
        entry = cfg["classes"]["auto-1634"]
        self.assertEqual(entry["url"], rooms[0]["url"])
        self.assertEqual((entry["cmid"], entry["mod"]), (-1634, "link"))

    def test_mod_room_entry_unchanged_without_url(self):
        from kntu import schedule_guess
        rooms = [{"course_id": 165, "cmid": 217, "mod": "adobeconnect", "name": "کلاس", "course": "",
                  "guess": {"days": ["Wednesday"], "start": "14:45", "minutes": 180, "sure": True}}]
        cfg = {}
        with mock.patch.object(common, "load_config", return_value=cfg), \
                mock.patch.object(common, "save_config"), \
                mock.patch("kntu.osutil.install_tasks"):
            schedule_guess.fill_classes(rooms)
        self.assertNotIn("url", cfg["classes"]["auto217"])


if __name__ == "__main__":
    unittest.main()