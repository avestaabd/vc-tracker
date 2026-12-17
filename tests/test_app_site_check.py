"""app.py's site_check — the wizard's tiny live check: doctor.inspect wrapped with a 10 s cap,
returning only yes/no facts (reachable, Moodle, error, version) — never the session key, never the
AJAX detail. doctor.inspect is mocked throughout: no network."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_app_site_check.py
import app


class FakeThread:
    """A thread that never runs its target: is_alive() stays True, so the 10 s cap answers "slow"."""
    last_join_timeout = None

    def __init__(self, target=None, daemon=None, *a, **k):
        self._target = target

    def start(self):
        pass

    def is_alive(self):
        return True

    def join(self, timeout=None):
        FakeThread.last_join_timeout = timeout


def facts(**over):
    """doctor.inspect's full facts dict — with the machine-only keys a naive pass-through would leak."""
    f = {"site": "https://vc.example.ac.ir", "error": None, "ok": True, "reachable": True,
         "moodle": True, "version": "4.1", "login_form": True, "login_sso": False,
         "saved": False, "sesskey": False, "courses": None,
         "calls": [{"method": "core_courseformat_get_state", "ok": False, "skipped": True, "n": None}]}
    f.update(over)
    return f


class TestSiteCheck(unittest.TestCase):
    def setUp(self):
        self.api = app.Api()

    def test_empty_site_never_touches_the_network(self):
        with mock.patch("kntu.doctor.inspect") as inspect:
            r = self.api.site_check("")
        self.assertEqual(r, {"ok": False, "reachable": False, "moodle": False, "error": "no_site"})
        inspect.assert_not_called()

    def test_yes_no_facts_only(self):
        with mock.patch("kntu.doctor.inspect", return_value=facts()) as inspect:
            r = self.api.site_check("https://vc.example.ac.ir")
        inspect.assert_called_once_with("https://vc.example.ac.ir")
        self.assertEqual(set(r), {"ok", "reachable", "moodle", "error", "version"})   # nothing else leaks
        self.assertEqual(r, {"ok": True, "reachable": True, "moodle": True,
                             "error": None, "version": "4.1"})

    def test_unreachable_and_not_moodle_come_through_as_they_are(self):
        with mock.patch("kntu.doctor.inspect",
                        return_value=facts(ok=False, reachable=False, moodle=False, version=None,
                                           error="unreachable")):
            r = self.api.site_check("https://vc.example.ac.ir")
        self.assertEqual((r["ok"], r["reachable"], r["moodle"], r["error"]), (False, False, False, "unreachable"))
        with mock.patch("kntu.doctor.inspect",
                        return_value=facts(ok=False, moodle=False, error="not_moodle")):
            r = self.api.site_check("https://vc.example.ac.ir")
        self.assertEqual((r["ok"], r["reachable"], r["moodle"], r["error"]), (False, True, False, "not_moodle"))

    def test_the_site_is_normalized_before_the_check(self):
        with mock.patch("kntu.doctor.inspect", return_value=facts()) as inspect:
            self.api.site_check("vc.example.ac.ir/login/index.php")
        self.assertEqual(inspect.call_args[0][0], "https://vc.example.ac.ir")

    def test_a_still_running_check_answers_slow_at_the_10_second_cap(self):
        FakeThread.last_join_timeout = None
        with mock.patch("threading.Thread", FakeThread), \
             mock.patch("kntu.doctor.inspect", side_effect=AssertionError("must not run")):
            r = self.api.site_check("https://vc.example.ac.ir")
        self.assertEqual(FakeThread.last_join_timeout, 10)     # the cap, not doctor's own 30 s timeouts
        self.assertEqual(r, {"ok": False, "reachable": False, "moodle": False, "error": "slow"})

    def test_a_crashing_check_is_an_error_not_an_exception(self):
        with mock.patch("kntu.doctor.inspect", side_effect=RuntimeError("x" * 500)):
            r = self.api.site_check("https://vc.example.ac.ir")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "x" * 200)                # truncated, and never raised to the UI

    def test_the_real_doctor_facts_shape_is_accepted(self):
        """The mock above mirrors doctor.inspect; this guards the mirror: same keys, same shapes."""
        from kntu import doctor
        f = doctor.inspect("")            # empty site: the one case that needs no network at all
        self.assertEqual(set(f), {"site", "error", "ok", "reachable", "moodle", "version",
                                  "login_form", "login_sso", "saved", "sesskey", "courses", "calls"})


if __name__ == "__main__":
    unittest.main()