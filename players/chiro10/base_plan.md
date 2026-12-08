# Plan de base de chiro10 (2-4-3)

Generado con `python -m riic chiro10` a partir de su roster de Krooster (`roster.json`, 272 operadores), `Arknights Base Combo Guide.xlsx` y los datos del juego EN (las habilidades que la guía no lista). No editar a mano: cambia el roster o los supuestos y vuelve a generarlo.

Los dos turnos se eligen a la vez para rotar cada 12 h con depósito de oro compartido; el A es el que más produce. «Horas» es lo que aguanta el operador que antes se queda sin moral (24 de moral, CC lvl 5).

## Resumen diario

- **LMD/día:** 46.900
- **EXP/día:** 29.284
- **Total (LMD + EXP):** 76.184
- **Oro (media 24 h):** 88.1 barras/día fabricadas, 88.1 pedidas por los TP (depósito compartido entre turnos)

## Vista rápida (para poner en el juego)

- **Fábricas:** **2 Oro + 2 EXP fijas** (no cambiar recetas entre turnos).
- **Fijos (no rotan):** TR: Logos · WS: Wanqing · DORM1: Lumen, Conviction, Vigil · DORM2: Ambriel, Gracebearer · DORM3: Durin, Saileach · DORM4: Entelechia, Czerny.

**Turno A**
- `CC:` Paprika, Mon3tr, Civilight Eterna, Yahata Umiri, Wiš'adel
- `Gold:` (1) Aroma, Bryophyta, Haze · (2) Almond, Thorns Alter, Totter
- `EXP:` (3) Silence, Tragodia, Vanilla · (4) Figurino, Kroos, Snow Hunter
- `TP:` (1) Lappland, Proviso, Texas · (2) Bellone, Catapult, Closure
- `PP:` Lucilla, Pudding, Spuria · `RR:` Angelina, Saria · `HR:` Haruka
- `Drones:` Gold FAC (80%, +12.7 barras/día) + EXP FAC (20%, +1.268 EXP/día)

**Turno B**
- `CC:` Amiya, Kal'tsit, Togawa Sakiko, Wakaba Mutsumi, Misumi Uika
- `Gold:` (1) Eunectes, Purestream, Weedy · (2) Beanstalk, Chestnut, Minimalist
- `EXP:` (3) FEater, Jessica, Perfumer · (4) Fang, Popukar, Vigna
- `TP:` (1) Mitm, Shamare, Tequila · (2) Gummy, Mousse, Yato
- `PP:` Greyy Alter, Blaze Alter, Greyy · `RR:` Ch'en Alter 2, Ines · `HR:` Penance
- `Drones:` Gold FAC (+17.8 barras/día)

## Turno A

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="shift-a-dark.svg">
  <img alt="Plano de base de chiro10, Turno A" src="shift-a-light.svg">
</picture>

| Instalación | Operadores | Producto | Productividad | Por día | Horas |
|---|---|---|---|---|---|
| CC | Paprika, Mon3tr, Civilight Eterna, Yahata Umiri, Wiš'adel | — | — | — | 34.3 |
| FAC1 | Aroma, Bryophyta, Haze | Gold | +90.0% | 38 barras | 34.3 |
| FAC2 | Almond, Thorns Alter, Totter | Gold | +87.5% | 38 barras | 34.3 |
| FAC3 | Silence, Tragodia, Vanilla | EXP | +80.0% | 14.400 EXP | 53.3 |
| FAC4 | Figurino, Kroos, Snow Hunter | EXP | +67.5% | 13.400 EXP | 34.3 |
| TP1 | Lappland, Proviso, Texas | LMD | +171.6% | 27.876 LMD | 32.0 |
| TP2 | Bellone, Catapult, Closure | LMD | +122.1% | 22.800 LMD | 53.3 |
| PP1 | Lucilla | drones | +20.0% | — | 43.6 |
| PP2 | Pudding | drones | +20.0% | — | 43.6 |
| PP3 | Spuria | drones | +18.8% | — | 96.0 |
| RR | Angelina, Saria | pistas | +113.0% | — | 43.6 |
| HR | Haruka | contacto | +60.0% | — | 43.6 |

