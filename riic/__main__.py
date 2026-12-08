"""python -m riic [USER ...]: download each player's Krooster roster and rebuild their plan.

Players live in players/<user>/: roster.json (from Krooster), base_plan.md and
skills_owned.csv (generated) and, optionally, settings.json with what differs from
the defaults, e.g. {"layout": "252", "office_level": 2}. With no USER, every folder
in players/ is updated; a new USER gets a new folder.
"""

import argparse
import csv
import json
from dataclasses import fields, replace
from pathlib import Path

from . import krooster
from .excel import WORKBOOK, require_workbook
from .gamedata import all_skills
from .model import (
    EXP_PER_DAY,
    GOLD_PER_DAY,
    LAYOUTS,
    MODELLED,
    SUI,
    DroneUse,
    Roster,
    Settings,
    dorm_aoe,
    dorm_st,
    fac_pct,
    hours,
    hr_pct,
    pp_pct,
    rr_pct,
    tp_result,
    unlocked,
)
from .optimize import Plan, build_plan, evaluate_plan
from .roster import load_roster

ROOT = Path(__file__).resolve().parent.parent
PLAYERS = ROOT / "players"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("users", nargs="*", help="Krooster users (default: every players/ folder)")
    ap.add_argument("--no-fetch", action="store_true", help="use the saved roster.json")
    ap.add_argument("--excel", type=Path, default=WORKBOOK, help="guide workbook (.xlsx)")
    ap.add_argument("--cache", type=Path, default=ROOT / ".cache" / "gamedata")
    # These override players/<user>/settings.json for this run.
    ap.add_argument("--layout", choices=sorted(LAYOUTS))
    ap.add_argument("--office-level", type=int)
    ap.add_argument("--exp-weight", type=float, help="LMD worth of 1 EXP (default 1)")
    ap.add_argument("--gold-facs", type=int, help="fix the Gold FACs per shift")
    ap.add_argument(
        "--switch-recipes",
        action="store_true",
        help="allow a different Gold/EXP factory split between shifts",
    )
    ap.add_argument(
        "--no-fiammetta",
        action="store_true",
        help="do not use Fiammetta to run one operator in both shifts",
    )
    ap.add_argument(
        "--gold-burn",
        type=float,
        help="extra gold bars/day to burn from existing depot stockpile (default 0)",
    )
    args = ap.parse_args()

    require_workbook(args.excel)  # before the downloads, so a missing file fails fast
    users = args.users or sorted(p.name for p in PLAYERS.iterdir() if p.is_dir())
    if not args.no_fetch:  # before the slow part, so a private profile fails fast
        for user in users:
            try:
                n = krooster.save(user, PLAYERS / user / "roster.json")
            except (RuntimeError, OSError) as e:  # private profile, typo, no network
                raise SystemExit(f"{user}: {e}") from e
            print(f"{user}: {n} operadores de Krooster")
    skills, names = all_skills(args.excel, args.cache)
    overrides: dict = {
        k: v
        for k in ("layout", "office_level", "exp_weight", "gold_facs")
        if (v := getattr(args, k)) is not None
    }
    if args.switch_recipes:
        overrides["fixed_recipes"] = False
    if args.no_fiammetta:
        overrides["use_fiammetta"] = False
    if args.gold_burn is not None:
        overrides["gold_stockpile_burn"] = args.gold_burn
    for user in users:
        folder = PLAYERS / user
        settings = replace(player_settings(folder), **overrides)
        r = Roster(load_roster(folder / "roster.json", names), skills)
        plan = build_plan(r, settings)
        write_skills(r, folder / "skills_owned.csv")
        text = render_plan(plan, r, facility_rows(plan, r), user)
        (folder / "base_plan.md").write_text(text, encoding="utf-8", newline="\n")
        a, b = evaluate_plan(plan, r)
        day = f"{(a.lmd + b.lmd) / 2:,.0f} LMD + {(a.exp + b.exp) / 2:,.0f} EXP al día"
        print(f"{user}: {day.replace(',', '.')} -> {folder / 'base_plan.md'}")


