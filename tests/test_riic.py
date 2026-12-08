"""Checks against the real rosters, workbook, and EN game data. Expected numbers come
from the guide's own cells (cited next to each assertion) and building_data.json."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from riic import model, promotions
from riic.excel import WORKBOOK, extract_skills, missing_workbook, norm, operator_ids
from riic.gamedata import (
    ROOMS,
    char_names,
    clean,
    download,
    fill_gaps,
    load_skills,
    parse_description,
    rarities,
)
from riic.model import (
    CLOSURE_MULT,
    EXP_PER_DAY,
    LMD_PER_GOLD,
    PROVISO_MULT,
    TP_LMD_PER_DAY,
    Context,
    Roster,
    Settings,
    Shift,
    TPResult,
    allocate_shifts,
    cc_buffs,
    drone_days,
    economy,
    fac_pct,
    hours,
    hr_pct,
    pp_pct,
    rr_pct,
    self_md,
    tp_result,
)
from riic.optimize import Plan, _production, all_assigned, build_plan, evaluate_plan
from riic.roster import Owned, load_roster

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data"


@pytest.fixture(scope="session")
def workbook():
    # The guide is not in the repo (see README): everything read from it skips.
    if not WORKBOOK.is_file():
        pytest.skip(missing_workbook(WORKBOOK))
    return WORKBOOK


@pytest.fixture(scope="session")
def guide_skills(workbook):
    return extract_skills(workbook)


@pytest.fixture(scope="session")
def game_skills(workbook):
    return load_skills(download(ROOT / ".cache" / "gamedata"), operator_ids(workbook))


@pytest.fixture(scope="session")
def skills(guide_skills, game_skills):
    return fill_gaps(guide_skills, game_skills)


@pytest.fixture(scope="session")
def names(workbook):
    return char_names(download(ROOT / ".cache" / "gamedata"), operator_ids(workbook))


@pytest.fixture(scope="session")
def roster(skills, names):
    # Frozen copies of players/*/roster.json: a new promotion must not break a test.
    return Roster(load_roster(DATA / "iggykimi.json", names), skills)


@pytest.fixture(scope="session")
def chiro10(skills, names):
    return Roster(load_roster(DATA / "chiro10.json", names), skills)


def ctx_with(cc, r, ines=False, **kwargs):
    s = kwargs.pop("settings", Settings())
    ctx = Context(s, ines_working=ines, **kwargs)
    ctx.cc = cc_buffs(cc, r, s)
    return ctx


def test_roster_reads_char_ids(roster):
    o = roster.owned
    assert o["Ch'en Alter 2"].elite == 2  # char_1050_chen3, "Dawnstreak" in Krooster
    assert "Ch'en Alter" not in o
    assert o["Lumen"].elite == 1  # the old CSV said E2
    assert o["Melantha"].elite == 1  # Krooster shows "Maxed"
    assert o["Valkáris"].elite >= 0  # Krooster spells her "Varkáris"
    assert o["Warmy"].elite == 0
    assert o["Durin"].level == 30


@pytest.mark.parametrize("which", ["roster", "chiro10"])
def test_every_owned_operator_has_skills(which, request, skills):
    # Krooster's "Varkáris" once kept Valkáris out of every plan without an error.
    r = request.getfixturevalue(which)
    no_skills = {"Amiya (Guard)", "Amiya (Medic)"}  # not in building_data: they are Amiya
    assert sorted(set(r.owned) - no_skills - {s.operator for s in skills}) == []


def test_chiro10_promotions(chiro10):
    o = chiro10.owned
    assert len(o) == 272
    assert (o["Amiya"].elite, o["Amiya"].level, o["Amiya"].potential) == (2, 60, 6)
    assert "Amiya (Guard)" in o and "Amiya (Medic)" in o


def test_drones_follow_the_game():
    """240 drones a day (laborRecoverTime) x 3 min BASE work each (tradingReduceTimeUnit)
    at +0% recovery. Drones are ADDITIVE base time: they scale with order multipliers
    (Proviso/Closure) but NOT with operator speed pct!"""
    folder = download(ROOT / ".cache" / "gamedata")
    b = json.loads((folder / "building_data.json").read_text(encoding="utf-8"))
    base = 86400 / b["laborRecoverTime"] * b["tradingReduceTimeUnit"] / 86400
    assert base == pytest.approx(0.5)
    for pct, mult, lpg in [
        (0, 1.0, LMD_PER_GOLD),
        (100, 1.0, LMD_PER_GOLD),  # speed +100% must NOT double drone LMD!
        (80, PROVISO_MULT[2], LMD_PER_GOLD),
        (94, CLOSURE_MULT, 600.0),
    ]:
        tp = TPResult(pct, mult, lpg)
        for drone_pct in (0, 10, 78):
            out = economy([(0, "Gold")] * 10, [tp], drone_pct, Settings())
            expected = tp.lmd + TP_LMD_PER_DAY * mult * base * (1 + drone_pct / 100)
            assert out.lmd == pytest.approx(expected)
    # PP!B5: each +10% recovery adds +5% base TP output (independent of TP speed pct).
    tp_fast = TPResult(100, 1.0, LMD_PER_GOLD)
    plus_10 = economy([(0, "Gold")] * 10, [tp_fast], 10, Settings()).lmd
    plus_0 = economy([(0, "Gold")] * 10, [tp_fast], 0, Settings()).lmd
    assert plus_10 - plus_0 == pytest.approx(0.05 * TP_LMD_PER_DAY)


def test_drones_prefer_exp_over_gold_plus_tp_in_steady_state():
    """Once natural TP gold demand is met, leftover drones yield 16.67 EXP/drone in an
    EXP FAC vs at most 12.80 LMD/drone when split between Gold FAC and Proviso TP."""
    s = Settings(exp_weight=1.0)
    # 2 Gold FACs at +100% = 80 gold/day; 1 EXP FAC at +100% = 16,000 EXP/day.
    # 2 TPs needing ~90 gold/day -> drones first fill the 10-gold deficit in Gold FAC,
    # and the remaining drones go to EXP FAC rather than Gold FAC + Proviso TP.
    facs = [(100.0, "Gold"), (100.0, "Gold"), (100.0, "EXP")]
    tps = [
        TPResult(80.0, PROVISO_MULT[2], LMD_PER_GOLD),  # ~57.3 gold
        TPResult(60.0, 1.0, LMD_PER_GOLD),  # ~32.8 gold -> total 90.2 gold
    ]
    out = economy(facs, tps, 78.0, s)
    assert out.drones.gold_fac == pytest.approx((tps[0].gold + tps[1].gold - 80.0) / 20.0, abs=1e-4)
    assert out.drones.exp_fac == pytest.approx(drone_days(78.0) - out.drones.gold_fac, abs=1e-4)
    assert sum(out.drones.tp) == pytest.approx(0.0, abs=1e-6)
    assert out.exp == pytest.approx(EXP_PER_DAY * 2 + out.drones.exp_fac * EXP_PER_DAY)


def test_shared_depot_allows_cross_shift_gold_balance():
    """Gold made in Shift B can feed Shift A's TPs without stalling."""
    s = Settings()
    tp = TPResult(100.0, 1.0, LMD_PER_GOLD)  # needs 41.06 gold/day
    # Shift A makes 20 gold (deficit 21.06), Shift B makes 62 gold (total 82 + drones).
    a, b = allocate_shifts(
        [
            ([(0.0, "Gold"), (100.0, "EXP")], [tp], 0.0),
            ([(100.0, "Gold"), (110.0, "Gold")], [tp], 0.0),
        ],
        s,
    )
    # Total gold made (20 + 40 + 42 = 102) exceeds both TPs' natural need (82.12), so
    # neither shift stalls and surplus gold is sold by drones (at 500 LMD/gold).
    assert a.lmd >= tp.lmd - 1e-6
    assert b.lmd >= tp.lmd - 1e-6
    assert a.lmd + b.lmd == pytest.approx((20 + 40 + 42) * LMD_PER_GOLD)


