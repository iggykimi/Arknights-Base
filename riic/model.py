"""Base output for an assignment of owned operators, using the guide's formulas.

Simple skills come parsed from the workbook (``excel.py``) and EN game data
(``gamedata.py``). Skills whose value depends on the rest of the base are written
here, each with the workbook cell it comes from.

Output is measured per day with the in-game recipe numbers:
- Pure Gold: 72 min per bar -> 20 bars/day at +0%.
- Tactical Battle Record (lvl 3 FAC): 1000 EXP per 180 min -> 8000 EXP/day at +0%.
- Lvl 3 TP order mix 30/50/20% of 2/3/4-gold orders (TP!E45:I45), 500 LMD per gold
  and 144/210/276 min -> 1450 LMD per 203.4 min -> 10265 LMD/day at +0%.
- Drones: one every 6 min (game ``laborRecoverTime`` 360 s), each saving 3 min of
  BASE work time (``tradingReduceTimeUnit`` / ``manufactReduceTimeUnit`` 180 s),
  so +50% additive base productivity at +0% PP recovery ("10% Drone Recovery Speed
  ~ 5% productivity", PP!B5). Drones do NOT multiply by operator speed ``pct``,
  only by order-value multipliers (Proviso, Closure, Tequila), and can be spent
  in Trading Posts, Gold Factories or EXP Factories.
"""

import re
from dataclasses import dataclass, field

from scipy.optimize import linprog

from .excel import Effect, Skill, norm
from .roster import Owned

GOLD_PER_DAY = 20.0
EXP_PER_DAY = 8000.0
TP_LMD_PER_DAY = 1440 / (0.3 * 144 + 0.5 * 210 + 0.2 * 276) * 1450
LMD_PER_GOLD = 500.0

FAC_INNATE = TP_INNATE = 3.0  # lvl 3 FAC/TP (FAC!B4, TP!B4)
PP_INNATE = 5.0  # PP!B4
HR_INNATE = 5.0  # HR!B4

# TP!D193: Proviso's order multiplier in a lvl 3 TP (E0, E2).
PROVISO_MULT = {0: 1.275862, 2: 1.551724}
# NEW!F23: Closure's orders are 1200 LMD for 2 gold in 144 min.
CLOSURE_MULT = 1440 / 144 * 1200 / TP_LMD_PER_DAY
# TP!J21:J28: Shamare team effective added % (with Amiya CC) by (Tequila tier, better-orders tier).
SHAMARE_TEAM = {
    (2, 2): 138.21,
    (2, 0): 128.12,
    (2, None): 124.39,
    (0, 2): 115.52,
    (0, 0): 110.08,
    (0, None): 108.07,
    (None, 2): 92.8,
    (None, 0): 91.6,  # "Shamare + other"; E0 better-orders is not listed separately
    (None, None): 91.6,
}
# TP!H36:N36 / game "higher-yield Precious Metal orders": Bibeak-type skills.
_BETTER_ORDERS = re.compile(r"better orders|higher-yield Precious Metal orders")

# CC!B38:N48 + game data: "Smileys" (-0.05 MD in CC, minimum promotion) that Młynar E2
# applies base-wide. Closure, Dur-nar, Executor, Reed and Kestrel are CC-only Smileys
# unless Młynar E2 is also in CC (verified against building_data.json).
SMILEYS: dict[str, int] = {
    "Młynar": 0, "Dobermann": 0, "Scavenger": 0, "Projekt Red": 0, "Nearl": 0,
    "GreyThroat": 0, "Heavyrain": 0, "Coldshot": 0, "Flametail": 0, "Viviana": 0,
    "Mon3tr": 0, "Raidian": 0, "Closure": 0, "Dur-nar": 1, "Executor": 2,
    "Reed": 2, "Kestrel": 2, "Gladiia": 0,
}  # fmt: skip
# Game data groupId "blacksteel" (SPECIAL!B270, RR!R75).
BSW = {"Jessica", "Jessica Alter", "Vanilla", "Almond", "Liskarm", "Franka", "Surfer"}
# SPECIAL!B419:J424: Elite Operators for Mantra / Kal'tsit Alter.
ELITE_OPS = {"Mantra", "Kal'tsit Alter", "Rosmontis", "Raidian", "Mechanist", "Logos",
             "Blaze", "Blaze Alter"}  # fmt: skip
LGD = {"Ch'en", "Swire", "Hoshiguma", "Hoshiguma Alter"}  # CC!B198:F198
# Game data teamId "reserve1"; Fang Alter herself is not in it (FAC!J188 checks).
A1 = {"Fang", "Kroos", "Beagle", "Hibiscus", "Lava"}
GLASGOW = {"Morgan", "Siege", "Vina Victoria", "Indra", "Dagda"}  # TP!B154:J154
# Game data nationId "laterano" (Exusiai Alter herself is Lungmen).
LATERANO = {"Ambriel", "Archetto", "Arene", "CONFESS-47", "Enforcer", "Executor",
            "Executor Alter", "Fiammetta", "Insider", "Lemuen", "Mostima", "Plume",
            "Sankta Miksaparato", "Spuria", "Virtuosa"}  # fmt: skip
# TP!J68:L73: Durin operators for Pozëmka E2.
DURINS = {"Durin", "Myrtle", "Chestnut", "Minimalist", "Tecno"}
# Game data groupId "sui" (for Yu DORM).
SUI = {"Nian", "Dusk", "Ling", "Chongyue", "Shu", "Yu", "Wang"}
# Game data groupId "rhine" (for Nasti E2, FAC!F241).
RHINE = {"Astgenne", "Astgenne Alter", "Dorothy", "Ifrit", "Magallan", "Mayer",
         "Muelsyse", "Nasti", "Ptilopsis", "Saria", "Silence", "Silence Alter"}  # fmt: skip
