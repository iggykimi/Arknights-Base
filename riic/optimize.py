"""Choose operators for every facility to maximise LMD + EXP per day.

Factories and Trading Posts of both 12 h shifts are chosen in one mixed-integer
linear program: both shifts share one Pure Gold depot, drones are additive base
work time that can go to Trading Posts, Gold Factories or EXP Factories, and
every operator works in one shift at most (except one operator refreshed every
12 h when Fiammetta is owned and enabled). CC, PP, RR, HR and Dorm helpers are
chosen around that core and the whole is repeated until the assignment stops
changing.
"""

import sys
from dataclasses import dataclass, field, replace
from itertools import combinations

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from .model import (
    BSW,
    CC_PRODUCTIVE,
    DURINS,
    ELITE_OPS,
    EXP_PER_DAY,
    GLASGOW,
    GOLD_PER_DAY,
    RHINE,
    ROBOTS,
    SMILEYS,
    SUI,
    Context,
    Output,
    Roster,
    Settings,
    Shift,
    allocate_shifts,
    cc_buffs,
    dorm_aoe,
    dorm_st,
    drone_days,
    evaluate,
    fac_pct,
    hr_pct,
    pp_pct,
    rr_pct,
    tp_result,
)

PER_OPERATOR = 20  # candidate teams kept per operator and kind
LAYERS = 3  # one per shift and one of slack (see _diverse)
MIP_GAP = 1e-3  # see _solve_production; comparisons between plans need a tighter one
CC_TOP = 8  # CC options per shift tried in _best_ccs
SEED_GAP = 0.02  # first round: both shifts look alike and proving 0.1% takes minutes
TIME_LIMIT = 600  # s per solve; on an idle machine they take 2-30 s


@dataclass
class Plan:
    a: Shift
    b: Shift
    trainer: str | None
    workshop: str | None
    dorms: list[tuple[str | None, str | None]]  # (AoE, single target) per DORM
    settings: Settings
    fiammetta_target: str | None = None  # operator refreshed by Fiammetta every 12 h
    dorm_extras: list[str] = field(default_factory=list)  # base-count helpers in distinct DORMs

    def _dorm_groups(self) -> list[set[str]]:
        """Fixed occupants of each of the 4 Dormitories."""
        groups: list[set[str]] = [set() for _ in range(4)]
        for i, (aoe, st) in enumerate(self.dorms[:4]):
            if aoe:
                groups[i].add(aoe)
            if st:
                groups[i].add(st)
        for i, op in enumerate(self.dorm_extras):
            groups[i % 4].add(op)
        if self.fiammetta_target:
            # Place Fiammetta in the least-occupied Dormitory.
            idx = min(range(4), key=lambda i: len(groups[i]))
            groups[idx].add("Fiammetta")
        return groups

    def context(self, shift: Shift, r: Roster) -> Context:
        """The facts a facility reads from the rest of the base, for this shift."""
        s = self.settings
        ops = shift.operators()
        dorm_groups = self._dorm_groups()
        dorm_ops = {o for g in dorm_groups for o in g}
        fixed_ops = ({self.trainer} if self.trainer else set()) | (
            {self.workshop} if self.workshop else set()
        )
        base_ops = ops | dorm_ops | fixed_ops

        cc_b = cc_buffs(shift.cc, r, s)
        pp_count = s.pp_count
        if (
            "Greyy Alter" in shift.pps
            and r.has("Greyy Alter", 2)
            and not (ROBOTS & (set(shift.pps) - {"Greyy Alter"}))
        ):
            pp_count += 1  # SPECIAL!H108
        if cc_b.eunectes_pp and "Lancet-2" in shift.pps:
            pp_count += 2  # SPECIAL!B132

        elite_facs = sum(1 for t, _ in shift.facs if ELITE_OPS & set(t))
        elite_facs += sum(1 for t in shift.tps if ELITE_OPS & set(t))
        elite_facs += sum(1 for o in shift.pps if o in ELITE_OPS)
        elite_facs += sum(1 for g in (shift.cc, shift.rr, *dorm_groups) if ELITE_OPS & set(g))
        elite_facs += sum(1 for o in (shift.hr, self.trainer, self.workshop) if o in ELITE_OPS)

        if shift.facs:
            gold_facs = sum(1 for _, p in shift.facs if p == "Gold")
            recipe_types = len({p for _, p in shift.facs})
        else:
            gold_facs = s.gold_facs if s.gold_facs is not None else min(2, s.fac_count)
            recipe_types = 1 if gold_facs in (0, s.fac_count) else 2

        hr_rr = {3: 10.0, 2: 5.0}.get(s.office_level, 0.0) if shift.hr == "Mr.Nothing" else 0.0

        return Context(
            settings=s,
            cc=cc_b,
            ines_working="Ines" in ops,
            w_working="W" in ops,
            vigil_in_base="Vigil" in base_ops,
            recipe_types=recipe_types,
            gold_facs=gold_facs,
            pp_count=pp_count,
            elite_facilities=elite_facs,
            durins_in_base=len(DURINS & base_ops),
            bsw_in_base=len(BSW & base_ops),
            rhine_in_base=len(RHINE & base_ops),
            logos_trainer=self.trainer == "Logos",
            gummy_in_tp=any("Gummy" in t for t in shift.tps),
            hr_rr_bonus=hr_rr,
        )