def test_skill_clauses(skills):
    by = {(s.operator, s.facility, s.elite, s.level): s for s in skills}
    gravel = by[("Gravel", "FAC", 1, None)].effect
    assert (gravel.pct, gravel.product, gravel.tag) == (
        35,
        "Gold",
        "Metalwork",
    )  # FAC!F86
    assert by[("Vermeil", "FAC", 0, None)].effect.self_md == -0.25  # FAC!B33
    assert by[("Durin", "DORM", 0, None)].effect.aoe_mr == 0.2  # DORM!D94 "E0/0 lvl 30"
    assert by[("Durin", "DORM", 0, 30)].effect.aoe_mr == 0.25
    assert ("Kal'tsit Alter", "WS", 2, None) in by  # NEW!B14, Kal'tsit·Esperanta


def test_guide_numbers_match_the_game(roster, guide_skills, game_skills):
    """Every number read from the guide for an owned operator is in the game's text,
    alone or as the sum of two skills (the guide adds Whislash's 30% + 25%)."""
    game: dict[tuple[str, str], str] = {}
    for s in game_skills:
        game[(s.operator, s.facility)] = game.get((s.operator, s.facility), "") + " " + s.text
    wrong = []
    for s in guide_skills:
        if s.operator not in roster.owned or not s.effect or not s.effect.pct:
            continue
        if "ramp" in s.text:
            continue  # stored as a 12 h mean; test_model_matches_game_slots checks it
        text = game.get((s.operator, s.facility))
        if text is None:
            continue
        nums = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)%", text)]
        sums = {a + b for i, a in enumerate(nums) for b in nums[i + 1 :]}
        if abs(s.effect.pct) not in set(nums) | sums:
            wrong.append(f"{s.operator} {s.facility} E{s.elite}: {s.text} | game: {text}")
    assert not wrong, "\n".join(wrong)


