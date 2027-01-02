"""Read the plain master tables of the game (*.ndjson, one row a line, fixed 8-character keys)."""
import json
from collections import defaultdict
from pathlib import Path

UNIT, SERIES, RARITY, VISION, SHIFTED = '3HriTp6B', 'woghJa61', '9fW0TePj', '5Mgpv8hJ', 'I3SKJ4q0'
MAX_LEVEL, SEX, ROLES, EQUIP, TAGS, SLOTS = 'aU3o2D4t', 'UbSL8C7i', '27GkYdEu', 'yY7U9TsP', 'GPUkhv72', '19ykfMgL'
AFFINITY, TRUST, BURST = '5VtY0SIU', '9mu4boy7', 'PR2HIc71'
STATS = ('em5hx4FX', 'L0MX7edB', 'o7Ynu1XP', '6tyb58Kc', 'Y9H6TWnv', 'sa8Ewx3H')  # HP MP ATK DEF MAG SPR: "level 1, highest level, pots, .."
RES_ELEMENT, RES_STATE = 'hn42BL3Q', 'D9Nb7jgd'
ABILITY, MAGIC, SCHOOL = 'Ga5V42LZ', 'QV1HE7Wq', '6X0fxsdw'
TYPES, PARAMS, SCOPE, COUNT, CLASS, PASSIVE = '2kq0BpnD', 'Ha9G5sCS', 'a4hXTIm0', 'oPD4yL58', 'Isb1GDe2', 'KosY4a18'
MP, ELEMENTS, FRAMES, NEEDS = '8cY9hejo', 'Jn6BbR2P', 'a9DvZ70c', 't5Q4wZ7v'
LEVEL, GAUGE, FROM_RARITY, NEW_ABILITIES, NEW_MAGIC = '7wV3QZ80', '7LIoPpG9', '2EusAP6T', '1Zsh27mS', 'i6kc1jN0'
GEAR, MATERIA = 'J1YX9kmM', 'H5jBL0Vf'
GEAR_STATS = ('fh31sk7B', 'PC97pWQj', '9NBV1XCS', 'Pn5w9dfh', '84FJM3PD', 'T8xMDAZ4')  # HP MP ATK DEF MAG SPR
GEAR_KIND, BOTH_HANDS, RANGE = '8DZGF4Nn', 'fUnkv59o', 'u2I6pR9T'  # RANGE: the lowest and highest percent of physical damage


class Tables:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.units = self.table('UNIT', UNIT)
        self.abilities, self.magic = self.table('ABILITY', ABILITY), self.table('MAGIC', MAGIC)
        self.bursts = self.table('LIMITBURST', BURST)
        self.burst_levels = self.group('LIMITBURST_LV', BURST)
        self.learned = self.group('UNIT_SERIES_LV_ACQUIRE', SERIES)
        self.gear, self.materia = self.table('EQUIP_ITEM', GEAR), self.table('MATERIA', MATERIA)
        self.families = self.group('CHAIN_FAMILY_DETAIL', 'ULAYukCb')
        self.names = self.texts('UNITS_NAME')
        own = {i: r['G4L0YIB2'] for table in (self.abilities, self.magic) for i, r in table.items() if r.get('G4L0YIB2')}
        self.skill_names = {**own, **self.texts('ABILITY_NAME'), **self.texts('MAGIC_NAME')}  # what never left Japan only has its Japanese name
        self.burst_names = self.texts('LIMIT_BURST_NAME')
        self.short = {**self.texts('ABILITY_EXPLAIN_SHORT'), **self.texts('MAGIC_EXPLAIN_SHORT')}
        self.gear_names, self.materia_names = self.texts('ITEM_EQUIP_NAME'), self.texts('MATERIA_NAME')
        self.item_names, self.esper_names = self.texts('ITEM_NAME'), self.texts('BEAST_NAME')
        self.family_names, self.tag_names = self.texts('CHAIN_FAMILY_NAME'), self.texts('UNIT_SUB_CATEGORY_NAME')

    def sold(self, season='1'):
        """Ids of the equipment in the shops of the towns of a season of the story."""
        towns = {i for i, r in self.table('TOWN', 'Gh92V3Tx').items() if r['9Pb24aSy'] == season}
        shops = {i for i, r in self.table('TOWN_STORE', 'Z20mNDvL').items() if r['Gh92V3Tx'] in towns}
        return {r['6uIYE15X'] for r in self.rows('STORE_ITEM') if r['Z20mNDvL'] in shops and r['YWF08vZS'] == '21'}

    def rows(self, name):
        with open(self.folder / f'mst_decoded/F_{name}_MST.ndjson', encoding='utf8') as f:
            for line in filter(str.strip, f):
                row = json.loads(line)
                if row:
                    yield row

    def table(self, name, key):
        return {r[key]: r for r in self.rows(name)}

    def group(self, name, key):
        out = defaultdict(list)
        for r in self.rows(name):
            out[r[key]].append(r)
        return out

    def texts(self, name):
        """English texts by id."""
        with open(self.folder / f'text_decoded/F_TEXT_{name}.ndjson', encoding='utf8') as f:
            rows = map(json.loads, filter(str.strip, f))
            return {r['key'].rsplit('_', 1)[1]: r['v'][0].strip() for r in rows if r.get('v') and r['v'][0].strip() not in ('', 'N/A', 'None')}