def evaluate_plan(plan: Plan, r: Roster) -> tuple[Output, Output]:
    """Evaluate both shifts jointly with a shared Pure Gold depot and optimal additive drones."""
    data = []
    for sh in (plan.a, plan.b):
        ctx = plan.context(sh, r)
        facs = [(fac_pct(t, p, r, ctx), p) for t, p in sh.facs]
        tps = [x for x in (tp_result(t, r, ctx) for t in sh.tps) if x]
        drone = sum(pp_pct(o, r, ctx) for o in sh.pps)
        data.append((facs, tps, drone))
    a, b = allocate_shifts(data, plan.settings)
    return a, b


@dataclass
class _PlanCache:
    """Per-build_plan exact memoization for teams, CC buffs, and production MILPs."""

    teams: dict[tuple, tuple] = field(default_factory=dict)
    prod: dict[tuple, tuple] = field(default_factory=dict)
    cc: dict[tuple[str, ...], object] = field(default_factory=dict)


def _teams_ctx_key(r: Roster, ctx: Context, fac_set: set[str], tp_set: set[str]) -> tuple:
    """Projection of Context onto the exact fields read by fac_pct / tp_result."""
    has_auto_pp = (
        "Weedy" in fac_set
        or "Eunectes" in fac_set
        or ("Passenger" in fac_set and r.has("Passenger", 2))
        or ("Windflit" in fac_set and r.has("Windflit", 2))
    )
    return (
        ctx.settings,
        ctx.cc.fac,
        ctx.cc.gold_fac,
        ctx.cc.tp,
        ctx.cc.tp_siracusa,
        ctx.pp_count if has_auto_pp else 0,
        min(5, ctx.rhine_in_base) if ("Nasti" in fac_set and r.has("Nasti", 2)) else 0,
        ctx.gummy_in_tp if ("Leto" in fac_set and r.has("Leto", 2)) else False,
        min(3, ctx.bsw_in_base) if ("Almond" in fac_set and r.has("Almond", 2)) else 0,
        ctx.ines_working if "Hoederer" in tp_set else False,
        ctx.w_working if ("Hoederer" in tp_set and r.has("Hoederer", 2)) else False,
        ctx.vigil_in_base if "Bellone" in tp_set else False,
        ctx.gold_facs if "Pozëmka" in tp_set else 0,
        min(4, ctx.durins_in_base) if ("Pozëmka" in tp_set and r.has("Pozëmka", 2)) else 0,
        ctx.recipe_types if ("Quartz" in tp_set and r.has("Quartz", 1)) else 0,
        min(10, ctx.elite_facilities) if ("Mantra" in tp_set and r.has("Mantra", 2)) else 0,
    )


def _teams(r: Roster, ctx: Context, available: set[str], cache: _PlanCache | None = None):
    """Candidate (kind, team, value per day, TPResult) for one shift's context."""
    fac_set = r.in_facility("FAC") & available
    tp_set = r.in_facility("TP") & available
    if r.has("Morgan", 2):
        tp_set = tp_set | (GLASGOW & available & set(r.owned))  # skill-less partners for Morgan
    fac_pool = tuple(sorted(fac_set))
    tp_pool = tuple(sorted(tp_set))
    if cache is not None:
        key = (fac_pool, tp_pool, _teams_ctx_key(r, ctx, fac_set, tp_set))
        if key in cache.teams:
            return cache.teams[key]
    teams = []
    for team in combinations(fac_pool, 3):
        for product, per_day in (("Gold", GOLD_PER_DAY), ("EXP", EXP_PER_DAY)):
            value = per_day * (1 + fac_pct(team, product, r, ctx) / 100)
            teams.append((product, team, value, None))
    for team in combinations(tp_pool, 3):
        if res := tp_result(team, r, ctx):
            teams.append(("TP", team, res.lmd, res))
    s = ctx.settings
    by_kind = [
        _diverse([t for t in teams if t[0] == kind], n)
        for kind, n in (("Gold", s.fac_count), ("EXP", s.fac_count), ("TP", s.tp_count))
    ]
    out = tuple(t for kind in by_kind for t in kind)
    if cache is not None:
        cache.teams[key] = out
    return out