def player_settings(folder: Path) -> Settings:
    """Settings() with players/<user>/settings.json applied, if there is one."""
    path = folder / "settings.json"
    if not path.exists():
        return Settings()
    data = json.loads(path.read_text(encoding="utf-8"))
    unknown = set(data) - {f.name for f in fields(Settings)}
    if unknown:
        raise ValueError(f"{path}: unknown settings {sorted(unknown)}")
    if data.get("layout", "243") not in LAYOUTS:
        raise ValueError(f"{path}: layout must be one of {sorted(LAYOUTS)}")
    return Settings(**data)


def write_skills(r: Roster, path: Path) -> None:
    """The workbook filtered to owned operators: one row per skill clause."""
    seen = set()
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["operador", "elite_actual", "instalacion", "elite_requerida",
                    "nivel_requerido", "activa", "calculo", "habilidad", "seccion", "fuente"])  # fmt: skip
        for s in sorted(r.skills, key=lambda s: (s.operator.casefold(), s.facility, s.elite)):
            o = r.owned.get(s.operator)
            key = (s.operator, s.facility, s.elite, s.level, s.text)
            if not o or key in seen:
                continue
            seen.add(key)
            active = unlocked(o, s)
            modelled = s.operator in MODELLED.get(s.facility, ()) or (
                s.facility == "TP" and s.operator in r.better_orders
            )
            calc = "numerico" if s.effect else ("formula" if modelled else "no")
            w.writerow([s.operator, o.elite, s.facility, s.elite, s.level or "",
                        "si" if active else "no", calc, s.text, s.section, s.cell])  # fmt: skip


def facility_rows(plan: Plan, r: Roster) -> list[dict]:
    rows = []
    for name, shift in (("A", plan.a), ("B", plan.b)):
        ctx = plan.context(shift, r)

        def row(fac, ops, product, pct, per_day, unit, facility, _name=name, _shift=shift):
            rows.append({
                "turno": _name, "instalacion": fac, "operadores": ", ".join(ops),
                "producto": product, "productividad_pct": round(pct, 1),
                "produccion_dia": round(per_day), "unidad": unit,
                "horas_min": round(min(hours(o, facility, _shift, r) for o in ops), 1),
            })  # fmt: skip

        row("CC", shift.cc, "", 0, 0, "", "CC")
        for i, (team, prod) in enumerate(shift.facs, 1):
            pct = fac_pct(team, prod, r, ctx)
            per_day = (GOLD_PER_DAY if prod == "Gold" else EXP_PER_DAY) * (1 + pct / 100)
            row(
                f"FAC{i}",
                team,
                prod,
                pct,
                per_day,
                "barras" if prod == "Gold" else "EXP",
                "FAC",
            )
        for i, team in enumerate(shift.tps, 1):
            t = tp_result(team, r, ctx)
            row(f"TP{i}", team, "LMD", t.effective_pct, t.lmd, "LMD", "TP")
        for i, op in enumerate(shift.pps, 1):
            row(f"PP{i}", (op,), "drones", pp_pct(op, r, ctx), 0, "", "PP")
        if shift.rr:
            row("RR", shift.rr, "pistas", rr_pct(shift.rr, r, ctx), 0, "", "RR")
        if shift.hr:
            row("HR", (shift.hr,), "contacto", hr_pct(shift.hr, r, ctx), 0, "", "HR")
    return rows


def _shift_table(rows: list[dict], name: str) -> list[str]:
    out = ["| Instalación | Operadores | Producto | Productividad | Por día | Horas |",
           "|---|---|---|---|---|---|"]  # fmt: skip
    for x in rows:
        if x["turno"] != name:
            continue
        pct = f"+{x['productividad_pct']}%" if x["producto"] else "—"
        day = f"{x['produccion_dia']:,} {x['unidad']}".replace(",", ".") if x["unidad"] else "—"
        out.append(f"| {x['instalacion']} | {x['operadores']} | {x['producto'] or '—'} "
                   f"| {pct} | {day} | {x['horas_min']} |")  # fmt: skip
    return out