def test_one_spelling_per_operator(skills):
    # "Mlynar" (op sheet) vs "Młynar" once split Młynar's skills from his roster entry.
    spellings: dict[str, set[str]] = {}
    for s in skills:
        spellings.setdefault(norm(s.operator), set()).add(s.operator)
    assert {k: v for k, v in spellings.items() if len(v) > 1} == {}


@pytest.mark.parametrize("which", ["roster", "chiro10"])
def test_model_matches_game_slots(which, request, workbook):
    """For every owned operator in both rosters, the %, CAP, DORM MR and self_md the
    model uses equal the game's exact buff-slot rules."""
    r = request.getfixturevalue(which)
    folder = download(ROOT / ".cache" / "gamedata")
    building = json.loads((folder / "building_data.json").read_text(encoding="utf-8"))
    ids = {v: k for k, v in operator_ids(workbook).items()}
    wrong, compared = [], 0
    for op, o in r.owned.items():
        entry = building["chars"].get(ids.get(op, ""))
        if not entry:
            continue
        found: dict[str, list] = {}
        for slot in entry["buffChar"]:
            reached = [
                d for d in slot["buffData"]
                if (int(str(d["cond"]["phase"])[-1]), d["cond"]["level"]) <= (o.elite, o.level or 1)
            ]  # fmt: skip
            if reached:
                buff = building["buffs"][reached[-1]["buffId"]]
                if (fac := ROOMS.get(buff["roomType"])) in ("FAC", "TP", "PP", "RR", "HR", "DORM"):
                    found.setdefault(fac, []).append(parse_description(clean(buff["description"])))
        for fac, effects in found.items():
            if None in effects or op in model.MODELLED.get(fac, ()):
                continue  # conditional skills have their own formula and test
            compared += 1
            m_effs = r.effects(op, fac)
            if fac in ("FAC", "TP", "PP", "RR", "HR"):
                game_pct = sorted(round(e.pct, 2) for e in effects if e.pct)
                mine_pct = sorted(round(e.pct, 2) for e in m_effs if e.pct)
                if game_pct != mine_pct:
                    wrong.append(f"{op} {fac} pct: game {game_pct} model {mine_pct}")
            if fac == "FAC" and sum(e.cap for e in effects) != sum(e.cap for e in m_effs):
                wrong.append(f"{op} FAC cap mismatch")
            if fac == "DORM":
                g_mr = (max(e.aoe_mr for e in effects), max(e.st_mr for e in effects))
                m_mr = (
                    max((e.aoe_mr for e in m_effs), default=0.0),
                    max((e.st_mr for e in m_effs), default=0.0),
                )
                if g_mr != m_mr:
                    wrong.append(f"{op} DORM MR: game {g_mr} model {m_mr}")
            if round(sum(e.self_md for e in effects), 3) != round(self_md(op, fac, r), 3):
                wrong.append(f"{op} {fac} self_md mismatch")
    assert compared > 80
    assert not wrong, "\n".join(wrong)