def _solve_production(
    r: Roster,
    ctxs: list[Context],
    available: set[str],
    drones: list[float],
    seed: bool = False,
    allow_fiammetta: bool = False,
    cache: _PlanCache | None = None,
) -> tuple[list[tuple[list[tuple[tuple[str, ...], str]], list[tuple[str, ...]]]], str | None]:
    """Best FAC and TP teams for every shift at once, as an integer program.

    One binary per candidate team and shift. Continuous variables aggregated per
    (shift, TP multiplier/gold-rate profile) track natural LMD sold and additive
    drone-days; per-shift continuous variables track drone-days sent to Gold FACs
    and EXP FACs. All shifts share one Pure Gold depot. When ``allow_fiammetta``
    is True, at most one operator may work in both shifts (refreshed every 12 h
    by Fiammetta in a Dormitory).
    """
    s = ctxs[0].settings
    n_sh = len(ctxs)
    shift_teams = [_teams(r, ctx, available, cache) for ctx in ctxs]
    gap = SEED_GAP if seed else MIP_GAP
    cache_key = None
    if cache is not None:
        t_ids = tuple(id(st) for st in shift_teams)
        rdrones = tuple(round(d, 9) for d in drones)
        cache_key = (t_ids, rdrones, seed, allow_fiammetta, gap, s)
        if cache_key in cache.prod:
            out, fiam_target = cache.prod[cache_key]
            return [(list(f), list(t)) for f, t in out], fiam_target
        if n_sh == 2:
            rev_key = (
                (t_ids[1], t_ids[0]),
                (rdrones[1], rdrones[0]),
                seed,
                allow_fiammetta,
                gap,
                s,
            )
            if rev_key in cache.prod:
                out, fiam_target = cache.prod[rev_key]
                return [(list(f), list(t)) for f, t in (out[1], out[0])], fiam_target

    teams = [(k, *t) for k, st in enumerate(shift_teams) for t in st]
    n = len(teams)
    tp_idx = [i for i, t in enumerate(teams) if t[1] == "TP"]
    # Group TP teams by (shift, exact order-value profile): mathematically identical to
    # per-team y/dtp variables while shrinking rows from ~7,000 to ~300.
    tp_groups: dict[tuple[int, float, float], list[int]] = {}
    for i in tp_idx:
        tr = teams[i][4]
        tp_groups.setdefault((teams[i][0], tr.mult, tr.lmd_per_gold), []).append(i)
    group_keys = list(tp_groups)
    n_grp = len(group_keys)

    y_col = {g: n + j for j, g in enumerate(group_keys)}  # natural LMD sold by TP profile g
    dtp_col = {g: n + n_grp + j for j, g in enumerate(group_keys)}  # drone-days on TP profile g
    dgold_col = {k: n + 2 * n_grp + k for k in range(n_sh)}
    dexp_col = {k: n + 2 * n_grp + n_sh + k for k in range(n_sh)}
    base_vars = n + 2 * n_grp + 2 * n_sh

    per_op_shift: dict[tuple[str, int], list[int]] = {}
    per_op_all: dict[str, list[int]] = {}
    for i, (k, _, team, _, _) in enumerate(teams):
        for o in team:
            per_op_shift.setdefault((o, k), []).append(i)
            per_op_all.setdefault(o, []).append(i)

    fiam_ops = (
        sorted(o for o in per_op_all if all((o, k) in per_op_shift for k in range(n_sh)))
        if allow_fiammetta and n_sh == 2
        else []
    )
    fiam_col = {o: base_vars + j for j, o in enumerate(fiam_ops)}
    n_vars = base_vars + len(fiam_ops)

    c = np.zeros(n_vars)
    for i, (_, kind, _, value, _) in enumerate(teams):
        if kind == "EXP":
            c[i] = -value * s.exp_weight
    for g in group_keys:
        tr0 = teams[tp_groups[g][0]][4]
        c[y_col[g]] = -1.0
        c[dtp_col[g]] = -tr0.drone_lmd
    for k in range(n_sh):
        c[dexp_col[k]] = -EXP_PER_DAY * s.exp_weight

    rows, cols, vals, lo, hi = [], [], [], [], []

    def add(entries, low, high):
        if not entries:
            return
        r_i = len(lo)
        for col, val in entries:
            rows.append(r_i)
            cols.append(col)
            vals.append(val)
        lo.append(low)
        hi.append(high)

    # Operator exclusivity (allowing at most one Fiammetta-refreshed operator in both shifts).
    for o, idx in per_op_all.items():
        if o in fiam_col:
            for k in range(n_sh):
                add([(i, 1.0) for i in per_op_shift[(o, k)]], 0.0, 1.0)
            add([(i, 1.0) for i in idx] + [(fiam_col[o], -1.0)], -np.inf, 1.0)
        else:
            add([(i, 1.0) for i in idx], 0.0, 1.0)
    if fiam_ops:
        add([(fiam_col[o], 1.0) for o in fiam_ops], 0.0, 1.0)

    d_budgets = [drone_days(d) for d in drones]
    for k in range(n_sh):
        mine = [i for i, t in enumerate(teams) if t[0] == k]
        gold_i = [i for i in mine if teams[i][1] == "Gold"]
        exp_i = [i for i in mine if teams[i][1] == "EXP"]
        tp_i = [i for i in mine if teams[i][1] == "TP"]
        add([(i, 1.0) for i in gold_i + exp_i], 0.0, float(s.fac_count))
        if s.gold_facs is not None:
            add([(i, 1.0) for i in gold_i], float(s.gold_facs), float(s.gold_facs))
        add([(i, 1.0) for i in tp_i], 0.0, float(s.tp_count))

        budget = d_budgets[k]
        k_groups = [g for g in group_keys if g[0] == k]
        # Drone budget for shift k (additive base days across TPs, Gold FAC, EXP FAC)
        add(
            [(dtp_col[g], 1.0) for g in k_groups] + [(dgold_col[k], 1.0), (dexp_col[k], 1.0)],
            0.0,
            budget,
        )
        # Can only drone Gold/EXP FAC if that shift actually runs at least one Gold/EXP FAC
        add([(dgold_col[k], 1.0)] + [(i, -budget) for i in gold_i], -np.inf, 0.0)
        add([(dexp_col[k], 1.0)] + [(i, -budget) for i in exp_i], -np.inf, 0.0)

    # Keep the same Gold/EXP factory split across both shifts when fixed_recipes is enabled
    if s.fixed_recipes and s.gold_facs is None and n_sh == 2:
        g0 = [(i, 1.0) for i, t in enumerate(teams) if t[0] == 0 and t[1] == "Gold"]
        g1 = [(i, -1.0) for i, t in enumerate(teams) if t[0] == 1 and t[1] == "Gold"]
        add(g0 + g1, 0.0, 0.0)

    # TP natural capacity and drone activation aggregated by (shift, profile)
    for g in group_keys:
        k = g[0]
        grp = tp_groups[g]
        add([(y_col[g], 1.0)] + [(i, -teams[i][3]) for i in grp], -np.inf, 0.0)
        add([(dtp_col[g], 1.0)] + [(i, -d_budgets[k]) for i in grp], -np.inf, 0.0)

    # Shared Pure Gold depot across shifts: total gold sold <= total gold made + stockpile burn
    gold_entries = [(i, -t[3]) for i, t in enumerate(teams) if t[1] == "Gold"]
    gold_entries += [(dgold_col[k], -GOLD_PER_DAY) for k in range(n_sh)]
    for g in group_keys:
        tr0 = teams[tp_groups[g][0]][4]
        gold_entries.append((y_col[g], 1.0 / tr0.lmd_per_gold))
        gold_entries.append((dtp_col[g], tr0.drone_gold))
    add(gold_entries, -np.inf, n_sh * s.gold_stockpile_burn)

    integrality = np.zeros(n_vars)
    integrality[:n] = 1
    integrality[base_vars:] = 1
    ub = np.full(n_vars, np.inf)
    ub[:n] = 1.0
    ub[base_vars:] = 1.0

    res = milp(
        c,
        constraints=LinearConstraint(
            sparse.csr_array((vals, (rows, cols)), shape=(len(lo), n_vars)), lo, hi
        ),
        integrality=integrality,
        bounds=Bounds(np.zeros(n_vars), ub),
        # Within 0.1% of the optimum is far below the guide's own rounding. The gap,
        # not the clock, ends the solve: a time limit made the plan depend on how
        # busy the machine was. TIME_LIMIT is only a safety net and warns below.
        options={"mip_rel_gap": gap, "time_limit": TIME_LIMIT},
    )
    if res.x is None:
        raise RuntimeError(f"MILP failed: {res.message}")
    if res.status != 0:  # time limit: a plan, but not proven within MIP_GAP
        print(f"aviso: {res.message} (gap {res.mip_gap:.2%})", file=sys.stderr)

    out = []
    for k in range(n_sh):
        chosen = [teams[i] for i in range(n) if teams[i][0] == k and res.x[i] > 0.5]
        facs = [(team, kind) for _, kind, team, _, _ in chosen if kind in ("Gold", "EXP")]
        out.append((facs, [team for _, kind, team, _, _ in chosen if kind == "TP"]))
    fiam_target = next((o for o in fiam_ops if res.x[fiam_col[o]] > 0.5), None)
    # Only record Fiammetta if the operator was actually chosen in both shifts.
    if fiam_target is not None:
        s0 = {o for t, _ in out[0][0] for o in t} | {o for t in out[0][1] for o in t}
        s1 = {o for t, _ in out[1][0] for o in t} | {o for t in out[1][1] for o in t}
        if not (fiam_target in s0 and fiam_target in s1):
            fiam_target = None
    if cache is not None and cache_key is not None:
        cache.prod[cache_key] = ([(list(f), list(t)) for f, t in out], fiam_target)
    return out, fiam_target


