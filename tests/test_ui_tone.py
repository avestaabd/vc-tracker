"""The tone audit guard for the user-facing Persian of rounds 1–4: casual Persian only — no
hamza letters beyond the standard Persian آ, no Arabic ي/ك, no formal است at sentence ends.
The two UI files are scanned as they are (Persian only ever appears inside their strings) and
the doctor's line catalog is imported; notices and health have their own tone tests."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_ui_tone.py
from kntu import doctor

ROOT = Path(__file__).resolve().parents[1]
HAMZA = "\u0621\u0623\u0624\u0625\u0654"     # ء أ ؤ إ ٔ — آ (U+0622) is the standard Persian alef
END = r"[\.!؟…»\"')\]؛]"                       # sentence-ending punctuation, the Persian semicolon included


def persian_texts():
    for rel in ("ui/index.html", "android/app/src/main/assets/index.html"):
        yield rel, (ROOT / rel).read_text(encoding="utf-8")
    for key, text in doctor.FA.items():
        yield f"doctor.FA[{key}]", text


class TestCasualPersian(unittest.TestCase):
    def test_no_hamza_beyond_persian_alef(self):
        for name, text in persian_texts():
            for ch in HAMZA:
                self.assertNotIn(ch, text, name)

    def test_no_arabic_yeh_and_kaf(self):
        for name, text in persian_texts():
            self.assertNotIn("\u064a", text, name)   # Arabic ي
            self.assertNotIn("\u0643", text, name)   # Arabic ك

    def test_no_formal_copula_at_sentence_ends(self):
        # the copula is dropped or spoken as «…ه»; «ممکن است» (might) is a modal and never
        # sits at a sentence end, so anything matching here is the formal copula again
        for name, text in persian_texts():
            for m in re.finditer(r"\S*است[ \t]*(?=" + END + r")", text):
                self.fail(f"{name}: formal است at a sentence end: …{text[max(0, m.start() - 40):m.end() + 5]}…")


if __name__ == "__main__":
    unittest.main()