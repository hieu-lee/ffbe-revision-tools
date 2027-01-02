# FFBE ReVision Tools

Every unit of [FFBE ReVision](https://jeu.ffberevival.fr/?lang=en), the online fan server of Final Fantasy Brave Exvius, with exact numbers: https://hieu-lee.github.io/ffbe-revision-tools/

- **New**: the newest units and those of the next patch with highlights and ranks, the patches after it, and what updates changed.
- **Units**: a table of all units against the dimensions, with filters for role, element, stars, and out now or planned.
- **Ranks**: more than 130 dimensions, from magic damage and DEF break to dispel and stealing. Each shows value, uptime, target, cost and skill.
- **Unit pages**: highlights, the place in every dimension, stats, equipment, all skills in plain English, later forms with their dates, trust reward, chain partners.
- **Compare**: up to six units side by side.
- **For language models**: WebMCP tools in the page, plain JSON at stable addresses, and [llms.txt](https://hieu-lee.github.io/ffbe-revision-tools/llms.txt).

Ranked are the units that are out, in the highest form they have today, and on request the units of the next two months in the form they come out with. The window moves by itself, and an awakening counts once it is out.

The overall place tells how much stronger a team gets with a unit: each joins many teams of other ranked units against real bosses, with the build that helps most, and its worth is split into damage, support, defence, healing and control.

How ranks, uptime and damage are calculated is told on the page [How it works](https://hieu-lee.github.io/ffbe-revision-tools/#/about).

## How it stays up to date

| What | From | How |
|---|---|---|
| Which units are out, their stars, new awakenings, release dates, changes by updates, grades | the public pages of the project | by itself, six times a day: `.github/workflows/site.yml` runs `tools/update.py`, which checks its result, commits it when something changed (at least the votes of the players, once a day), and publishes the site |
| Skills, stats, equipment, trust rewards, pictures | the files of the game | by hand on a PC that has the game, after an update of the game that changes units |

The game files already hold most units long before they come out, so a unit has its page and highlights early, and usually gets its ranks among the others on the day it appears in the collection, without this PC. One that the files do not have yet is listed without numbers. One that came out or was changed by an update after the files were read carries a warning.

The job reads four pages with a pause between them. When the collection, the schedule or the list of updates looks different than expected it changes nothing and fails, so that GitHub sends a mail; without the page of the grades it keeps the old ones and leaves a warning at the run. Nothing here ever talks to the game server or needs an account.

### Reading the game files again

`tools/units.py` reads the master tables in their plain form: folders `mst_decoded` and `text_decoded` with one JSON row a line, as [ffbe-cli](https://github.com/hieu-lee/ffbe-cli) writes them. It only reads.

```sh
python3 tools/units.py <folder with mst_decoded/ and text_decoded/> [YYYY-MM-DD of the tables]
python3 tools/art.py <folder with the .cpk packs of the game>     # only for new units; needs Pillow
python3 tools/build.py                                            # ranks and lists anew
npm test
```

`units.py` ends with the effect types it cannot read; those need a line in `tools/effects.py`.

## How it is made

Plain HTML, CSS and JavaScript in `docs/`, without dependencies or a build step for the code. The tools need Python 3.12 or newer and nothing else (`art.py` also Pillow), the tests also Node 20.

| File | Job |
|---|---|
| `tools/tables.py` | reads the tables |
| `tools/effects.py` | one handler for each type of effect: its English line, its facts, its hits |
| `tools/kit.py` | all skills of a unit, with the skills that they start or unlock |
| `tools/score.py`, `tools/dims.py` | uptime, damage, and one best value for each dimension |
| `tools/units.py` | writes `docs/data/units/` and `data/kits.json`, the same for the calculation of teams |
| `tools/bosses.py` | made `data/bosses.json`, small profiles of 53 bosses, from battle tables that are not in this repository |
| `tools/builds.py` | the builds that are worth a look for a unit: one weapon, one for both hands or two, with weapons from the shops of Season 1 and materia from the trust rewards of the units that are out when the files are read, and its own trust reward when that is a weapon or a trait |
| `tools/team.py` | how much stronger a team gets with a unit; the result is kept in `data/worth.json` and made anew, in about half a minute, when a unit comes or changes |
| `tools/web.py`, `tools/update.py` | the public pages and the update job; state in `data/` |
| `tools/build.py` | ranks, highlights and lists: `docs/data/*.json` |
| `tools/art.py`, `tools/cpk.py` | pictures of the units |
| `docs/js/lib.js`, `docs/js/words.js`, `docs/js/tools.js` | the questions one can ask, how words lead to dimensions, and the WebMCP tools that ask them |
| `docs/js/pages/` | the pages |

```sh
npm start        # http://localhost:8080
npm test
```

### WebMCP

The proposal is still moving. The page offers its tools through `window.toolManager` (draft of December 2026), or `document.modelContext` and `navigator.modelContext` of earlier versions. Without any of them, scripts can use `ffbeTools.list()` and `ffbeTools.call(name, input)`. In Chrome the trial needs a token of the site or the flag for testing WebMCP.

## Credit

Data and rules: the [FFBE ReVision project](https://jeu.ffberevival.fr/?lang=en) and its guides. This is an unofficial fan project without any income, not made or endorsed by the ReVision project, Square Enix or gumi. FINAL FANTASY BRAVE EXVIUS, its art, names and data belong to Square Enix, gumi and their partners.