def _production(
    r: Roster, ctxs: list[Context], available: set[str], drones: list[float], seed=False
):
    """Best FAC and TP teams for every shift at once (without Fiammetta)."""
    out, _ = _solve_production(r, ctxs, available, drones, seed=seed, allow_fiammetta=False)
    return out


def _diverse(teams: list[tuple[str, tuple[str, ...], float]], per_shift: int) -> list:
    """Keep the PER_OPERATOR best teams each operator is in, in layers.

    A team below every member's top list is only worth picking when its better
    partners are busy, which is exactly what happens to the second shift: the top
    lists of second-tier operators are full of teams with the first shift's stars.
    So after each layer the members of its ``per_shift`` best disjoint teams are
    set aside and the rest is pruned again. With one layer chiro10's shift B got
    no TP; three layers beat two layers of 30 or 45 teams per operator."""
    pool = sorted(teams, key=lambda t: -t[2])
    kept: dict[tuple[str, ...], tuple] = {}
    for _ in range(LAYERS):
        seen: dict[str, int] = {}
        busy: set[str] = set()
        picked = 0
        for t in pool:
            if any(seen.get(o, 0) < PER_OPERATOR for o in t[1]):
                kept.setdefault(t[1], t)
                for o in t[1]:
                    seen[o] = seen.get(o, 0) + 1
                if picked < per_shift and not busy & set(t[1]):
                    busy |= set(t[1])
                    picked += 1
        pool = [t for t in pool if not busy & set(t[1])]
    return list(kept.values())


