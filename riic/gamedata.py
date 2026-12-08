"""Base skills from the EN game data, to fill what the guide leaves out.

The guide only lists skills worth using (it drops e.g. +10-20% workers and most
order-limit skills), and sometimes only the E2 version. The game's own
``building_data.json`` has every skill; it is downloaded once, pinned to a commit
of ArknightsAssets/ArknightsGamedata, and cached under ``.cache/``.
"""

import json
import re
import urllib.request
from dataclasses import replace
from pathlib import Path

from .excel import Effect, Skill, extract_skills, operator_ids, ramp_avg

COMMIT = "ecca6444cc87b91e2a04d6a3a0c24799e8a68c0e"  # 2026-11-01, EN
URL = "https://raw.githubusercontent.com/ArknightsAssets/ArknightsGamedata/{}/en/gamedata/excel/{}"
FILES = ("building_data.json", "character_table.json")
ROOMS = {"CONTROL": "CC", "MANUFACTURE": "FAC", "TRADING": "TP", "POWER": "PP",
         "MEETING": "RR", "WORKSHOP": "WS", "HIRE": "HR", "TRAINING": "TR",
         "DORMITORY": "DORM"}  # fmt: skip
PRODUCT = {"Battle Record": "EXP", "Precious Metal": "Gold", "Originium": "Orundum"}

_NUM = r"([+-]?\d+(?:\.\d+)?)"
_ATOMS = [
    (rf"^(?:(Battle Record|Precious Metal|Originium)(?: formula related)? )?productivity {_NUM}%$",
     lambda m: {"pct": float(m[2]), "unit": PRODUCT.get(m[1])}),
    (rf"^capacity limit {_NUM}$", lambda m: {"cap": int(float(m[1]))}),
    (rf"^(?:reduces the )?Morale consumed (?:each|per) hour (?:is reduced by |by )?{_NUM}$",
     lambda m: {"self_md": float(m[1])}),
    (rf"^order acquisition efficiency {_NUM}%$", lambda m: {"pct": float(m[1])}),
    (rf"^(?:the )?order limit {_NUM}$", lambda m: {}),
    (rf"^increases the drone recovery rate by {_NUM}%$", lambda m: {"pct": float(m[1])}),
    (rf"^Clue search speed increases by {_NUM}%$", lambda m: {"pct": float(m[1])}),
    (rf"^HR contacting speed {_NUM}%$", lambda m: {"pct": float(m[1])}),
    (rf"^the production rate of byproduct increases by {_NUM}%$", lambda m: {"pct": float(m[1])}),
    (rf"^restores {_NUM} Morale per hour to all Operators (?:assigned to|in) that Dormitory$",
     lambda m: {"aoe_mr": float(m[1])}),
    ((rf"^restores {_NUM} Morale per hour to another Operator assigned to that Dormitory "
     r"whose Morale is not full$"), lambda m: {"st_mr": float(m[1])}),
    (rf"^self Morale recovered (?:per hour )?{_NUM}(?: per hour)?$", lambda m: {"self_mr": float(m[1])}),
]  # fmt: skip


def clean(text: str) -> str:
    """Drop rich-text tags, the "When this Operator is assigned to X," lead and the
    "(Only the strongest effect ...)" notes."""
    text = re.sub(r"<[^>]*>", "", text or "")
    # Only the bare "assigned to <building>," lead: anything else ("and Gummy is in a
    # Trading Post", "with Amiya", "if Ines is...") is a condition and must stay.
    text = re.sub(
        r"^When this Operator is assigned to (?:a|an|the) (?:Factory|Trading Post|Power Plant|"
        r"Reception Room|Control Center|Dormitory|Workshop|HR Office|Training Room)"
        r"(?: to process any material)?, ",
        "",
        text,
    )
    return re.sub(r"\s*\([^)]*(?:strongest|most effective)[^)]*\)", "", text).strip()


# The game's four ways of writing a ramp -> (start, per hour, end); counted as the
# first-12 h mean, like the guide does.
_RAMPS = [
    ((r"(?:productivity|drone recovery rate is) \+(\d+)% in the first hour and thereafter "
     r"\+(\d+)% per hour, up to \+(\d+)%"), lambda m: (m[1], m[2], m[3])),
    (r"productivity per hour \+(\d+)%, up to \+(\d+)%", lambda m: ("0", m[1], m[2])),
    ((r"Clue search speed increases by (\d+)%, then by another (\d+)% per hour, up to a "
     r"maximum of (\d+)%"), lambda m: (m[1], m[2], m[3])),
]  # fmt: skip