def _describe_drones(drones: DroneUse, tps: list[tuple[str, ...]], r: Roster, ctx) -> str:
    """Human-readable breakdown of where a shift's drones go."""
    total = sum(drones.tp) + drones.gold_fac + drones.exp_fac
    if total < 1e-4:
        return "sin drones necesarios"
    parts = []
    for i, (days, team) in enumerate(zip(drones.tp, tps), 1):
        if days > 1e-3:
            tr = tp_result(team, r, ctx)
            share = round(days / total * 100)
            lmd = f"{days * tr.drone_lmd:,.0f}".replace(",", ".")
            label = f"TP{i} ({', '.join(team)})"
            parts.append(f"{label} ({share}%, +{lmd} LMD)" if share < 99 else f"{label} (+{lmd} LMD)")
    if drones.gold_fac > 1e-3:
        share = round(drones.gold_fac / total * 100)
        bars = drones.gold_fac * GOLD_PER_DAY
        parts.append(
            f"Gold FAC ({share}%, +{bars:.1f} barras/día)"
            if share < 99
            else f"Gold FAC (+{bars:.1f} barras/día)"
        )
    if drones.exp_fac > 1e-3:
        share = round(drones.exp_fac / total * 100)
        exp = f"{drones.exp_fac * EXP_PER_DAY:,.0f}".replace(",", ".")
        parts.append(
            f"EXP FAC ({share}%, +{exp} EXP/día)" if share < 99 else f"EXP FAC (+{exp} EXP/día)"
        )
    return " + ".join(parts)


def _quick_setup(
    plan: Plan, r: Roster, a_out, b_out, dorm_slots: list[list[str]]
) -> list[str]:
    """Compact cheatsheet ready to copy into Arknights without reading the full tables."""
    gold_n = sum(1 for _, p in plan.a.facs if p == "Gold")
    exp_n = len(plan.a.facs) - gold_n
    same = gold_n == sum(1 for _, p in plan.b.facs if p == "Gold")
    recipe = (
        f"**{gold_n} Oro + {exp_n} EXP fijas** (no cambiar recetas entre turnos)"
        if same
        else "recetas distintas por turno"
    )
    fixed_parts = [f"TR: {plan.trainer or '—'}", f"WS: {plan.workshop or '—'}"]
    for i, parts in enumerate(dorm_slots, 1):
        names = [p.split(" (", 1)[0] for p in parts]
        fixed_parts.append(f"DORM{i}: {', '.join(names) or '—'}")
    lines = [
        "## Vista rápida (para poner en el juego)",
        "",
        f"- **Fábricas:** {recipe}.",
        f"- **Fijos (no rotan):** {' · '.join(fixed_parts)}.",
    ]
    if plan.fiammetta_target:
        lines.append(
            f"- **Cada 12 h con Fiammetta:** pasa a **{plan.fiammetta_target}** por el "
            "dormitorio de Fiammetta para recargar su moral al 100% y vuelve a ponerla en el TP."
        )
    for name, shift, out in (("A", plan.a, a_out), ("B", plan.b, b_out)):
        ctx = plan.context(shift, r)
        golds = [f"({i}) {', '.join(t)}" for i, (t, p) in enumerate(shift.facs, 1) if p == "Gold"]
        exps = [f"({i}) {', '.join(t)}" for i, (t, p) in enumerate(shift.facs, 1) if p == "EXP"]
        tps = [f"({i}) {', '.join(t)}" for i, t in enumerate(shift.tps, 1)]
        lines += [
            "",
            f"**Turno {name}**",
            f"- `CC:` {', '.join(shift.cc)}",
            f"- `Gold:` {' · '.join(golds) or '—'}",
            f"- `EXP:` {' · '.join(exps) or '—'}",
            f"- `TP:` {' · '.join(tps)}",
            f"- `PP:` {', '.join(shift.pps)} · `RR:` {', '.join(shift.rr)} · `HR:` {shift.hr or '—'}",
            f"- `Drones:` {_describe_drones(out.drones, shift.tps, r, ctx)}",
        ]
    return lines