def _cc_options(
    r: Roster,
    ctx: Context,
    available: set[str],
    facs,
    tps,
    drone: float,
    cache: _PlanCache | None = None,
) -> list:
    """(score, CC) for every distinct set of productive CC buffs, best first.

    Of the CCs giving the same production buffs only the first is kept: fewer
    and earlier members."""
    s = ctx.settings
    cands = [o for o in CC_PRODUCTIVE if o in available and r.has(o)]
    cc_cache = cache.cc if cache is not None else None
    options: dict = {}
    for size in range(6):
        for cc in combinations(cands, size):
            if cc_cache is not None:
                b = cc_cache.get(cc)
                if b is None:
                    b = cc_buffs(cc, r, s)
                    cc_cache[cc] = b
            else:
                b = cc_buffs(cc, r, s)
            # Key by production-relevant CC buffs so different support buffs don't explode options.
            key = (b.fac, b.gold_fac, b.tp, b.tp_siracusa, b.kaltsit, b.eunectes_pp)
            if key in options:
                continue
            c_copy = replace(ctx, cc=b)
            f = [(fac_pct(t, p, r, c_copy), p) for t, p in facs]
            t = [x for x in (tp_result(t, r, c_copy) for t in tps) if x]
            # Rank by total raw facility value so shared-depot Gold buffs (Sakiko) aren't undervalued.
            score = (
                sum(GOLD_PER_DAY * (1 + p / 100) * 500 for p, prod in f if prod == "Gold")
                + sum(EXP_PER_DAY * (1 + p / 100) * s.exp_weight for p, prod in f if prod == "EXP")
                + sum(x.lmd for x in t)
            )
            options[key] = (score, cc)
    return sorted(options.values(), key=lambda o: (-round(o[0], 6), len(o[1])))


def _pair_value(r: Roster, ctxs: list[Context], production, drones: list[float], ccs) -> float:
    """Exact shared-depot value of a pair of CCs on the given production & drones."""
    s = ctxs[0].settings
    data = []
    for ctx, (facs, tps), d, cc in zip(ctxs, production, drones, ccs):
        c_copy = replace(ctx, cc=cc_buffs(cc, r, s))
        f = [(fac_pct(t, p, r, c_copy), p) for t, p in facs]
        t = [x for x in (tp_result(t, r, c_copy) for t in tps) if x]
        data.append((f, t, d))
    return sum(o.value for o in allocate_shifts(data, s))


def _best_ccs(
    r: Roster,
    ctxs: list[Context],
    available: set[str],
    production,
    drones,
    cache: _PlanCache | None = None,
) -> list:
    """Productive CCs of both shifts, chosen together under the shared-depot model."""
    opts = [
        _cc_options(r, ctx, available, facs, tps, d, cache)
        for ctx, (facs, tps), d in zip(ctxs, production, drones)
    ]
    best = (-1.0, ((), ()))
    for first in (0, 1):
        other = 1 - first
        for _, cc in opts[first][:CC_TOP]:
            ctx, (facs, tps) = ctxs[other], production[other]
            rest_opts = _cc_options(r, ctx, available - set(cc), facs, tps, drones[other], cache)
            for _, cc2 in rest_opts[:CC_TOP]:
                pair = (cc, cc2) if first == 0 else (cc2, cc)
                val = _pair_value(r, ctxs, production, drones, pair)
                if val > best[0] + 1e-6 or (
                    abs(val - best[0]) <= 1e-6
                    and sum(len(x) for x in pair) < sum(len(x) for x in best[1])
                ):
                    best = (val, pair)
    for ctx, cc in zip(ctxs, best[1]):
        ctx.cc = cc_buffs(cc, r, ctxs[0].settings)
    return list(best[1])