# Game data nationId "siracusa" (for Yahata Umiri E2, SPECIAL!N373).
SIRACUSA = {"Angelina", "Aosta", "Aroma", "Bellone", "Broca", "Chiave", "Figurino",
            "Lappland", "Lappland Alter", "Lunacub", "Penance", "Provence", "Ripresa",
            "Shamare", "Suzuran", "Vermeil", "Vigil", "Vulpisfoglia"}  # fmt: skip
# 1-star Operation Platforms (for Greyy Alter E2 PP count check, SPECIAL!H108).
ROBOTS = {"Lancet-2", "Castle-3", "Thermal-EX", "Justice Knight", "Friston-3",
          "PhonoR-0", "U-Official", "CONFESS-47"}  # fmt: skip

LAYOUTS = {"243": (2, 4, 3), "252": (2, 5, 2), "333": (3, 3, 3), "342": (3, 4, 2)}

# Conditional skills that have a formula below, by facility.
MODELLED = {
    "FAC": {"Mizuki", "Dorothy", "Purestream", "Totter", "Minimalist", "Vermeil", "Bubble",
            "Astgenne Alter", "Waai Fu", "Leto", "Miss Christine", "Fang Alter", "Almond",
            "Viy", "Bryophyta", "Thorns Alter", "Nasti", "Weedy", "Eunectes", "Snegurochka",
            "Passenger", "Windflit"},
    "TP": {"Shamare", "Tequila", "Proviso", "Closure", "Kichisei", "Archetto", "Hoederer",
           "Lemuen", "Quartz", "Underflow", "Texas", "Lappland", "Mantra", "Snowsant",
           "Vigil", "Mitm", "Morgan", "Vina Victoria", "Exusiai Alter", "Bellone", "Pozëmka"},
    "PP": {"Greyy Alter", "Friston-3", "PhonoR-0", "Philae"},
    "RR": {"Ines", "Ch'en Alter 2", "Surfer", "Typhon", "Windscoot"},
    "HR": {"Tin Man", "Mr.Nothing", "Brigid", "Kal'tsit Alter", "Pramanix Alter"},
    "DORM": {"Lumen", "Entelechia", "Yu", "Fiammetta"},
    "CC": {"Amiya", "Paprika", "Swire", "Ascalon", "Wang", "Kal'tsit", "Mon3tr",
           "Hoshiguma Alter", "Eunectes", "SilverAsh Alter", "Togawa Sakiko",
           "Wakaba Mutsumi", "Misumi Uika", "Yahata Umiri", "Yūtenji Nyamu",
           "Civilight Eterna", "Wiš'adel", *SMILEYS},
}  # fmt: skip


@dataclass(frozen=True)
class Settings:
    layout: str = "243"
    office_level: int = 3  # HR!B5: upgrading Office no longer matters; most bases have 3
    dorm_levels: int = 20  # 4 DORMs at lvl 5
    rr_bonus: float = 11 + 15  # RR!F24 lvl 3 + RR!H24 ambience >4k
    exp_weight: float = 1.0  # value of 1 EXP in LMD
    gold_facs: int | None = None  # fixed number of Gold FACs per shift; None = solver's choice
    fixed_recipes: bool = True  # same Gold/EXP factory split in both shifts (no 12 h switching)
    use_fiammetta: bool = True  # when Fiammetta is owned, allow one operator in both shifts
    gold_stockpile_burn: float = 0.0  # extra gold bars/day drawn from existing depot stockpile

    @property
    def tp_count(self) -> int:
        return LAYOUTS[self.layout][0]

    @property
    def fac_count(self) -> int:
        return LAYOUTS[self.layout][1]

    @property
    def pp_count(self) -> int:
        return LAYOUTS[self.layout][2]


def unlocked(o: Owned, s: Skill) -> bool:
    """A level condition ("E0 lvl 30") only binds at that promotion; any higher
    promotion already passed it, even back at level 1."""
    if o.elite != s.elite:
        return o.elite > s.elite
    return s.level is None or (o.level or 0) >= s.level