def parse_description(text: str) -> Effect | None:
    """Simple skills only; anything with a condition returns None."""
    fields: dict = {}
    for pattern, parts in _RAMPS:
        if m := re.search(pattern, text):
            start, per_hour, end = (float(x) for x in parts(m))
            fields["pct"] = ramp_avg(start, end, per_hour)
            text = (text[: m.start()] + text[m.end() :]).strip(" ,.")
            if not text:
                return Effect(**fields)
    for atom in re.split(r",? and |; furthermore, |, ", text.rstrip(".")):
        for pattern, build in _ATOMS:
            if m := re.match(pattern, atom.strip()):
                fields.update(build(m))
                break
        else:
            return None
    return Effect(**fields)


# Skill families that other skills count (Mizuki, Dorothy, Bryophyta, Highmore).
TAGS = {"Standardization": "Standard", "Rhine Tech": "Rhine Tech", "Metalwork": "Metalwork",
        "Pinus Sylvestris": "Pinus Sylverstris"}  # fmt: skip


def _tagged(effect: Effect | None, buff_name: str) -> Effect | None:
    tag = next((v for k, v in TAGS.items() if k in buff_name), None)
    return replace(effect, tag=tag) if effect and tag else effect


def download(cache: Path) -> Path:
    folder = cache / COMMIT[:12]
    folder.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if not (folder / name).exists():
            tmp = folder / (name + ".part")
            urllib.request.urlretrieve(URL.format(COMMIT, name), tmp)
            tmp.replace(folder / name)
    return folder


# Amiya's class variants live in patch_table, not character_table. They have no base
# skills of their own: in the base they are Amiya.
PATCH_NAMES = {"char_1001_amiya2": "Amiya (Guard)", "char_1037_amiya3": "Amiya (Medic)"}


def char_names(folder: Path, excel_names: dict[str, str]) -> dict[str, str]:
    """Char id -> operator name, in the guide's spelling where the guide has it
    (``excel_names``: char id -> guide name)."""
    chars = json.loads((folder / "character_table.json").read_text(encoding="utf-8"))
    return {cid: c["name"] for cid, c in chars.items()} | PATCH_NAMES | excel_names


_COND_MD = re.compile(
    r"\b(?:if |when |for each |for every |all Operators|other buildings|working Operators|Sakiko)",
    re.IGNORECASE,
)
_SELF_MD_RE = re.compile(
    rf"(?:reduces the |self )?Morale (?:consumed|loss) (?:each|per) hour"
    rf"(?: is reduced by| by)? {_NUM}"
)


def extract_self_md(text: str) -> float:
    """Unconditional self morale drain from a cleaned game skill description.

    Clauses gated on a partner, room state or other operators are skipped so
    they are not misattributed as flat drain; those are handled in ``hours()``."""
    total = 0.0
    for clause in re.split(r"(?<!\d)[.;](?!\d)\s*", text):
        if _COND_MD.search(clause):
            continue
        for m in _SELF_MD_RE.finditer(clause):
            total += float(m[1])
    return total


def load_skills(folder: Path, excel_names: dict[str, str]) -> list[Skill]:
    """Every base skill in the game, named like the guide where the guide has the
    character (``excel_names``: char id -> guide name)."""
    names = char_names(folder, excel_names)
    stars = rarities(folder, excel_names)
    building = json.loads((folder / "building_data.json").read_text(encoding="utf-8"))
    skills = []
    for cid, entry in building["chars"].items():
        name = names.get(cid)
        if not name:
            continue
        rarity = stars.get(name, 0)
        for slot_idx, slot in enumerate(entry["buffChar"]):
            for data in slot["buffData"]:
                buff = building["buffs"][data["buffId"]]
                facility = ROOMS.get(buff["roomType"])
                if not facility:
                    continue
                phase = data["cond"]["phase"]
                elite = phase if isinstance(phase, int) else int(str(phase)[-1])
                level = data["cond"]["level"]
                raw = re.sub(r"<[^>]*>", "", buff["description"] or "")
                text = clean(buff["description"])
                general_ws = facility != "WS" or "to process any material" in raw
                skills.append(
                    Skill(
                        operator=name,
                        facility=facility,
                        elite=elite,
                        level=level if level > 1 else None,
                        text=text,
                        effect=_tagged(parse_description(text), buff["buffName"])
                        if general_ws
                        else None,
                        sheet="gamedata",
                        cell=f"gamedata:{data['buffId']}",
                        section="General Crafters" if facility == "WS" and general_ws else "",
                        slot=slot_idx,
                        rarity=rarity,
                        game_self_md=extract_self_md(text),
                    )
                )
    return skills