def test_all_operators_e2_no_slot_double_counting(skills, names):
    """Verify no operator in the entire game gets double-counted across E0/E2 slots
    (SilverAsh, Croissant, Bison, Sand Reckoner, Asbestos regression)."""
    folder = download(ROOT / ".cache" / "gamedata")
    building = json.loads((folder / "building_data.json").read_text(encoding="utf-8"))
    all_e2 = {names[cid]: Owned(names[cid], 2, 90, 6) for cid in building["chars"] if cid in names}
    r = Roster(all_e2, skills)
    assert [e.pct for e in r.effects("SilverAsh", "TP")] == [20.0]
    assert [e.pct for e in r.effects("Croissant", "TP")] == [30.0]
    assert [e.pct for e in r.effects("Bison", "TP")] == [30.0]
    assert [e.pct for e in r.effects("Sand Reckoner", "TP")] == [30.0]
    asb = r.effects("Asbestos", "FAC")
    assert sorted(e.pct for e in asb if e.pct) == [25.0]
    assert sum(e.cap for e in asb) == 4


def test_rule_names_exist(skills):
    # "Greythroat" vs "GreyThroat" once kept a Smiley out of every plan.
    known = {s.operator for s in skills}
    groups = {
        "SMILEYS": model.SMILEYS, "BSW": model.BSW, "ELITE_OPS": model.ELITE_OPS,
        "LGD": model.LGD, "A1": model.A1, "GLASGOW": model.GLASGOW, "LATERANO": model.LATERANO,
        "DURINS": model.DURINS, "SUI": model.SUI, "RHINE": model.RHINE, "SIRACUSA": model.SIRACUSA,
        "ROBOTS": model.ROBOTS, "CC_PRODUCTIVE": model.CC_PRODUCTIVE, **model.MODELLED,
    }  # fmt: skip
    assert {k: sorted(set(v) - known) for k, v in groups.items() if set(v) - known} == {}


def test_game_data_fills_what_the_guide_leaves_out(roster):
    beagle = roster.effects("Beagle", "FAC")  # +10%, +6 CAP: only in the game data
    assert [(e.pct, e.cap) for e in beagle] == [(10, 6)]
    assert roster.better_orders["Mitm"] == 0  # guide lists only Mitm's E2 TP skill
    assert "Ines" in roster.in_facility("HR")


def test_robot_pp_bonus_requires_level_30(roster, chiro10, skills):
    # PP!L100: PhonoR-0's +5% with Logos unlocks at E0 lvl 30.
    # iggykimi has PhonoR-0 at L30 (+20%), chiro10 has PhonoR-0 at L15 (+15%).
    ctx = Context(Settings(), logos_trainer=True)
    assert pp_pct("PhonoR-0", roster, ctx) == 20.0
    assert pp_pct("PhonoR-0", chiro10, ctx) == 15.0
    # PP!J102: Friston-3's +5% with Kal'tsit unlocks at E0 lvl 30.
    ctx_k = ctx_with(("Kal'tsit",), roster)
    assert pp_pct("Friston-3", roster, ctx_k) == 20.0
    low = Roster({**roster.owned, "Friston-3": Owned("Friston-3", 0, 1, 1)}, skills)
    assert pp_pct("Friston-3", low, ctx_k) == 15.0


def test_morale_rules_and_self_md(roster):
    # Almond E0 must not double-count self_md across FAC!N241 and SPECIAL!B256.
    assert self_md("Almond", "FAC", roster) == pytest.approx(0.25)
    assert self_md("Mitm", "TP", roster) == pytest.approx(-0.25)
    assert self_md("Spuria", "PP", roster) == pytest.approx(-0.30)
    # Closure is a CC-only Smiley, NOT base-wide MD without Młynar E2.
    sh_closure = Shift(("Closure",), [(("Gravel", "Haze", "Totter"), "Gold")], [], [], (), None)
    assert hours("Closure", "CC", sh_closure, roster) == pytest.approx(24 / (0.75 - 0.05))
    assert hours("Gravel", "FAC", sh_closure, roster) == pytest.approx(24 / (0.75 - 0.10))
    # Wiš'adel E2 + Civilight (-0.20) and Młynar E2 + 1 Smiley (-0.05) do NOT stack: max applies.
    sh_both = Shift(
        ("Wiš'adel", "Civilight Eterna", "Młynar"),
        [(("Gravel", "Haze", "Totter"), "Gold")],
        [],
        [],
        (),
        None,
    )
    assert hours("Gravel", "FAC", sh_both, roster) == pytest.approx(24 / (0.75 - 0.10 - 0.20))