class Roster:
    """Owned operators and the skills they can use at their current promotion."""

    def __init__(self, owned: dict[str, Owned], skills: list[Skill]):
        spelling = {norm(s.operator): s.operator for s in skills}
        self.owned = {spelling.get(norm(n), n): o for n, o in owned.items()}
        self.skills = skills
        # Prefer game rarity (character_table.json via Skill.rarity), falling back to the
        # workbook's "RR (6* Operators...)" section headers when game data is absent.
        self.rarity: dict[str, int] = {}
        for s in skills:
            if s.rarity:
                self.rarity[s.operator] = s.rarity
            elif (
                s.operator not in self.rarity
                and s.facility == "RR"
                and (m := re.search(r"(\d)\* Operators", s.section))
            ):
                self.rarity[s.operator] = int(m[1])
        self.active: dict[tuple[str, str], list[Skill]] = {}
        for s in skills:
            o = self.owned.get(s.operator)
            if o and unlocked(o, s):
                self.active.setdefault((s.operator, s.facility), []).append(s)
        # Operator -> best active "better orders" tier (0 slightly, 2 increased).
        self.better_orders = {}
        for (op, fac), active in self.active.items():
            tiers = [s.elite for s in active if fac == "TP" and _BETTER_ORDERS.search(s.text)]
            if tiers and op not in ("Shamare", "Texas"):
                self.better_orders[op] = 2 if max(tiers) >= 2 else 0
        self._effects_cache: dict[tuple[str, str], tuple[Effect, ...]] = {}
        self._fac_cache: dict[
            tuple[str, str], tuple[float, float, int, int, int, int, bool, bool]
        ] = {}
        self._tp_cache: dict[str, tuple[float, bool, bool, bool, bool, bool]] = {}

    def elite(self, op: str) -> int:
        o = self.owned.get(op)
        return o.elite if o else -1

    def has(self, op: str, elite: int = 0) -> bool:
        return self.elite(op) >= elite

    def reached(self, op: str, elite: int = 0, level: int | None = None) -> bool:
        """True if ``op`` is owned and has reached ``elite`` (and ``level`` at that elite)."""
        o = self.owned.get(op)
        if not o:
            return False
        if o.elite != elite:
            return o.elite > elite
        return level is None or (o.level or 0) >= level

    def effects(self, op: str, facility: str) -> tuple[Effect, ...]:
        """Parsed effects, keeping per in-game buff slot only the highest unlocked promotion."""
        cache_key = (op, facility)
        cached = self._effects_cache.get(cache_key)
        if cached is not None:
            return cached
        best: dict[tuple, tuple[tuple[int, int], Effect]] = {}
        for s in self.active.get(cache_key, []):
            if s.effect is None:
                continue
            if s.slot is not None:
                key: tuple = ("slot", s.slot)
            else:
                key = (
                    bool(s.effect.pct),
                    s.effect.unit,
                    s.effect.tag,
                    s.effect.cap_product,
                    bool(s.effect.cap) if facility == "FAC" else False,
                    bool(s.effect.st_mr),
                    bool(s.effect.aoe_mr),
                    bool(s.effect.self_mr),
                )
            rank = (s.elite, s.level or 0)
            if key not in best or rank > best[key][0]:
                best[key] = (rank, s.effect)
        res = tuple(e for _, e in best.values())
        self._effects_cache[cache_key] = res
        return res

    def fac_info(
        self, op: str, product: str
    ) -> tuple[float, float, int, int, int, int, bool, bool]:
        """Static per-operator FAC stats: (pct, plain_pos, std, rhine, metal, cap, auto, special)."""
        key = (op, product)
        cached = self._fac_cache.get(key)
        if cached is not None:
            return cached
        pct = plain_pos = 0.0
        std = rhine = metal = cap = 0
        for e in self.effects(op, "FAC"):
            if e.product in (None, product):
                pct += e.pct
                if e.pct > 0:
                    plain_pos += e.pct
                    if e.tag == "Standard":
                        std += 1
                    elif e.tag == "Rhine Tech":
                        rhine += 1
                    elif e.tag == "Metalwork":
                        metal += 1
            if e.cap and e.cap_product in (None, product):
                cap += e.cap
        info = (
            pct,
            plain_pos,
            std,
            rhine,
            metal,
            cap,
            _has_automation(op, self),
            op in _FAC_SPECIAL_OPS,
        )
        self._fac_cache[key] = info
        return info

    def tp_info(self, op: str) -> tuple[float, bool, bool, bool, bool, bool]:
        """Static per-operator TP stats: (base_pct, special, siracusa, proviso, closure, shamare)."""
        cached = self._tp_cache.get(op)
        if cached is not None:
            return cached
        is_special = op in _TP_SPECIAL_OPS
        base_pct = 0.0 if is_special else sum(x.pct for x in self.effects(op, "TP"))
        info = (
            base_pct,
            is_special,
            op in SIRACUSA,
            op == "Proviso" and self.has("Proviso"),
            op == "Closure" and self.has("Closure", 2),
            op == "Shamare" and self.has("Shamare", 2),
        )
        self._tp_cache[op] = info
        return info

    def in_facility(self, facility: str) -> set[str]:
        return {op for op, f in self.active if f == facility}


# --------------------------------------------------------------------------- CC


@dataclass(frozen=True)
class CCBuffs:
    fac: float = 0.0  # to all FACs; only the highest applies (CC!B212)
    gold_fac: float = 0.0  # Sakiko, stacks with the above (SPECIAL!B361)
    tp: float = 0.0  # to all TPs; only the highest applies (CC!B228)
    tp_siracusa: float = 0.0  # Yahata Umiri E2: +5% to Siracusa ops in TP (SPECIAL!N373)
    rr: float = 0.0
    rr_ines: float = 0.0  # Wiš'adel E0: +5% RR for Ines (SPECIAL!B401)
    hr: float = 0.0
    kaltsit: bool = False  # Friston-3 condition
    silverash_alter: bool = False  # Pramanix Alter E2 HR condition
    eunectes_pp: bool = False  # Eunectes E2 in CC: +2 PP count if Lancet-2 in PP (SPECIAL!B132)
    passion: int = 0