def _fill_cc(
    cc: tuple[str, ...], shift: Shift, r: Roster, s: Settings, available: set[str]
) -> tuple[str, ...]:
    """Fill free CC slots: first whoever adds clue or HR speed (counting Wiš'adel's
    Ines buff only in Ines's shift), then Elite Ops if Mantra/Kal'tsit Alter need
    them, then morale-drain reducers (Wiš'adel, Młynar, Smileys)."""
    ines_here = "Ines" in shift.rr
    pramanix_here = shift.hr == "Pramanix Alter" and r.has("Pramanix Alter", 2)

    def support(members) -> float:
        b = cc_buffs(tuple(members), r, s)
        return (
            b.rr
            + (b.rr_ines if ines_here else 0.0)
            + b.hr
            + (10.0 if (pramanix_here and b.silverash_alter) else 0.0)
        )

    out = list(cc)
    while len(out) < 5:
        cands = [o for o in CC_PRODUCTIVE if o in available and o not in out and r.has(o)]
        best = max(cands, key=lambda o: support([*out, o]), default=None)
        if best is None or support([*out, best]) <= support(out):
            break  # only the strongest buff of a kind counts: a second one adds nothing
        out.append(best)

    # If Mantra/Kal'tsit Alter works in this shift and CC has no Elite Op yet, Raidian
    # gives both +2% TP / +4% HR and -0.05 Smiley MD.
    wants_elite = (
        any("Mantra" in t for t in shift.tps) or shift.hr == "Kal'tsit Alter"
    ) and not (ELITE_OPS & set(out))
    if wants_elite and len(out) < 5 and "Raidian" in available and "Raidian" not in out:
        out.append("Raidian")

    # Fill remaining slots with base-wide morale reducers: Wiš'adel E2 (+Civilight = -0.20)
    # or Młynar E2 + Smileys.
    need = {"Wiš'adel": 2, "Młynar": 2, **SMILEYS}
    order = (
        ["Wiš'adel", "Młynar", *sorted(SMILEYS)]
        if "Civilight Eterna" in out
        else ["Młynar", "Wiš'adel", *sorted(SMILEYS)]
    )
    for op in order:
        if len(out) == 5:
            break
        if op in available and op not in out and r.has(op, need.get(op, 0)):
            out.append(op)
    return tuple(out)


def _best_pps(r: Roster, ctxs: list[Context], production, pool: set[str], used: set[str]):
    """Assign PPs to both shifts, trying both shift priorities and picking the higher
    total value (so Proviso gets the strongest PPs when droning TPs)."""
    s = ctxs[0].settings
    free_pp = (r.in_facility("PP") & pool) - used

    def assign(first: int):
        pps: list[list[str]] = [[], []]
        taken: set[str] = set()
        for k in (first, 1 - first):
            cands = free_pp - taken
            pick = sorted(cands, key=lambda o: (-pp_pct(o, r, ctxs[k]), o))[: s.pp_count]
            pps[k] = pick
            taken |= set(pick)
        return pps

    best_pps = assign(0)
    best_val = -1.0
    for first in (0, 1):
        pps = assign(first)
        drones = [sum(pp_pct(o, r, c) for o in pp) for pp, c in zip(pps, ctxs)]
        data = []
        for (facs, tps), ctx, d in zip(production, ctxs, drones):
            f = [(fac_pct(t, p, r, ctx), p) for t, p in facs]
            t = [x for x in (tp_result(t, r, ctx) for t in tps) if x]
            data.append((f, t, d))
        val = sum(o.value for o in allocate_shifts(data, s))
        if val > best_val + 1e-6:
            best_val = val
            best_pps = pps
    return best_pps


def _best_rr(r: Roster, ctx: Context, available: set[str]) -> tuple[str, ...]:
    pool = sorted(r.in_facility("RR") & available)
    return max(combinations(pool, 2), key=lambda t: rr_pct(t, r, ctx), default=())


def _best_hr(r: Roster, ctx: Context, available: set[str]) -> str | None:
    pool = sorted(r.in_facility("HR") & available)
    return max(pool, key=lambda o: hr_pct(o, r, ctx), default=None)


def _workshop(r: Roster, available: set[str]) -> str | None:
    """Best crafter for every recipe (WS!B161 "General Crafters")."""
    pool = [
        s
        for (op, fac), skills in r.active.items()
        if fac == "WS" and op in available
        for s in skills
        if s.effect and s.section == "General Crafters"
    ]
    return max(pool, key=lambda s: (s.effect.pct, s.operator)).operator if pool else None


def _dorms(r: Roster, s: Settings, available: set[str], sui_in_base: int = 1):
    aoe = sorted(
        (o for o in r.in_facility("DORM") & available if dorm_aoe(o, r, s, sui_in_base) > 0),
        key=lambda o: (-dorm_aoe(o, r, s, sui_in_base), o),
    )
    chosen_aoe = aoe[:4]
    st = sorted(
        (o for o in r.in_facility("DORM") & available - set(chosen_aoe) if dorm_st(o, r) > 0),
        key=lambda o: (-dorm_st(o, r), o),
    )[:4]
    return [
        (chosen_aoe[i] if i < len(chosen_aoe) else None, st[i] if i < len(st) else None)
        for i in range(4)
    ]