def test_only_promoted_skills_count(roster):
    ctx = ctx_with((), roster)
    # Warmy's +30% Gold needs E2 (FAC!L86); she is E0.
    assert fac_pct(("Purestream", "Warmy", "Almond"), "Gold", roster, ctx) == 3 + 40 + 25


def test_mizuki_standard_team(roster):
    # FAC!J142: Mizuki + 2 Standards = +90%, plus the lvl 3 innate 3%.
    ctx = ctx_with((), roster)
    assert fac_pct(("Mizuki", "Jessica", "Vanilla"), "EXP", roster, ctx) == 93


def test_bubble_counts_big_capacity_triple(roster):
    # FAC!B108: Bubble E1 gives 1%/CAP for operators adding <=16 CAP, 3%/CAP above.
    # Bubble 10 CAP, Bena 17 CAP and -20% (FAC!J106), Ceobe 8 CAP + 12 h ramp (FAC!H112).
    ctx = ctx_with((), roster)
    expected = 3 + 10 + 3 * 17 - 20 + 8 + 23.75
    assert fac_pct(("Bubble", "Bena", "Ceobe"), "Gold", roster, ctx) == pytest.approx(expected)


def promoted(roster, skills, **elites):
    owned = {n: replace(o, elite=elites.get(n, o.elite)) for n, o in roster.owned.items()}
    return Roster(owned, skills)


def test_promoted_skills(roster, skills):
    r = promoted(roster, skills, **{"Fang Alter": 2, "Vigil": 2})
    ctx = ctx_with((), r)
    # FAC!J188: Fang Alter + Fang + Kroos, +70-85% before the lvl 3 innate.
    assert 70 <= fac_pct(("Fang Alter", "Fang", "Kroos"), "Gold", r, ctx) - 3 <= 85
    # TP!F244: Vigil E2 gives 40% with a lvl 3 RR.
    assert tp_result(("Vigil",), r, ctx).pct == 3 + 40