- **LMD/día:** 50.676
- **EXP/día:** 29.068
- **Oro:** 88.2 barras/día fabricadas, 93.8 pedidas por los TP (drones incluidos)
- **Drones:** +59% de recuperación -> Gold FAC (80%, +12.7 barras/día) + EXP FAC (20%, +1.268 EXP/día)

## Turno B

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="shift-b-dark.svg">
  <img alt="Plano de base de chiro10, Turno B" src="shift-b-light.svg">
</picture>

| Instalación | Operadores | Producto | Productividad | Por día | Horas |
|---|---|---|---|---|---|
| CC | Amiya, Kal'tsit, Togawa Sakiko, Wakaba Mutsumi, Misumi Uika | — | — | — | 30.0 |
| FAC1 | Eunectes, Purestream, Weedy | Gold | +93.0% | 39 barras | 36.9 |
| FAC2 | Beanstalk, Chestnut, Minimalist | Gold | +58.0% | 32 barras | 36.9 |
| FAC3 | FEater, Jessica, Perfumer | EXP | +85.0% | 14.800 EXP | 36.9 |
| FAC4 | Fang, Popukar, Vigna | EXP | +83.8% | 14.700 EXP | 26.7 |
| TP1 | Mitm, Shamare, Tequila | LMD | +120.1% | 22.592 LMD | 26.7 |
| TP2 | Gummy, Mousse, Yato | LMD | +100.0% | 20.531 LMD | 36.9 |
| PP1 | Greyy Alter | drones | +28.0% | — | 32.0 |
| PP2 | Blaze Alter | drones | +25.0% | — | 32.0 |
| PP3 | Greyy | drones | +25.0% | — | 32.0 |
| RR | Ch'en Alter 2, Ines | pistas | +125.5% | — | 32.0 |
| HR | Penance | contacto | +55.0% | — | 19.2 |

- **LMD/día:** 43.123
- **EXP/día:** 29.500
- **Oro:** 88.0 barras/día fabricadas, 82.5 pedidas por los TP (drones incluidos)
- **Drones:** +78% de recuperación -> Gold FAC (+17.8 barras/día)

## Fijos

- **TR (entrenador):** Logos
- **WS:** Wanqing
- **DORM1:** Lumen (+0.30 AoE) + Conviction (+0.70 ST) + Vigil (pasivo base); 2 plazas para descansar
- **DORM2:** Ambriel (+0.20 AoE) + Gracebearer (+0.70 ST); 3 plazas para descansar
- **DORM3:** Durin (+0.20 AoE) + Saileach (+0.70 ST); 3 plazas para descansar
- **DORM4:** Entelechia (+0.20 AoE) + Czerny (+0.65 ST); 3 plazas para descansar
- **Activity Room:** cualquiera; solo da confianza, no produce.

## Supuestos

- Instalaciones a nivel máximo, DORMs a lvl 5 (20 niveles), Office lvl 3, ambiente >4k (+15% RR).
- 1 EXP vale 1 LMD (con 1, CE-6 y LS-6 dan lo mismo por cordura).
- Pedidos lvl 3: 30/50/20% de 2/3/4 oros, 500 LMD por oro (TP!E45). Proviso E2 ×1.5517 (TP!J193); Closure: 1200 LMD por 2 oros en 144 min (NEW!F23); Tequila suma LMD sin gastar oro extra (TP!B25).
- Drones: uno cada 6 min y 3 min de trabajo BASE cada uno (`laborRecoverTime` y `tradingReduceTimeUnit`/`manufactReduceTimeUnit`), +50% aditivo con +0% de recuperación; cada +10% ≈ +5% (PP!B5). No se multiplican por la velocidad del TP (solo por multiplicadores de pedido) y pueden ir a TP, Gold FAC o EXP FAC.
- Depósito de oro compartido entre Turno A y Turno B; mismo reparto de fábricas Gold/EXP en ambos turnos (sin cambiar recetas cada 12 h).
- Rampas (Ceobe, Fang, Kroos, Ines, Spuria): media de las primeras 12 h, como el Excel.
- Greyy Alter: 23% (+1% por cada 10 de capacidad de drones; 235 en EN, PP!B65).
- Dawnstreak = Ch'en Alter 2 (char_1050_chen3), comprobado con los datos del juego.
- Texas solo da productividad con Lappland en el mismo TP (+65%, «Feud» en el juego).
