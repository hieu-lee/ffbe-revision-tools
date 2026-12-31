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


if __name__ == '__main__':
    for name, value in build.site(*load()).items():
        build.dump(value, Path(sys.argv[1]) / name)
