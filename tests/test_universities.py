"""The university list is shown to students, so its shape and its Persian text are guarded:
every entry has a name and a domain, an entry either has a VC address or explains itself with a
note (a hint entry has no single address), and notes never use the forbidden hamza forms."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIS = json.loads((ROOT / "kntu" / "universities.json").read_text(encoding="utf-8"))

FORBIDDEN_HAMZA = re.compile("[ءأؤإٔ]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LONG_DIGITS = re.compile(r"\b0\d{9}\b|\d{11,}")


class TestUniversityList(unittest.TestCase):
    def test_every_entry_has_name_and_domain(self):
        for u in UNIS:
            self.assertTrue(u.get("name"), u)
            self.assertTrue(u.get("domain"), u)

    def test_entry_either_has_a_vc_or_a_note(self):
        for u in UNIS:
            self.assertTrue(u.get("vc") or u.get("note"),
                            f"{u['name']} has neither a VC address nor a note")

    def test_vc_addresses_are_urls(self):
        for u in UNIS:
            if u.get("vc"):
                self.assertTrue(u["vc"].startswith(("http://", "https://")), u["vc"])

    def test_azad_vadana_is_a_hint_entry_asking_for_the_campus_address(self):
        hint = [u for u in UNIS if u.get("domain") == "iau.ac.ir"]
        self.assertEqual(len(hint), 1)
        hint = hint[0]
        self.assertNotIn("vc", hint)                    # no single address to invent
        self.assertIn("واحد", hint.get("note", ""))     # it asks for the campus address

    def test_sbmu_entry_carries_its_caveat(self):
        sbmu = [u for u in UNIS if u.get("domain") == "sbmu.ac.ir"]
        self.assertEqual(len(sbmu), 1)
        self.assertIn("note", sbmu[0])

    def test_no_forbidden_hamza_forms_in_notes(self):
        for u in UNIS:
            note = u.get("note", "")
            self.assertIsNone(FORBIDDEN_HAMZA.search(note), f"{u['name']}: {note}")

    def test_no_personal_data_anywhere(self):
        blob = json.dumps(UNIS, ensure_ascii=False)
        self.assertIsNone(EMAIL.search(blob))
        self.assertIsNone(LONG_DIGITS.search(blob))

    def test_js_mirrors_match_the_json(self):
        inner = json.loads((ROOT / "ui" / "universities.js").read_text(encoding="utf-8")
                           .strip()[len("window.UNIS="):-1])
        self.assertEqual(inner, UNIS)
        android = (ROOT / "android" / "app" / "src" / "main" / "assets" / "universities.js")
        self.assertEqual(android.read_bytes(),
                         (ROOT / "ui" / "universities.js").read_bytes())


if __name__ == "__main__":
    unittest.main()