def render_plan(plan: Plan, r: Roster, rows: list[dict], user: str) -> str:
    s = plan.settings
    a_out, b_out = evaluate_plan(plan, r)
    daily_lmd = (a_out.lmd + b_out.lmd) / 2
    daily_exp = (a_out.exp + b_out.exp) / 2
    daily_gold_made = (a_out.gold_made + b_out.gold_made) / 2
    daily_gold_need = (a_out.gold_needed + b_out.gold_needed) / 2
    gold_stalled = daily_gold_need > daily_gold_made + s.gold_stockpile_burn + 0.5

    # Assign dorm extras and Fiammetta to distinct dormitories (matching Plan._dorm_groups).
    dorm_slots: list[list[str]] = [[] for _ in range(4)]
    sui_count = len(
        SUI & (plan.a.operators() | plan.b.operators() | {o for p in plan.dorms for o in p if o})
    )
    for i, (aoe, st) in enumerate(plan.dorms[:4]):
        if aoe:
            dorm_slots[i].append(f"{aoe} (+{dorm_aoe(aoe, r, s, sui_count):.2f} AoE)")
        if st:
            dorm_slots[i].append(f"{st} (+{dorm_st(st, r):.2f} ST)")
    for i, op in enumerate(plan.dorm_extras):
        dorm_slots[i % 4].append(f"{op} (pasivo base)")
    if plan.fiammetta_target:
        idx = min(range(4), key=lambda i: len(dorm_slots[i]))
        dorm_slots[idx].append(f"Fiammetta (refresca a {plan.fiammetta_target})")

    lines = [
        f"# Plan de base de {user} ({s.layout[0]}-{s.layout[1]}-{s.layout[2]})",
        "",
        (
            f"Generado con `python -m riic {user}` a partir de su roster de Krooster "
            f"(`roster.json`, {len(r.owned)} operadores), "
            "`Arknights Base Combo Guide.xlsx` y los datos del juego EN (las habilidades que "
            "la guía no lista). No editar a mano: cambia el roster o los supuestos y vuelve a "
            "generarlo."
        ),
        "",
        (
            "Los dos turnos se eligen a la vez para rotar cada 12 h con depósito de oro "
            "compartido; el A es el que más produce. «Horas» es lo que aguanta el operador que "
            "antes se queda sin moral (24 de moral, CC lvl 5)."
        ),
        "",
        "## Resumen diario",
        "",
        f"- **LMD/día:** {daily_lmd:,.0f}".replace(",", "."),
        f"- **EXP/día:** {daily_exp:,.0f}".replace(",", "."),
        f"- **Total (LMD + EXP):** {daily_lmd + daily_exp * s.exp_weight:,.0f}".replace(",", "."),
        f"- **Oro (media 24 h):** {daily_gold_made:.1f} barras/día fabricadas, "
        f"{daily_gold_need:.1f} pedidas por los TP (depósito compartido entre turnos)"
        + (
            f" — quemando {s.gold_stockpile_burn:.1f} barras/día del depósito acumulado"
            if s.gold_stockpile_burn > 0
            else ""
        ),
    ]
    if plan.fiammetta_target:
        lines.append(
            f"- **Fiammetta:** refresca la moral de **{plan.fiammetta_target}** cada 12 h "
            "para trabajar en ambos turnos."
        )
    lines += ["", *_quick_setup(plan, r, a_out, b_out, dorm_slots)]

    for name, shift, out in (("A", plan.a, a_out), ("B", plan.b, b_out)):
        ctx = plan.context(shift, r)
        slug = name.lower()
        lines += [
            "",
            f"## Turno {name}",
            "",
            "<picture>",
            f'  <source media="(prefers-color-scheme: dark)" srcset="shift-{slug}-dark.svg">',
            f'  <img alt="Plano de base de {user}, Turno {name}" src="shift-{slug}-light.svg">',
            "</picture>",
            "",
            *_shift_table(rows, name),
            "",
        ]
        lines += [
            f"- **LMD/día:** {out.lmd:,.0f}".replace(",", "."),
            f"- **EXP/día:** {out.exp:,.0f}".replace(",", "."),
            f"- **Oro:** {out.gold_made:.1f} barras/día fabricadas, "
            f"{out.gold_needed:.1f} pedidas por los TP (drones incluidos)"
            + (
                " — los TP podrían vender más; el LMD ya cuenta solo el oro disponible"
                if gold_stalled
                else ""
            ),
            (
                f"- **Drones:** +{out.drone_pct:.0f}% de recuperación -> "
                f"{_describe_drones(out.drones, shift.tps, r, ctx)}"
            ),
        ]
        short = [x for x in rows if x["turno"] == name and x["horas_min"] < 12]
        if short:
            lines.append("- **No llegan a 12 h:** " + ", ".join(
                f"{x['instalacion']} ({x['horas_min']} h)" for x in short))  # fmt: skip

    lines += ["", "## Fijos", ""]
    lines.append(f"- **TR (entrenador):** {plan.trainer or '—'}")
    lines.append(f"- **WS:** {plan.workshop or '—'}")
    for i, parts in enumerate(dorm_slots, 1):
        free_slots = max(0, 5 - len(parts))
        lines.append(f"- **DORM{i}:** {' + '.join(parts) or '—'}; {free_slots} plazas para descansar")
    lines.append("- **Activity Room:** cualquiera; solo da confianza, no produce.")

    lines += ["", "## Supuestos", ""]
    lines += [
        (
            f"- Instalaciones a nivel máximo, DORMs a lvl 5 ({s.dorm_levels} niveles), "
            f"Office lvl {s.office_level}, ambiente >4k (+15% RR)."
        ),
        f"- 1 EXP vale {s.exp_weight:g} LMD (con 1, CE-6 y LS-6 dan lo mismo por cordura).",
        (
            "- Pedidos lvl 3: 30/50/20% de 2/3/4 oros, 500 LMD por oro (TP!E45). "
            "Proviso E2 ×1.5517 (TP!J193); Closure: 1200 LMD por 2 oros en 144 min (NEW!F23); "
            "Tequila suma LMD sin gastar oro extra (TP!B25)."
        ),
        (
            "- Drones: uno cada 6 min y 3 min de trabajo BASE cada uno (`laborRecoverTime` y "
            "`tradingReduceTimeUnit`/`manufactReduceTimeUnit`), +50% aditivo con +0% de "
            "recuperación; cada +10% ≈ +5% (PP!B5). No se multiplican por la velocidad del TP "
            "(solo por multiplicadores de pedido) y pueden ir a TP, Gold FAC o EXP FAC."
        ),
        (
            "- Depósito de oro compartido entre Turno A y Turno B"
            + (
                "; mismo reparto de fábricas Gold/EXP en ambos turnos (sin cambiar recetas cada 12 h)."
                if s.fixed_recipes
                else "."
            )
        ),
        "- Rampas (Ceobe, Fang, Kroos, Ines, Spuria): media de las primeras 12 h, como el Excel.",
        "- Greyy Alter: 23% (+1% por cada 10 de capacidad de drones; 235 en EN, PP!B65).",
        "- Dawnstreak = Ch'en Alter 2 (char_1050_chen3), comprobado con los datos del juego.",
        "- Texas solo da productividad con Lappland en el mismo TP (+65%, «Feud» en el juego).",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