def test_guide_team_numbers(skills):
    """Teams whose final number the guide publishes, with the promotions it assumes."""
    elites = {
        "Bubble": 1, "Vulcan": 2, "Ceobe": 2, "Dorothy": 2, "Silence Alter": 2,
        "Ptilopsis": 2, "Exusiai": 2, "Texas": 2, "Lappland": 2, "Exusiai Alter": 2,
        "Archetto": 2, "Lemuen": 2, "Ch'en": 2, "Vigil": 2, "Ines": 2,
        "Weedy": 2, "Eunectes": 2, "Purestream": 1, "Snegurochka": 1,
        "Pozëmka": 2, "Bellone": 2, "Bryophyta": 2, "Gravel": 1, "Haze": 1,
        "Thorns Alter": 2, "Nasti": 2, "Vina Victoria": 2, "Morgan": 2,
        "Pramanix Alter": 2, "SilverAsh Alter": 2, "Windscoot": 1, "Swire": 0,
        "Hoshiguma Alter": 2, "Surfer": 2, "Almond": 2, "Mantra": 2, "Mr.Nothing": 0,
    }  # fmt: skip
    r = Roster({n: Owned(n, e, 90, 1) for n, e in elites.items()}, skills)
    ctx = ctx_with((), r)
    fac = fac_pct(("Bubble", "Vulcan", "Ceobe"), "Gold", r, ctx) - 3
    assert 90 <= fac <= 95  # FAC!J94
    assert fac_pct(("Dorothy", "Silence Alter", "Ptilopsis"), "Gold", r, ctx) - 3 == 95  # FAC!J166
    assert tp_result(("Exusiai", "Texas", "Lappland"), r, ctx).pct - 3 == 100  # TP!J81
    assert tp_result(("Exusiai Alter", "Archetto", "Lemuen"), r, ctx).pct - 3 == 115  # BIN!F1607
    # Automation teams (SPECIAL!J88, SPECIAL!J114)
    assert (
        fac_pct(("Weedy", "Eunectes", "Purestream"), "Gold", r, ctx_with((), r, pp_count=4)) - 3
        == 140
    )
    assert (
        fac_pct(("Weedy", "Purestream", "Snegurochka"), "Gold", r, ctx_with((), r, pp_count=5)) - 3
        == 145
    )
    # Pozëmka E2 (TP!B74: 30% with 2 Gold FACs + 4 Durins, 35% with 3 Gold FACs + 4 Durins)
    assert (
        tp_result(("Pozëmka",), r, ctx_with((), r, gold_facs=2, durins_in_base=4)).pct - 3 == 30
    )
    assert (
        tp_result(("Pozëmka",), r, ctx_with((), r, gold_facs=3, durins_in_base=4)).pct - 3 == 35
    )
    # Bellone E2 (NEW!B118: 30% alone, 40% with Vigil in base)
    assert tp_result(("Bellone",), r, ctx_with((), r, vigil_in_base=False)).pct - 3 == 30
    assert tp_result(("Bellone",), r, ctx_with((), r, vigil_in_base=True)).pct - 3 == 40
    # Bryophyta E2, Thorns Alter E2, Nasti E2 (FAC!B240:H245)
    assert fac_pct(("Bryophyta", "Gravel", "Haze"), "Gold", r, ctx) - 3 == 30 + 35 + 30 + 15
    assert fac_pct(("Thorns Alter",), "Gold", r, ctx) - 3 == 36
    assert fac_pct(("Nasti",), "Gold", r, ctx_with((), r, rhine_in_base=5)) - 3 == 40
    # Vina Victoria (TP!H155)
    assert tp_result(("Vina Victoria",), r, ctx).pct - 3 == 30
    assert tp_result(("Vina Victoria", "Morgan"), r, ctx).pct - 3 == 40 + 20
    # Swire & Hoshiguma Alter + Ch'en in CC (CC!D199, CC!D222)
    assert cc_buffs(("Swire", "Hoshiguma Alter", "Ch'en"), r, Settings()).tp == 7
    assert cc_buffs(("Hoshiguma Alter", "Ch'en"), r, Settings()).fac == 3
    # Pramanix Alter HR + SilverAsh Alter CC
    assert hr_pct("Pramanix Alter", r, ctx_with(("SilverAsh Alter",), r)) == 5 + 45
    # RR pairs + Windscoot + Mr.Nothing HR bonus + Surfer non-self-trigger
    rr = Settings().rr_bonus
    assert rr_pct(("Ch'en", "Vigil"), r, ctx) - rr == pytest.approx(102)  # RR!L27
    assert rr_pct(("Ines", "Vigil"), r, ctx) - rr == pytest.approx(104.5)  # RR!L26
    assert rr_pct(("Ch'en", "Vigil"), r, ctx_with((), r, hr_rr_bonus=10.0)) - rr == pytest.approx(
        112
    )
    assert rr_pct(("Surfer",), r, ctx) - rr == pytest.approx(5 + 4 + 16 + 10)  # no self-BSW
    assert rr_pct(("Surfer", "Almond"), r, ctx) - rr == pytest.approx(
        (5 + 4 + 16 + 30) + (5 + 4 + 16)
    )
    assert r.rarity["Windscoot"] == 4
    assert rr_pct(("Windscoot",), r, ctx) - rr == pytest.approx(5 + 2 + 8 + 10)


def test_proviso_with_two_30_percent_workers(roster):
    # TP!N227: Proviso E2, lvl 3 TP, two 30% workers, Amiya in CC -> +153.79% added.
    ctx = ctx_with(("Amiya",), roster)
    t = tp_result(("Proviso", "Gummy", "Midnight"), roster, ctx)
    added = t.effective_pct - 3 - 7
    assert added == pytest.approx(153.79, abs=0.01)


def test_proviso_rejects_tequila(roster):
    ctx = ctx_with((), roster)
    assert tp_result(("Proviso", "Tequila", "Gummy"), roster, ctx) is None  # TP!B173


def test_shamare_e0_tequila_and_better_orders(roster):
    # TP!J25: E0 Tequila + E0 Bibeak-type (with Amiya CC) -> +110.08% added,
    # and Tequila's bonus LMD consumes zero extra gold (lmd_per_gold > 500).
    t = tp_result(("Shamare", "Tequila", "Kafka"), roster, ctx_with(("Amiya",), roster))
    assert t.effective_pct - 3 - 7 == pytest.approx(110.08, abs=0.01)
    assert t.pct == pytest.approx(3 + 7 + 90)
    assert t.lmd_per_gold == pytest.approx(500 * (220.08 / 201.6), abs=0.5)
    assert t.gold < t.lmd / LMD_PER_GOLD