def _dorm_extras(
    r: Roster, shifts: list[Shift], dorms: list[tuple[str | None, str | None]], free: set[str]
) -> list[str]:
    """Place free base-count helpers in Dormitories when an active operator uses them
    (Elite Ops for Mantra/Kal'tsit Alter, Durins for Pozëmka, BSW for Almond, Rhine for Nasti).
    Capped at 4 (at most one per Dormitory) so resting capacity stays healthy."""
    extras: list[str] = []
    dorm_healers = {o for pair in dorms for o in pair if o}
    shift_ops = {o for sh in shifts for o in sh.operators()}

    def add_needed(group: set[str], limit: int) -> None:
        already = len(group & dorm_healers)
        for op in sorted((group & free) - set(extras)):
            if len(extras) >= 4 or already >= limit:
                break
            extras.append(op)
            already += 1

    if ("Mantra" in shift_ops and r.has("Mantra", 2)) or (
        "Kal'tsit Alter" in shift_ops and r.has("Kal'tsit Alter", 2)
    ):
        add_needed(ELITE_OPS, 4)
    if "Pozëmka" in shift_ops and r.has("Pozëmka", 2):
        add_needed(DURINS, 4)
    if "Almond" in shift_ops and r.has("Almond", 2):
        add_needed(BSW, 3)
    if "Nasti" in shift_ops and r.has("Nasti", 2):
        add_needed(RHINE, 5)
    if "Bellone" in shift_ops and r.has("Bellone") and "Vigil" not in shift_ops:
        add_needed({"Vigil"}, 1)
    return extras


def _round(
    plan: Plan,
    r: Roster,
    pool: set[str],
    seed: bool,
    allow_fiammetta: bool,
    cache: _PlanCache | None = None,
) -> tuple[list[Shift], str | None]:
    """Production for the CC/PP of ``plan``, then PP, CC, RR and HR around it."""
    shifts = [plan.a, plan.b]
    ctxs = [plan.context(sh, r) for sh in shifts]
    drones = [sum(pp_pct(o, r, c) for o in sh.pps) for sh, c in zip(shifts, ctxs)]
    available = pool - set(plan.a.cc) - set(plan.b.cc)
    production, fiam_target = _solve_production(
        r, ctxs, available, drones, seed=seed, allow_fiammetta=allow_fiammetta, cache=cache
    )
    used = {o for facs, tps in production for t in [*(t for t, _ in facs), *tps] for o in t}
    pps = _best_pps(r, ctxs, production, pool, used)
    used |= {o for pp in pps for o in pp}
    drones = [sum(pp_pct(o, r, c) for o in pp) for pp, c in zip(pps, ctxs)]
    ccs = _best_ccs(r, ctxs, pool - used, production, drones, cache)
    used |= {o for cc in ccs for o in cc}
    new = []
    for (facs, tps), ctx, pp, cc in zip(production, ctxs, pps, ccs):
        rr = _best_rr(r, ctx, pool - used)
        used |= set(rr)
        hr = _best_hr(r, ctx, pool - used)
        used |= {hr} - {None}
        new.append(Shift(cc, facs, tps, pp, rr, hr))
    return new, fiam_target


def _refresh_fixed(plan: Plan, r: Roster, everyone: set[str], keep_ws: str | None) -> None:
    """Update dorm healers, dorm helpers and (if not pre-reserved) Workshop around shifts."""
    busy = plan.a.operators() | plan.b.operators()
    reserved = {o for o in (plan.trainer, keep_ws) if o}
    if plan.fiammetta_target:
        reserved.add("Fiammetta")
    free = everyone - busy - reserved
    if keep_ws is None:
        plan.workshop = _workshop(r, free)
        if plan.workshop:
            free -= {plan.workshop}
    else:
        plan.workshop = keep_ws
    sui_count = len(SUI & (busy | reserved | {"Yu"}))
    plan.dorms = _dorms(r, plan.settings, free, sui_in_base=min(4, max(1, sui_count)))
    dorm_healers = {o for pair in plan.dorms for o in pair if o}
    plan.dorm_extras = _dorm_extras(r, [plan.a, plan.b], plan.dorms, free - dorm_healers)