def _match_game_skill(s: Skill, candidates: list[Skill]) -> Skill | None:
    """Match an Excel skill to its corresponding in-game buff slot when unambiguous."""
    if not candidates:
        return None
    same_el = [g for g in candidates if g.elite == s.elite and (s.level is None or g.level == s.level)]
    # A self-MD-only Excel clause (e.g. Spuria's E2 note for an E0 slot 1 skill) should only
    # match a game skill that actually has self_md, not an unrelated pct slot at the same elite.
    if s.effect is not None and not s.effect.pct and not s.effect.cap and not s.effect.st_mr and not s.effect.aoe_mr and s.effect.self_md:
        md_cands = [g for g in candidates if g.game_self_md and abs(g.game_self_md - s.effect.self_md) < 1e-6]
        if len({g.slot for g in md_cands}) == 1:
            return md_cands[0]
    pool = same_el or [g for g in candidates if g.elite == s.elite] or candidates
    if len({g.slot for g in pool}) == 1:
        # Prefer exact level match when a slot has e.g. E0 L1 and E0 L30 (Durin).
        exact = [g for g in pool if g.level == s.level]
        return exact[0] if exact else pool[0]
    if s.effect is not None:
        # Disambiguate multi-slot same-elite skills by numeric shape (e.g. Podenco, Marcille).
        se = s.effect
        by_shape = [
            g
            for g in pool
            if g.effect is not None
            and (bool(g.effect.pct), bool(g.effect.st_mr), bool(g.effect.aoe_mr))
            == (bool(se.pct), bool(se.st_mr), bool(se.aoe_mr))
            and (s.facility != "FAC" or bool(g.effect.cap) == bool(se.cap))
        ]
        if len({g.slot for g in by_shape}) == 1:
            return by_shape[0]
        # Numeric Excel skill when only one game slot parses numerically; or CAP-only slot.
        parsed = [g for g in pool if g.effect is not None]
        if se.pct and len({g.slot for g in parsed}) == 1:
            return parsed[0]
        unparsed = [g for g in pool if g.effect is None]
        if not se.pct and se.cap and len({g.slot for g in unparsed}) == 1:
            return unparsed[0]
    return None


def fill_gaps(excel: list[Skill], game: list[Skill]) -> list[Skill]:
    """The guide's skills annotated with in-game slot and rarity, plus each game
    skill slot/promotion the guide does not cover."""
    by_op_fac: dict[tuple[str, str], list[Skill]] = {}
    op_rarity: dict[str, int] = {}
    for g in game:
        by_op_fac.setdefault((g.operator, g.facility), []).append(g)
        if g.rarity:
            op_rarity[g.operator] = g.rarity

    annotated: list[Skill] = []
    covered_slots: set[tuple[str, str, int, int, int | None]] = set()
    covered_unmatched: set[tuple[str, str, int]] = set()
    for s in excel:
        rarity = op_rarity.get(s.operator, s.rarity)
        match = _match_game_skill(s, by_op_fac.get((s.operator, s.facility), []))
        if match is not None:
            s = replace(s, slot=match.slot, rarity=rarity, game_self_md=match.game_self_md)
            covered_slots.add((s.operator, s.facility, match.slot, s.elite, s.level))
        else:
            s = replace(s, rarity=rarity)
            covered_unmatched.add((s.operator, s.facility, s.elite))
        annotated.append(s)

    extras = [
        g
        for g in game
        if (g.operator, g.facility, g.slot, g.elite, g.level) not in covered_slots
        and (g.operator, g.facility, g.elite) not in covered_unmatched
    ]
    return annotated + extras


def all_skills(workbook: Path, cache: Path) -> tuple[list[Skill], dict[str, str]]:
    """The guide's skills, completed with the game's, and char id -> operator name."""
    folder, excel_names = download(cache), operator_ids(workbook)
    game = load_skills(folder, excel_names)
    return fill_gaps(extract_skills(workbook), game), char_names(folder, excel_names)


def rarities(folder: Path, excel_names: dict[str, str]) -> dict[str, int]:
    """Operator -> stars (1-6), named like the guide."""
    chars = json.loads((folder / "character_table.json").read_text(encoding="utf-8"))
    return {
        excel_names.get(cid) or c["name"]: int(str(c["rarity"])[-1])  # "TIER_5" -> 5
        for cid, c in chars.items()
        if cid.startswith("char_")  # traps and tokens reuse operator names
    }