def test_cc_buffs_of_one_kind_do_not_stack(roster):
    # CC!B212, CC!B228: only the highest +% per facility applies.
    buffs = cc_buffs(("Amiya", "Paprika", "Kal'tsit", "Mon3tr"), roster, Settings())
    assert (buffs.tp, buffs.fac) == (7, 2)


def test_reception_room(roster):
    # RR!B20: E2 6* = 5 + 5 + 16 + skill; Ines' 12 h average is 53.5% (RR!B65),
    # Vigil E1 43% (RR!D65); RR lvl 3 11% + ambience 15%.
    assert rr_pct(("Ines", "Vigil"), roster, ctx_with((), roster)) == pytest.approx(26 + 53.5 + 43)
    # Rarity comes from character_table.json, not just the RR sheet headers.
    assert roster.rarity["Saria"] == 6
    assert roster.rarity["Mountain"] == 6


def test_mantra_counts_elite_ops_in_dorms(roster):
    # SPECIAL!F425: Dormitories count as facilities with an Elite Operator.
    sh = Shift((), [], [("Hoederer", "Mantra", "Proviso")], [], (), None)
    p0 = Plan(sh, sh, trainer="Logos", workshop="Kal'tsit Alter", dorms=[], settings=Settings())
    p1 = replace(p0, dorm_extras=["Raidian"])
    assert p1.context(sh, roster).elite_facilities == p0.context(sh, roster).elite_facilities + 1


def test_promotions_includes_better_orders_upgrades(roster, workbook):
    stars = rarities(download(ROOT / ".cache" / "gamedata"), operator_ids(workbook))
    cands = {(op, target) for op, target, _ in promotions.candidates(roster, stars)}
    assert ("Kafka", 2) in cands
    assert ("Paprika", 2) in cands


def test_fixed_gold_factories(roster):
    s = Settings(gold_facs=2)
    for facs, _ in _production(roster, [Context(s), Context(s)], set(roster.owned), [0, 0]):
        assert sorted(p for _, p in facs) == ["EXP", "EXP", "Gold", "Gold"]


@pytest.mark.parametrize("which", ["roster", "chiro10"])
def test_plan_end_to_end(which, request):
    r = request.getfixturevalue(which)
    plan = build_plan(r, Settings())
    a_ops, b_ops = plan.a.operators(), plan.b.operators()
    allowed_overlap = {plan.fiammetta_target} if plan.fiammetta_target else set()
    assert a_ops & b_ops <= allowed_overlap, "operator in both shifts without Fiammetta"
    fixed = {o for o in (plan.trainer, plan.workshop) if o}
    fixed |= {o for pair in plan.dorms for o in pair if o} | set(plan.dorm_extras)
    if plan.fiammetta_target:
        fixed.add("Fiammetta")
    assert not ((a_ops | b_ops) & fixed), "operator in both a shift and a fixed room"
    ops = all_assigned(plan)
    assert set(ops) <= set(r.owned)
    # Fixed recipes by default: same Gold FAC count across both shifts.
    g_a = sum(1 for _, p in plan.a.facs if p == "Gold")
    g_b = sum(1 for _, p in plan.b.facs if p == "Gold")
    assert g_a == g_b
    for shift in (plan.a, plan.b):
        # chiro10's shift B once got no TP: every pruned candidate had shift A's stars.
        assert (len(shift.facs), len(shift.tps)) == (4, 2), "a facility is left empty"
        for team, _ in shift.facs:
            assert all(r.active.get((o, "FAC")) for o in team)
        for team in shift.tps:
            assert all(r.active.get((o, "TP")) for o in team)
    a_out, b_out = evaluate_plan(plan, r)
    # Daily LMD never counts gold never made (at most ~612 LMD/gold with Tequila E2 / 600 Closure).
    assert (a_out.lmd + b_out.lmd) <= (a_out.gold_made + b_out.gold_made) * 615 + 1
    assert a_out.value >= b_out.value - 1e-6
    if which == "chiro10":
        # Kal'tsit E2 must not be locked in WS instead of buffing FACs in CC.
        assert plan.workshop != "Kal'tsit"