def _converge(
    plan: Plan,
    r: Roster,
    everyone: set[str],
    pool: set[str],
    keep_ws: str | None,
    rounds: int,
    seed: bool,
    allow_fiammetta: bool,
    cache: _PlanCache | None = None,
):
    """(value, snapshot) of the best round; rounds can cycle so the best seen is kept."""
    best = (-1.0, ([plan.a, plan.b], plan.fiammetta_target, plan.dorms, plan.dorm_extras, plan.workshop))
    for round_ in range(rounds):
        new, fiam_target = _round(
            plan, r, pool, seed=seed and round_ == 0, allow_fiammetta=allow_fiammetta, cache=cache
        )
        same = new == [plan.a, plan.b] and fiam_target == plan.fiammetta_target
        plan.a, plan.b = new
        plan.fiammetta_target = fiam_target
        _refresh_fixed(plan, r, everyone, keep_ws)
        a_out, b_out = evaluate_plan(plan, r)
        value = a_out.value + b_out.value
        if value > best[0] + 1e-6:
            best = (value, ([plan.a, plan.b], plan.fiammetta_target, list(plan.dorms), list(plan.dorm_extras), plan.workshop))
        if same:
            break
    return best


def build_plan(r: Roster, s: Settings, rounds: int = 6) -> Plan:
    everyone = set(r.owned)
    trainer = "Logos" if r.has("Logos", 2) else None  # TR!J28: unique trainer
    # Only pre-reserve Workshop for Kal'tsit Alter (Elite Op for Mantra, not used in FAC/TP/PP/CC).
    # Other crafters (like Kal'tsit E2 in chiro10) stay free for CC/production and WS is picked after.
    keep_ws = "Kal'tsit Alter" if r.has("Kal'tsit Alter") else None
    allow_fiam = s.use_fiammetta and r.has("Fiammetta")
    empty = Shift((), [], [], [], (), None)
    plan = Plan(empty, empty, trainer, keep_ws, [], s)
    # Seed dorms/extras once so round 0 already sees free Durins / Elite Ops in Dormitories.
    _refresh_fixed(plan, r, everyone, keep_ws)

    pool = everyone - {o for o in (trainer, keep_ws) if o}
    if allow_fiam:
        pool -= {"Fiammetta"}

    cache = _PlanCache()
    # Production and CC are chosen in turns, and where that stops depends on where
    # it starts: a second start swaps the shifts' CCs (a band can be worth more in
    # the other shift). The best plan seen is kept.
    best = _converge(
        plan,
        r,
        everyone,
        pool,
        keep_ws,
        rounds,
        seed=True,
        allow_fiammetta=allow_fiam,
        cache=cache,
    )
    (sa, sb), fiam, dorms, extras, ws = best[1]
    plan.a, plan.b = replace(sa, cc=sb.cc), replace(sb, cc=sa.cc)
    plan.fiammetta_target, plan.dorms, plan.dorm_extras, plan.workshop = fiam, dorms, extras, ws
    best2 = _converge(
        plan,
        r,
        everyone,
        pool,
        keep_ws,
        rounds,
        seed=False,
        allow_fiammetta=allow_fiam,
        cache=cache,
    )
    best = max(best, best2, key=lambda b: b[0])
    (plan.a, plan.b), plan.fiammetta_target, plan.dorms, plan.dorm_extras, plan.workshop = best[1]

    a_out, b_out = evaluate_plan(plan, r)
    if b_out.value > a_out.value:
        plan.a, plan.b = plan.b, plan.a  # A is the stronger shift

    # Finalize fixed rooms & fill free CC slots (preferring Wiš'adel in Ines's shift).
    _refresh_fixed(plan, r, everyone, keep_ws)
    busy = plan.a.operators() | plan.b.operators()
    fixed = {o for o in (plan.trainer, plan.workshop) if o}
    fixed |= {o for pair in plan.dorms for o in pair if o} | set(plan.dorm_extras)
    if plan.fiammetta_target:
        fixed.add("Fiammetta")
    free = everyone - busy - fixed
    # Fill the shift with Ines in RR first so Wiš'adel lands in Ines's shift when available.
    if "Ines" in plan.b.rr and "Ines" not in plan.a.rr:
        plan.b = replace(plan.b, cc=_fill_cc(plan.b.cc, plan.b, r, s, free))
        plan.a = replace(plan.a, cc=_fill_cc(plan.a.cc, plan.a, r, s, free - set(plan.b.cc)))
    else:
        plan.a = replace(plan.a, cc=_fill_cc(plan.a.cc, plan.a, r, s, free))
        plan.b = replace(plan.b, cc=_fill_cc(plan.b.cc, plan.b, r, s, free - set(plan.a.cc)))
    return plan


def plan_value(plan: Plan, r: Roster, shift: Shift) -> Output:
    return evaluate(shift, r, plan.context(shift, r))


def all_assigned(plan: Plan) -> list[str]:
    """All assigned operator placements. Note: ``plan.fiammetta_target`` intentionally
    appears in both shifts (refreshed every 12 h by Fiammetta in a Dormitory)."""
    ops = [*plan.a.operators(), *plan.b.operators()]
    ops += [o for o in (plan.trainer, plan.workshop) if o]
    ops += [o for pair in plan.dorms for o in pair if o]
    ops += list(plan.dorm_extras)
    if plan.fiammetta_target:
        ops.append("Fiammetta")
    return ops
