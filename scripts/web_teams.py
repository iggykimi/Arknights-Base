"""Build the browser team pools from the same skills and player files as the planner."""

import json
from itertools import combinations
from pathlib import Path

from riic.excel import WORKBOOK
from riic.gamedata import all_skills
from riic.model import (
    EXP_PER_DAY,
    GLASGOW,
    GOLD_PER_DAY,
    Context,
    Roster,
    Settings,
    fac_pct,
    tp_result,
)
from riic.roster import load_roster

ROOT = Path(__file__).resolve().parents[1]


def pool(roster):
    ctx = Context(Settings())
    factories = roster.in_facility("FAC")
    posts = roster.in_facility("TP")
    if roster.has("Morgan", 2):
        posts |= GLASGOW & set(roster.owned)
    names = sorted(factories | posts)
    ids = {name: i for i, name in enumerate(names)}
    teams = {"Gold": [], "EXP": [], "LMD": []}
    for team in combinations(sorted(factories), 3):
        for kind, rate in (("Gold", GOLD_PER_DAY), ("EXP", EXP_PER_DAY)):
            value = rate * (1 + fac_pct(team, kind, roster, ctx) / 100)
            teams[kind].append([round(value, 6), *map(ids.get, team)])
    for team in combinations(sorted(posts), 3):
        if result := tp_result(team, roster, ctx):
            teams["LMD"].append([round(result.lmd, 6), *map(ids.get, team)])
    for rows in teams.values():
        rows.sort(reverse=True)
    return {
        "names": names,
        "promotions": [[roster.owned[n].elite, roster.owned[n].level] for n in names],
        "teams": teams,
    }


if __name__ == "__main__":
    skills, spelling = all_skills(WORKBOOK, ROOT / ".cache" / "gamedata")
    for player in ("iggykimi", "chiro10"):
        owned = load_roster(ROOT / "players" / player / "roster.json", spelling)
        data = pool(Roster(owned, skills))
        print(player, {key: len(rows) for key, rows in data["teams"].items()})
        (ROOT / "docs" / f"{player}.json").write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
