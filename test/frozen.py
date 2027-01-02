"""Build the files of the site from a status that does not change, for the tests: python3 test/frozen.py <folder>"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import build  # noqa: E402


def load():
    """What `build.load` gives, with the day of test/status.json."""
    units, _, _, tables = build.load()
    return units, build.read(ROOT / 'test/status.json'), [], tables | {'tables': '2026-12-29'}


# What team.py gave for the units of that day. Any other unit gets some worth too, so that the tests can let it come out.
WORTH = {p.stem: {'v': .1, 'parts': [.1, 0, 0, 0, 0], 'does': [['Attack', 10]], 'build': ['two weapons', 'Dual Wield'], 'others': []} for p in (ROOT / 'docs/data/units').glob('*.json')} | build.read(ROOT / 'test/worth.json')['units']


if __name__ == '__main__':
    for name, value in build.site(*load(), WORTH).items():
        build.dump(value, Path(sys.argv[1]) / name)
