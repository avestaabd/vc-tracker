"""Shared helpers: repo root on sys.path, fixture locations and readers.

Fixtures are small synthetic copies of the redacted research samples (structure kept,
names and identifiers scrubbed) so the suite runs on a clean checkout, where
research/ is not present (it is git-excluded)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).resolve().parent / "fixtures"
VECTORS = Path(__file__).resolve().parent / "vectors"


def vectors(name):
    """Shared test vectors (tests/vectors/): the same JSON is read by the Kotlin unit tests
    (android/app, via ../../tests/vectors/), so the two implementations cannot drift."""
    return json.loads((VECTORS / name).read_text(encoding="utf-8"))


def fixture(name):
    """Text of a fixture file."""
    return (FIXTURES / name).read_text(encoding="utf-8")


def fixture_json(name):
    return json.loads(fixture(name))


def fixture_soup(name):
    from bs4 import BeautifulSoup
    return BeautifulSoup(fixture(name), "html.parser")


def all_fixtures():
    return sorted(FIXTURES.iterdir())