def cc_buffs(cc: tuple[str, ...], r: Roster, s: Settings) -> CCBuffs:
    fac = tp = tp_siracusa = rr = hr = 0.0
    if "Kal'tsit" in cc and r.has("Kal'tsit", 2):
        fac = max(fac, 2)  # CC!J220
    if "Mon3tr" in cc and r.has("Mon3tr", 2):
        fac = max(fac, 2)  # CC!H222
    if (
        "Hoshiguma Alter" in cc
        and r.has("Hoshiguma Alter", 2)
        and any(o in LGD and o != "Hoshiguma Alter" and r.has(o) for o in cc)
    ):
        fac = max(fac, 3)  # CC!D222
    for op in ("Amiya", "Paprika", "Swire"):
        if op in cc and r.has(op):
            tp = max(tp, 7)  # CC!B236, CC!F236, CC!D199
    if "Ascalon" in cc and r.has("Ascalon", 2):
        tp = max(tp, 7)  # CC!L238
    if "Wang" in cc and r.has("Wang"):  # CC!B220
        if s.tp_count + s.pp_count >= s.fac_count:
            tp = max(tp, 7)
        else:
            fac = max(fac, 2)

    # SPECIAL!B371:P375: Ave Mujica's Passion.
    passion = 0
    if "Wakaba Mutsumi" in cc and r.has("Wakaba Mutsumi"):
        passion += 20
    if "Yahata Umiri" in cc and r.has("Yahata Umiri"):
        passion += 10
        hr = max(hr, 10)
        if r.has("Yahata Umiri", 2):
            tp_siracusa = 5.0  # SPECIAL!N373
    if "Yūtenji Nyamu" in cc and r.has("Yūtenji Nyamu"):
        passion += 10
        nyamu_rr = 10.0 if (r.has("Yūtenji Nyamu", 2) and "Togawa Sakiko" in cc) else 5.0
        rr = max(rr, nyamu_rr)
    if "Misumi Uika" in cc and r.has("Misumi Uika"):
        passion += 20  # +1 per operator in DORMs; 4 DORMs x 5 (SPECIAL!F375)
    if "Wakaba Mutsumi" in cc and r.has("Wakaba Mutsumi"):
        tp = max(tp, passion // 8)
    gold_fac = 0.0
    if "Togawa Sakiko" in cc and r.has("Togawa Sakiko"):
        step = 1.0 if r.has("Togawa Sakiko", 2) else 0.5
        gold_fac = step + step * (passion // 20)

    if "Civilight Eterna" in cc and r.has("Civilight Eterna", 2):
        rr = max(rr, 15)  # CC!D253
    rr_ines = 5.0 if "Wiš'adel" in cc and r.has("Wiš'adel") else 0.0
    return CCBuffs(
        fac=fac,
        gold_fac=gold_fac,
        tp=tp,
        tp_siracusa=tp_siracusa,
        rr=rr,
        rr_ines=rr_ines,
        hr=hr,
        kaltsit="Kal'tsit" in cc and r.has("Kal'tsit"),
        silverash_alter="SilverAsh Alter" in cc and r.has("SilverAsh Alter"),
        eunectes_pp="Eunectes" in cc and r.has("Eunectes", 2),
        passion=passion,
    )


# Operators whose CC skill changes output; the rest of CC is morale drain only.
CC_PRODUCTIVE = (
    "Amiya", "Paprika", "Swire", "Ascalon", "Wang", "Kal'tsit", "Mon3tr", "Hoshiguma Alter",
    "Hoshiguma", "Ch'en", "Eunectes", "SilverAsh Alter", "Togawa Sakiko", "Wakaba Mutsumi",
    "Misumi Uika", "Yahata Umiri", "Yūtenji Nyamu", "Civilight Eterna", "Wiš'adel",
)  # fmt: skip


# -------------------------------------------------------------------------- FAC


def _has_automation(op: str, r: Roster) -> bool:
    e = r.elite(op)
    if op in ("Weedy", "Eunectes", "Snegurochka"):
        return e >= 0
    if op in ("Passenger", "Windflit"):
        return e >= 2
    return False


def _automation_pct(op: str, team, product: str, r: Roster, ctx: "Context") -> float:
    """Facility-count productivity that survives Automation (SPECIAL!B88)."""
    e = r.elite(op)
    if op == "Weedy" and e >= 0:
        return (15 if e >= 2 else 10) * ctx.pp_count  # FAC!B220
    if op == "Eunectes" and e >= 0:
        return (10 if e >= 2 else 5) * ctx.pp_count  # FAC!H220
    if op in ("Passenger", "Windflit") and e >= 2:
        return 5 * ctx.pp_count  # FAC!J220, SPECIAL!N106
    if op == "Snegurochka" and e >= 1:
        return 10 * len(team)  # FAC!F220, SPECIAL!J106
    if op == "Purestream" and e >= 1 and product == "Gold":
        return 20 * ctx.settings.tp_count  # FAC!D220
    if op == "Thorns Alter" and e >= 2 and product == "Gold":
        return 3 * ctx.settings.tp_count  # FAC!H243
    return 0.0


_FAC_SPECIAL_OPS = frozenset({
    "Mizuki", "Dorothy", "Purestream", "Totter", "Minimalist",
    "Bryophyta", "Thorns Alter", "Nasti", "Leto", "Miss Christine",
    "Fang Alter", "Almond", "Viy",
})  # fmt: skip

_TP_SPECIAL_OPS = frozenset({
    "Kichisei", "Archetto", "Hoederer", "Bellone", "Pozëmka",
    "Lemuen", "Quartz", "Underflow", "Texas", "Exusiai Alter",
    "Vigil", "Mitm", "Morgan", "Vina Victoria", "Mantra", "Snowsant",
})  # fmt: skip


def fac_pct(team: tuple[str, ...], product: str, r: Roster, ctx: "Context") -> float:
    """Productivity of a lvl 3 FAC making ``product``, innate and CC included."""
    total = FAC_INNATE + ctx.cc.fac + (ctx.cc.gold_fac if product == "Gold" else 0)
    infos = [r.fac_info(op, product) for op in team]
    if any(info[6] for info in infos):
        return total + sum(_automation_pct(op, team, product, r, ctx) for op in team)

    standard = rhine_tech = metalwork = 0
    has_special = False
    for info in infos:
        total += info[0]
        standard += info[2]
        rhine_tech += info[3]
        metalwork += info[4]
        if info[7]:
            has_special = True
    if has_special:
        for op, info in zip(team, infos):
            if info[7]:
                total += _fac_special(op, team, product, r, ctx, standard, rhine_tech, metalwork)

    if "Waai Fu" in team and r.has("Waai Fu", 2):
        # FAC!B315: +5% per 5% the others give (excluding facility-count skills), max +40%.
        plain = 0.0
        for o, info in zip(team, infos):
            if o == "Waai Fu":
                continue
            plain += info[1]
            if info[7] and o not in ("Purestream", "Minimalist", "Viy", "Thorns Alter"):
                plain += max(
                    0.0, _fac_special(o, team, product, r, ctx, standard, rhine_tech, metalwork)
                )
        total += min(40, 5 * (plain // 5))
    # Game text: Bubble's skill "does not stack with Recycling and takes priority over it".
    if "Bubble" in team and r.has("Bubble", 1):
        ast = r.has("Astgenne Alter")
        for o, info in zip(team, infos):
            c = info[5] + (5 * rhine_tech if o == "Astgenne Alter" and ast else 0)  # FAC!J180
            if c:
                total += 3 * c if c > 16 else c  # FAC!B108
    elif "Vermeil" in team and r.has("Vermeil", 1):
        cap_sum = sum(info[5] for info in infos)
        if "Astgenne Alter" in team and r.has("Astgenne Alter"):
            cap_sum += 5 * rhine_tech  # FAC!J180
        total += 2 * cap_sum  # FAC!B33: +2% per CAP from self and others
    return total


def _fac_special(op, team, product, r: Roster, ctx: "Context", standard, rhine_tech, metalwork) -> float:
    e = r.elite(op)
    if op == "Mizuki" and e >= 0:
        return 5 * standard  # FAC!B156
    if op == "Dorothy" and e >= 0:
        return 5 * rhine_tech  # FAC!B180
    if op == "Purestream" and e >= 1 and product == "Gold":
        return 20 * ctx.settings.tp_count  # FAC!D220
    if op == "Totter" and e >= 0:
        return 27.5  # FAC!B346, first 12 h average
    if op == "Minimalist" and e >= 0:
        s = ctx.settings
        # FAC!F317: +1 ER per building level (max 64); 2-PP layouts have lower dorm/room levels (~40).
        if s.pp_count >= 3:
            er = min(64, 5 + s.dorm_levels + 3 * (s.tp_count + s.fac_count + s.pp_count) + 9 + s.office_level)
        else:
            er = 40
        return 5 * (er // (8 if e >= 2 else 16))
    if e < 2:
        return 0.0
    if op == "Bryophyta":
        return 5 * metalwork  # FAC!B243
    if op == "Thorns Alter" and product == "Gold":
        return 3 * ctx.settings.tp_count  # FAC!H243
    if op == "Nasti" and product == "Gold":
        return 3 * min(5, ctx.rhine_in_base)  # FAC!F241
    if op == "Leto" and product == "EXP" and ctx.gummy_in_tp:
        return 35  # FAC!N270
    if op == "Miss Christine" and product == "EXP" and "Tragodia" in team:
        return 30  # FAC!H35
    if op == "Fang Alter":
        return 10 * len(A1 & set(team) - {op})  # FAC!B200, Fang + Kroos -> FAC!J188 70-85%
    if op == "Almond" and product == "Gold":
        return 2 * min(3, ctx.bsw_in_base)  # FAC!N241, BSW in the base
    if op == "Viy":
        return 10 * 3  # FAC!N313: +10% per TR level, TR lvl 3
    return 0.0


# --------------------------------------------------------------------------- TP


@dataclass(frozen=True)
class TPResult:
    pct: float  # speed productivity (%), innate and CC included; does NOT multiply drones
    mult: float  # LMD per unit base time relative to a normal lvl 3 TP; multiplies drones too
    lmd_per_gold: float

    @property
    def effective_pct(self) -> float:
        """Combined equivalent productivity %, matching the guide's published TP %."""
        return (1 + self.pct / 100) * self.mult * 100 - 100

    @property
    def lmd(self) -> float:
        return TP_LMD_PER_DAY * (1 + self.pct / 100) * self.mult

    @property
    def gold(self) -> float:
        return self.lmd / self.lmd_per_gold

    @property
    def drone_lmd(self) -> float:
        """LMD gained per base TP-day of drones (180 s base time per drone)."""
        return TP_LMD_PER_DAY * self.mult

    @property
    def drone_gold(self) -> float:
        """Gold bars consumed per base TP-day of drones."""
        return self.drone_lmd / self.lmd_per_gold


def tp_result(team: tuple[str, ...], r: Roster, ctx: "Context") -> TPResult | None:
    """None when the team breaks a rule (Proviso with Tequila, two order manipulators)."""
    base = TP_INNATE + ctx.cc.tp
    infos = [r.tp_info(op) for op in team]
    proviso = any(info[3] for info in infos)
    closure = any(info[4] for info in infos)
    shamare = any(info[5] for info in infos)
    if proviso + closure + shamare > 1:
        return None
    if proviso and any(o == "Tequila" or o in r.better_orders for o in team):
        return None  # TP!B173: Proviso doesn't work with Tequila nor better-orders skills

    if shamare:
        teq = (2 if r.has("Tequila", 2) else 0) if "Tequila" in team else None
        orders = [r.better_orders[o] for o in team if o in r.better_orders]
        bib = max(orders) if orders else None
        if len(team) < 3:
            return TPResult(base + 45 * (len(team) - 1), 1.0, LMD_PER_GOLD)
        # TP!J21:J28 publish total added % at +90% Shamare + 3% innate + 7% Amiya CC (= 2.00x speed).
        # Separating speed (pct = base + 90) from order-value multiplier (mult) gives exact gold
        # consumption (Tequila's +250/+500 LMD consumes no gold) and exact additive drone value.
        mult = (110 + SHAMARE_TEAM[(teq, bib)]) / 200
        gold_mult = (110 + SHAMARE_TEAM[(None, bib)]) / 200
        return TPResult(base + 90.0, mult, LMD_PER_GOLD * mult / gold_mult)

    pct = base
    if ctx.cc.tp_siracusa:
        pct += ctx.cc.tp_siracusa * sum(info[2] for info in infos)
    for op, info in zip(team, infos):
        pct += _tp_pct(op, team, r, ctx) if info[1] else info[0]
    if proviso:
        return TPResult(pct, PROVISO_MULT[2 if r.has("Proviso", 2) else 0], LMD_PER_GOLD)
    if closure:
        return TPResult(pct + 10, CLOSURE_MULT, 600.0)
    return TPResult(pct, 1.0, LMD_PER_GOLD)


def _tp_pct(op: str, team, r: Roster, ctx: "Context") -> float:
    e = r.elite(op)
    others = len(team) - 1
    if op == "Kichisei":
        return (20 if e >= 2 else 10) * others  # TP!D240
    if op == "Archetto":
        return (2 if e >= 2 else 1) * ctx.settings.dorm_levels  # TP!P240
    if op == "Hoederer":
        partner = ctx.ines_working or (e >= 2 and ctx.w_working)
        return (30 if e >= 2 else 25) + (5 if partner else 0)  # TP!N240 + game E2 W
    if op == "Bellone":
        return (30 if e >= 2 else 25) + ((10 if e >= 2 else 5) if ctx.vigil_in_base else 0)  # NEW!B118
    if op == "Pozëmka":
        gpl = ctx.gold_facs + (min(4, ctx.durins_in_base) if e >= 2 else 0)
        return 5 * gpl  # TP!B68:B74
    if op == "Lemuen":
        exu = e >= 2 and ({"Exusiai", "Exusiai Alter"} & set(team))
        return 20 + (25 if exu else 0)  # TP!B240:B241
    if op == "Quartz" and e >= 1:
        return 30 + 2 * ctx.recipe_types  # TP!L253
    if op == "Underflow":
        return 30 if e >= 2 else 25  # TP!J240 (no Ulpianus)
    if op == "Texas":
        return 65 if "Lappland" in team else 0  # TP!D90
    if op == "Exusiai Alter" and e >= 2:
        return 15 * len(LATERANO & set(team))  # game: +15% per Laterano in the same TP
    if op == "Vigil" and e >= 2:
        return 25 + 5 * 3  # TP!F240, RR lvl 3
    if op == "Mitm" and e >= 2:
        return 15 + 5 * 3  # TP!N273, RR lvl 3
    if op == "Morgan" and e >= 2:
        # TP!B155: +20% per other Glasgow operator (+55% for Siege); TP!J141 checks it.
        return sum(55 if o == "Siege" else 20 for o in team if o in GLASGOW and o != op)
    if op == "Vina Victoria":
        # TP!H155: +30%; at E2 +10% if another Glasgow operator is in the same TP.
        return 30 + (10 if e >= 2 and (GLASGOW - {op}) & set(team) else 0)
    if op == "Mantra" and e >= 2:
        return 25 + 2 * min(10, ctx.elite_facilities)  # SPECIAL!B421
    if op == "Snowsant":
        rest = sum(_tp_pct(o, team, r, ctx) for o in team if o != op)
        return min(35 if e >= 2 else 25, 5 * (rest // 5))  # TP!H253
    return sum(x.pct for x in r.effects(op, "TP"))


# ------------------------------------------------------------------- PP/RR/HR


def pp_pct(op: str, r: Roster, ctx: "Context") -> float:
    """Drone recovery rate of one PP, innate included."""
    e = r.elite(op)
    if op == "Greyy Alter":
        return PP_INNATE + 23  # PP!B64: +1% per 10 drone cap; EN cap is 235
    bonus = sum(x.pct for x in r.effects(op, "PP"))
    if op == "Friston-3" and r.reached(op, 0, 30) and ctx.cc.kaltsit:
        bonus += 5  # PP!J102 (E0 lvl 30)
    if op == "PhonoR-0" and r.reached(op, 0, 30) and ctx.logos_trainer:
        bonus += 5  # PP!L100 (E0 lvl 30)
    if op == "Philae" and e >= 2:
        bonus += 0.5 * ctx.settings.dorm_levels  # PP!F62
    return PP_INNATE + bonus


RARITY_RR = {6: 5, 5: 4, 4: 2}  # RR!B24:B27
ELITE_RR = {2: 16, 1: 8, 0: 0}  # RR!D24:D26


def rr_individual(op: str, team, r: Roster, ctx: "Context") -> float:
    """RR!B20: 5% innate + rarity + promotion + skill."""
    e = r.elite(op)
    skill = sum(x.pct for x in r.effects(op, "RR"))
    if op == "Ines" and e >= 2:
        skill += ctx.cc.rr_ines  # Wiš'adel; the 20->30% ramp is parsed (RR!B60)
    elif op == "Ch'en Alter 2" and e >= 2:
        skill = 20  # RR!L47, no Worldly Plight
    elif op == "Surfer":
        skill = 10 + ((20 if e >= 2 else 15) if (BSW - {"Surfer"}) & set(team) else 0)  # RR!R75
    elif op == "Typhon":
        skill = 10  # RR!N45, no Sami partner modelled
    elif op == "Windscoot":
        skill = 5 * max(0, ctx.settings.office_level - 1)  # game: +5% per extra recruit slot
    return 5 + RARITY_RR.get(r.rarity.get(op, 0), 0) + ELITE_RR[max(e, 0)] + skill


def rr_pct(team: tuple[str, ...], r: Roster, ctx: "Context") -> float:
    """RR!B21: level + ambience + both operators + CC buff + HR bonus (Mr.Nothing)."""
    return (
        ctx.settings.rr_bonus
        + ctx.cc.rr
        + ctx.hr_rr_bonus
        + sum(rr_individual(o, team, r, ctx) for o in team)
    )


def hr_pct(op: str, r: Roster, ctx: "Context") -> float:
    e = r.elite(op)
    if op == "Tin Man":
        skill = 5 + (2 if e >= 2 else 1) * ctx.settings.dorm_levels  # HR!B36
    elif op == "Mr.Nothing":
        skill = 35  # HR!B66
    elif op == "Brigid":
        skill = 45 if e >= 2 else 30  # HR!F25
    elif op == "Kal'tsit Alter" and e >= 2:
        skill = 30 + 4 * min(5, ctx.elite_facilities)  # NEW!D15
    elif op == "Pramanix Alter":
        skill = (35 + (10 if ctx.cc.silverash_alter else 0)) if e >= 2 else 20  # game
    else:
        skill = sum(x.pct for x in r.effects(op, "HR"))
    return HR_INNATE + skill + ctx.cc.hr


# ------------------------------------------------------------------------ DORM


def dorm_aoe(op: str, r: Roster, s: Settings, sui_in_base: int = 1) -> float:
    e = r.elite(op)
    if op == "Lumen":
        return (0.15 if e >= 2 else 0.1) + 0.05 * s.pp_count  # DORM!D81
    if op == "Entelechia":
        extra = {3: 0.2, 2: 0.1} if e >= 2 else {3: 0.1, 2: 0.05}
        return 0.1 + extra.get(s.office_level, 0)  # DORM!H81
    if op == "Yu":
        return 0.06 * min(4, sui_in_base)  # game: +0.06 AoE MR per Sui in base (max 4)
    return max((x.aoe_mr for x in r.effects(op, "DORM")), default=0.0)


def dorm_st(op: str, r: Roster) -> float:
    return max((x.st_mr for x in r.effects(op, "DORM")), default=0.0)


# ---------------------------------------------------------------------- totals


@dataclass
class Context:
    """What one facility needs to know about the rest of the base."""

    settings: Settings
    cc: CCBuffs = field(default_factory=CCBuffs)
    ines_working: bool = False
    w_working: bool = False
    vigil_in_base: bool = False
    recipe_types: int = 2
    gold_facs: int = 2
    pp_count: int = 0  # effective PP count (0 -> defaults to settings.pp_count)
    elite_facilities: int = 0
    durins_in_base: int = 0
    bsw_in_base: int = 0
    rhine_in_base: int = 0
    logos_trainer: bool = False
    gummy_in_tp: bool = False  # Leto E2 (FAC!N270)
    hr_rr_bonus: float = 0.0  # Mr.Nothing in HR: +10/5% RR at Office lvl 3/2 (HR!B66)

    def __post_init__(self) -> None:
        if self.pp_count == 0:
            self.pp_count = self.settings.pp_count


@dataclass
class Shift:
    cc: tuple[str, ...]
    facs: list[tuple[tuple[str, ...], str]]  # (team, product)
    tps: list[tuple[str, ...]]
    pps: list[str]
    rr: tuple[str, ...]
    hr: str | None

    def operators(self) -> set[str]:
        ops = set(self.cc) | set(self.pps) | set(self.rr)
        ops |= {o for t, _ in self.facs for o in t} | {o for t in self.tps for o in t}
        return ops | ({self.hr} if self.hr else set())


@dataclass(frozen=True)
class DroneUse:
    """How a shift's drones (in base facility-days) are spent."""

    tp: tuple[float, ...] = ()
    gold_fac: float = 0.0
    exp_fac: float = 0.0


@dataclass
class Output:
    gold_made: float
    gold_needed: float
    lmd: float
    exp: float
    drone_pct: float
    value: float
    drones: DroneUse = field(default_factory=DroneUse)


def drone_days(drone_pct: float) -> float:
    """Base facility-days of work the day's drones save: 240 drones x 3 min at +0% recovery."""
    return (1 + drone_pct / 100) / 2


def allocate_shifts(
    shifts: list[tuple[list[tuple[float, str]], list[TPResult], float]],
    s: Settings,
) -> list[Output]:
    """Optimal additive drone & gold-selling allocation across one or more shifts.

    Shifts share one Pure Gold depot (total gold sold <= total gold made + stockpile burn).
    Drones can be spent on any TP, Gold FAC (if present in that shift) or EXP FAC (if present).
    """
    n_sh = len(shifts)
    if n_sh == 0:
        return []
    # Variables per shift k:
    #   y_{k,j}: natural LMD sold by TP j (0 <= y <= t.lmd)
    #   dtp_{k,j}: base drone-days sent to TP j
    #   dgold_k: base drone-days sent to Gold FAC (0 if no Gold FAC)
    #   dexp_k: base drone-days sent to EXP FAC (0 if no EXP FAC)
    y_idx: list[list[int]] = []
    dtp_idx: list[list[int]] = []
    dgold_idx: list[int] = []
    dexp_idx: list[int] = []
    c: list[float] = []
    bounds: list[tuple[float, float]] = []

    def add_var(cost: float, hi: float) -> int:
        idx = len(c)
        c.append(cost)
        bounds.append((0.0, hi))
        return idx

    nat_gold: list[float] = []
    nat_exp: list[float] = []
    budgets: list[float] = []
    for facs, tps, d_pct in shifts:
        g_nat = sum(GOLD_PER_DAY * (1 + p / 100) for p, prod in facs if prod == "Gold")
        e_nat = sum(EXP_PER_DAY * (1 + p / 100) for p, prod in facs if prod == "EXP")
        has_gold = any(prod == "Gold" for _, prod in facs)
        has_exp = any(prod == "EXP" for _, prod in facs)
        budget = drone_days(d_pct)
        nat_gold.append(g_nat)
        nat_exp.append(e_nat)
        budgets.append(budget)

        yk, dk = [], []
        for t in tps:
            yk.append(add_var(-1.0, t.lmd))
            dk.append(add_var(-t.drone_lmd, budget))
        y_idx.append(yk)
        dtp_idx.append(dk)
        dgold_idx.append(add_var(0.0, budget if has_gold else 0.0))
        dexp_idx.append(add_var(-EXP_PER_DAY * s.exp_weight, budget if has_exp else 0.0))

    n_vars = len(c)
    a_ub = []
    b_ub = []
    # Per-shift drone budget
    for k in range(n_sh):
        row = [0.0] * n_vars
        for col in dtp_idx[k]:
            row[col] = 1.0
        row[dgold_idx[k]] = 1.0
        row[dexp_idx[k]] = 1.0
        a_ub.append(row)
        b_ub.append(budgets[k])

    # Shared gold balance across shifts: total gold consumed <= total gold made + burn
    g_row = [0.0] * n_vars
    for k, (_, tps, _) in enumerate(shifts):
        for col, t in zip(y_idx[k], tps):
            g_row[col] = 1.0 / t.lmd_per_gold
        for col, t in zip(dtp_idx[k], tps):
            g_row[col] = t.drone_gold
        g_row[dgold_idx[k]] = -GOLD_PER_DAY
    a_ub.append(g_row)
    b_ub.append(sum(nat_gold) + n_sh * s.gold_stockpile_burn)

    res = linprog(c, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs")
    assert res.x is not None, res.message
    x = res.x

    outputs = []
    for k, (_, tps, d_pct) in enumerate(shifts):
        dg = max(0.0, float(x[dgold_idx[k]]))
        de = max(0.0, float(x[dexp_idx[k]]))
        dtp = tuple(max(0.0, float(x[col])) for col in dtp_idx[k])
        gold_made = nat_gold[k] + dg * GOLD_PER_DAY
        exp = nat_exp[k] + de * EXP_PER_DAY
        lmd = sum(float(x[col]) for col in y_idx[k]) + sum(
            d * t.drone_lmd for d, t in zip(dtp, tps)
        )
        # Gold needed at full TP capacity (natural + allocated TP drones)
        gold_needed = sum(t.gold for t in tps) + sum(d * t.drone_gold for d, t in zip(dtp, tps))
        outputs.append(
            Output(
                gold_made=gold_made,
                gold_needed=gold_needed,
                lmd=lmd,
                exp=exp,
                drone_pct=d_pct,
                value=lmd + exp * s.exp_weight,
                drones=DroneUse(tp=dtp, gold_fac=dg, exp_fac=de),
            )
        )
    return outputs


def economy(
    facs: list[tuple[float, str]], tps: list[TPResult], drone_pct: float, s: Settings
) -> Output:
    """Single-shift output with optimal additive drone allocation across TPs and FACs."""
    return allocate_shifts([(facs, tps, drone_pct)], s)[0]


def evaluate(shift: Shift, r: Roster, ctx: Context) -> Output:
    ctx.cc = cc_buffs(shift.cc, r, ctx.settings)
    facs = [(fac_pct(t, p, r, ctx), p) for t, p in shift.facs]
    tps = [tp_result(t, r, ctx) for t in shift.tps]
    drone = sum(pp_pct(o, r, ctx) for o in shift.pps)
    return economy(facs, [t for t in tps if t], drone, ctx.settings)


def self_md(op: str, facility: str, r: Roster) -> float:
    """Unconditional self morale drain for ``op`` in ``facility``, deduplicated by slot."""
    active = r.active.get((op, facility), [])
    # Prefer game-derived per-slot self_md (immune to duplicate workbook sheets and missed wording).
    by_slot: dict[int, tuple[tuple[int, int], float]] = {}
    fallback: list[Skill] = []
    for s in active:
        if s.slot is not None and s.game_self_md is not None:
            rank = (s.elite, s.level or 0)
            if s.slot not in by_slot or rank > by_slot[s.slot][0]:
                by_slot[s.slot] = (rank, s.game_self_md)
        else:
            fallback.append(s)
    if by_slot:
        return sum(v for _, v in by_slot.values())
    texts = {s.text for s in fallback if s.sheet != "gamedata" and " if " not in s.text}
    guide = sum(float(m) for t in texts for m in re.findall(r"([+-]\d*\.?\d+) self MD", t))
    return guide + sum(s.effect.self_md for s in fallback if s.sheet == "gamedata" and s.effect)


def hours(op: str, facility: str, shift: Shift, r: Roster) -> float:
    """Hours from 24 morale to 0 (INFO!E26): 1/h base, -0.25 from a lvl 5 CC."""
    drain = 1 - 0.25 + self_md(op, facility, r)
    cc_b = cc_buffs(shift.cc, r, Settings())
    smileys = sum(1 for o in shift.cc if o in SMILEYS and r.has(o, SMILEYS[o]))
    if facility == "CC":
        drain -= 0.05 * smileys
        if op == "Togawa Sakiko":
            if cc_b.passion >= 40:
                drain += 0.05  # SPECIAL!B371
            if "Misumi Uika" in shift.cc and r.has("Misumi Uika", 2):
                drain -= 0.1  # SPECIAL!F373
            if "Yūtenji Nyamu" in shift.cc and r.has("Yūtenji Nyamu", 2):
                drain += 0.05  # SPECIAL!P373
        if op == "Wakaba Mutsumi" and not (r.has("Wakaba Mutsumi", 2) and "Togawa Sakiko" in shift.cc):
            drain += 0.01 * (cc_b.passion // 8)  # SPECIAL!J371:J373
        if op in ("Civilight Eterna", "Amiya") and {"Civilight Eterna", "Amiya"} <= set(shift.cc):
            drain -= 0.1 if r.has("Civilight Eterna", 2) else 0.05  # CC!D253
    else:
        if facility in ("FAC", "TP"):
            drain -= 0.1  # lvl 3 innate
        if (
            facility == "FAC"
            and op == "Click"
            and any(op in t and p == "EXP" for t, p in shift.facs)
        ):
            drain -= 0.25  # game Vlog: -0.25 MD when producing Battle Records
        if facility == "TP":
            for t in shift.tps:
                if op not in t:
                    continue
                if "Shamare" in t and op != "Shamare" and r.has("Shamare", 2):
                    drain += 0.25  # TP!B39: +0.25 MD for her partners
                if op == "Texas":
                    if "Lappland" in t:
                        drain += 0.3  # TP!D90
                    if r.has("Texas", 2) and "Exusiai" in t:
                        drain -= 0.3  # game Tacit Understanding
                if op == "Lappland" and "Texas" in t:
                    drain -= 0.1  # game Hidden Purpose
                if op == "Bellone" and "Vigil" in t:
                    drain -= 0.1  # NEW!B119
        if facility in ("FAC", "TP", "PP", "RR", "HR"):
            # Special Comparison Rules: Młynar E2 and Wiš'adel E2 do NOT stack (highest applies).
            mlynar_red = 0.0
            if "Młynar" in shift.cc and r.has("Młynar", 2):
                mlynar_red = 0.05 * smileys + (0.1 if facility in ("PP", "RR", "HR") else 0.0)
            wisadel_red = 0.0
            if "Wiš'adel" in shift.cc and r.has("Wiš'adel", 2):
                wisadel_red = 0.2 if "Civilight Eterna" in shift.cc else 0.1  # SPECIAL!B403
            drain -= max(mlynar_red, wisadel_red)
    return 24 / drain if drain > 0 else float("inf")
