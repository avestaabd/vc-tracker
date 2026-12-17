"""Moodle 3.x course-page safety: the HTML scraper keeps working on older themes — links without
the aalink class, li without data-id, external url modules whose href carries no id, and dates
blocks written as class="activity-dates" without the data-region attribute. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_course_scrape_3x.py
from tests import support
from bs4 import BeautifulSoup
from kntu import common
from kntu.vc import VC, activity_cmid, activity_link, merge_activity_dates


class Resp:
    def __init__(self, text):
        self.text = text


def vc_scraping():
    """A VC whose state API always fails, so activities come from the course-page scraper."""
    vc = VC()
    vc.ajax = lambda m, a: (_ for _ in ()).throw(RuntimeError("no api here"))
    vc.get = lambda p: Resp(support.fixture("course_page_moodle3.html"))
    return vc


class TestScrapeMoodle3x(unittest.TestCase):
    def test_activities_survive_3x_markup(self):
        acts = vc_scraping().activities(90)
        self.assertEqual([a["cmid"] for a in acts], [511, 512, 513, 516])
        # 511: no data-id and no aalink — cmid from the li's id="module-N", name from .instancename
        # with the accesshide suffix removed, url from the .activityinstance link
        self.assertEqual(acts[0]["name"], "تکلیف یک")
        self.assertEqual(acts[0]["url"], "https://vc3.example.ac.ir/mod/assign/view.php?id=511")
        # 512: no wrapper at all — cmid from the ?id= in the bare link's href
        self.assertEqual(acts[1]["url"], "https://vc3.example.ac.ir/mod/assign/view.php?id=512")
        # 513: an external url module — its href has no id= at all; the old scraper crashed here
        self.assertEqual(acts[2]["url"], "https://example.com/external-page")

    def test_room_kept_and_unidentifiable_activities_skipped(self):
        vc = vc_scraping()
        vc.activities(90)
        self.assertEqual([(r["course_id"], r["cmid"], r["mod"]) for r in vc.rooms],
                         [(90, 514, "adobeconnect")])
        # the label is skipped as always; the forum with id="junk" and href="#" carries no module id
        # and is skipped without crashing

    def test_dates_block_without_data_region(self):
        acts = vc_scraping().activities(90)
        due = next(a for a in acts if a["cmid"] == 512)["due"]
        self.assertEqual(due, common.parse_fa_datetime("10 آذر 1405، 23:59 عصر"))
        self.assertIsNone(next(a for a in acts if a["cmid"] == 511)["opens"])

    def test_merge_activity_dates_matches_without_data_id(self):
        soup = support.fixture_soup("course_page_moodle3.html")
        acts = [{"cmid": 511, "opens": None, "due": None},
                {"cmid": 516, "opens": None, "due": None},
                {"cmid": 999, "opens": None, "due": None}]
        merge_activity_dates(soup, acts)
        self.assertEqual((acts[0]["opens"], acts[0]["due"]), (None, None))    # 511 has no dates block
        self.assertIsNone(acts[1]["opens"])                                   # only a due date: stays open
        self.assertEqual(acts[1]["due"], common.parse_fa_datetime("17 آذر 1405، 23:59 عصر"))
        self.assertEqual((acts[2]["opens"], acts[2]["due"]), (None, None))    # not on the page


class TestRelativeHrefs(unittest.TestCase):
    """The KNTU course page writes absolute hrefs, but other sites write them relative
    (mod/assign/view.php?id=5); the scraper must store absolute urls, like the Kotlin mirror's
    absUrl — a relative url in the DB breaks the "open on VC" button."""

    HTML = """<!DOCTYPE html><html dir="rtl" lang="fa"><head><title>درس نمونه</title></head>
<body id="page-course-view" class="path-course">
<div id="region-main"><div role="main">
<ul class="topics">
  <li class="activity assign modtype_assign" data-id="512">
    <a href="mod/assign/view.php?id=512"><span class="instancename">تکلیف دو</span></a>
    <div class="activity-dates"><span class="activity-due">موعد : 10 آذر 1405، 23:59 عصر</span></div>
  </li>
  <li class="activity url modtype_url" data-id="513">
    <a href="https://example.com/external-page"><span class="instancename">لینک بیرونی</span></a>
  </li>
</ul>
</div></div></body></html>"""

    def test_relative_activity_urls_become_absolute(self):
        vc = VC()
        vc.ajax = lambda m, a: (_ for _ in ()).throw(RuntimeError("no api here"))
        vc.get = lambda p: Resp(self.HTML)
        from unittest import mock
        with mock.patch.object(common, "BASE", "https://vc.example.ac.ir"):   # independent of the machine's config
            acts = vc.activities(90)
        self.assertEqual(acts[0]["url"], "https://vc.example.ac.ir/mod/assign/view.php?id=512")
        self.assertEqual(acts[1]["url"], "https://example.com/external-page")   # absolute kept


class TestActivityHelpers(unittest.TestCase):
    @staticmethod
    def one_li(html):
        return BeautifulSoup(html, "html.parser").select_one("li")

    def test_link_prefers_activityname_then_aalink_then_activityinstance(self):
        li = self.one_li('<li class="activity"><span class="activityname"><a href="/a">A</a></span>'
                         '<span class="activityinstance"><a href="/b">B</a></span></li>')
        self.assertEqual(activity_link(li)["href"], "/a")
        li = self.one_li('<li class="activity"><a class="aalink" href="/b">B</a></li>')
        self.assertEqual(activity_link(li)["href"], "/b")
        li = self.one_li('<li class="activity"><span class="activityinstance"><a href="/c">C</a></span></li>')
        self.assertEqual(activity_link(li)["href"], "/c")
        li = self.one_li('<li class="activity"><div class="activity-instance"><a href="/d">D</a></div></li>')
        self.assertEqual(activity_link(li)["href"], "/d")     # hyphenated spelling, same idea

    def test_link_last_resort_skips_accesshide(self):
        li = self.one_li('<li class="activity"><span class="accesshide"><a href="/skip">skip</a></span>'
                         '<a href="/e">E</a></li>')
        self.assertEqual(activity_link(li)["href"], "/e")    # no wrapper: first real link wins
        li = self.one_li('<li class="activity">plain text, no link</li>')
        self.assertIsNone(activity_link(li))

    def test_cmid_sources_in_order(self):
        a = "href"
        li = self.one_li(f'<li class="activity" data-id="7" id="module-9"><a {a}="/x?id=1">x</a></li>')
        self.assertEqual(activity_cmid(li, li.select_one("a")), 7)     # data-id wins
        li = self.one_li(f'<li class="activity" id="module-9"><a {a}="/x?id=1">x</a></li>')
        self.assertEqual(activity_cmid(li, li.select_one("a")), 9)     # then the li's module id
        li = self.one_li(f'<li class="activity" id="weird"><a {a}="/x?a=2&id=3">x</a></li>')
        self.assertEqual(activity_cmid(li, li.select_one("a")), 3)     # then the ?id= in the href

    def test_cmid_none_instead_of_crash(self):
        li = self.one_li('<li class="activity" id="weird"><a href="https://ext.example/page">x</a></li>')
        self.assertIsNone(activity_cmid(li, li.select_one("a")))       # external url: nothing to find
        li = self.one_li('<li class="activity" data-id="oops" id="weird"><a href="/x">x</a></li>')
        self.assertIsNone(activity_cmid(li, li.select_one("a")))       # garbage data-id ignored
        li = self.one_li('<li class="activity" id="weird">no link at all</li>')
        self.assertIsNone(activity_cmid(li, None))                     # no link either


if __name__ == "__main__":
    unittest.main()