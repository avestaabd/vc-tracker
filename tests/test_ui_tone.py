"""The tone audit guard for the user-facing Persian: casual Persian only — no hamza letters
beyond the standard Persian آ, no Arabic ي/ك, no formal است at sentence ends. The two UI files
are scanned as they are (Persian only ever appears inside their strings), every string literal
of every Kotlin file under android/app/src/main/java, every string constant of kntu/*.py and the
doctor's line catalog are scanned too; notices and health have their own tone tests."""
import ast
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_ui_tone.py
from kntu import doctor

ROOT = Path(__file__).resolve().parents[1]
HAMZA = "\u0621\u0623\u0624\u0625\u0654"     # ء أ ؤ إ ٔ — آ (U+0622) is the standard Persian alef
END = r"[\.!؟…»\"')\]؛]"                       # sentence-ending punctuation, the Persian semicolon included


def kotlin_strings(text):
    """Every string literal in Kotlin source — comments and char literals skipped, since only
    strings are text a student reads and a `.replace('ي', 'ی')` names the letter it replaces,
    not text on screen. Raw triple-quoted strings included; a template's nested quotes split a
    literal into pieces that still carry every character of it, so no violation can hide."""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n:
            if text[i + 1] == "/":
                j = text.find("\n", i)
                i = n if j < 0 else j
                continue
            if text[i + 1] == "*":
                j = text.find("*/", i + 2)
                i = n if j < 0 else j + 2
                continue
        if c == '"':
            if text.startswith('"""', i):
                j = text.find('"""', i + 3)
                if j < 0:
                    yield i + 3, text[i + 3:]
                    return
                yield i + 3, text[i + 3:j]
                i = j + 3
                continue
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                yield i + 1, text[i + 1:]
                return
            yield i + 1, text[i + 1:j]
            i = j + 1
            continue
        if c == "'":
            j = i + 1
            while j < n and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        i += 1


def persian_texts():
    for rel in ("ui/index.html", "android/app/src/main/assets/index.html"):
        yield rel, (ROOT / rel).read_text(encoding="utf-8")
    for path in sorted((ROOT / "android/app/src/main/java").rglob("*.kt")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT).as_posix()
        for pos, s in kotlin_strings(text):
            line = text.count("\n", 0, pos) + 1
            yield f"{rel}:{line}", s
    for path in sorted((ROOT / "kntu").glob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield f"{rel}:{node.lineno}", node.value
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


class TestTheScanItself(unittest.TestCase):
    def test_the_scan_reaches_kotlin_and_python(self):
        names = [name for name, _ in persian_texts()]
        self.assertTrue(any(n.startswith("android/") for n in names), "no Kotlin string scanned")
        self.assertTrue(any(n.startswith("kntu/") for n in names), "no kntu string scanned")

    def test_kotlin_strings_skips_comments_and_char_literals(self):
        src = ("// «سلام» is a comment, not a string\n"
               "val a = \"سایت Moodle ه\"\n"
               "val b = 'ي'\n"
               "val c = \"path/${x}/a\"\n"
               "val d = \"\"\"raw\"\"\"\n")
        got = [s for _, s in kotlin_strings(src)]
        self.assertEqual(["سایت Moodle ه", "path/${x}/a", "raw"], got)


if __name__ == "__main__":
    unittest.main()