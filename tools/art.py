"""Cut the pictures of the units out of the game's own .cpk packs, as small WebP files.

usage: python3 tools/art.py <folder with .cpk packs>      (needs Pillow)"""
import io
import json
import re
import sys
from pathlib import Path

from PIL import Image

import cpk

ROOT = Path(__file__).parent.parent


def main(folder):
    version = lambda p: int(m[1]) if (m := re.match(r'Ver(\d+)_', p.name)) else -1
    load = {}
    for p in sorted((p for p in Path(folder).rglob('*.cpk') if 'LBMovie' not in p.name), key=version):  # the newest pack wins
        load.update((n, f) for n, f in cpk.files(p) if n.startswith(('unit_ills_', 'unit_icon_')))
    wanted = {f['id'] for p in (ROOT / 'docs/data/units').glob('*.json') for f in json.loads(p.read_text(encoding='utf8'))['forms']}
    for kind in ('ills', 'icon'):
        out = ROOT / f'docs/img/{"unit" if kind == "ills" else "icon"}'
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob('*.webp'):
            if old.stem not in wanted:
                old.unlink()
        for i in sorted(wanted):
            name = f'unit_{kind}_{i}.png'
            if name not in load:
                print('no picture', name)
                continue
            im = Image.open(io.BytesIO(load[name]())).convert('RGBA')
            if kind == 'ills':
                im = im.crop(im.getbbox())
            im.save(out / f'{i}.webp', 'WEBP', method=4, **({'lossless': True, 'quality': 60} if kind == 'ills' else {'quality': 75}))
    print(len(wanted), 'units')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
