# Plan de base de iggykimi (2-4-3)

Generado con `python -m riic iggykimi` a partir de su roster de Krooster (`roster.json`, 293 operadores), `Arknights Base Combo Guide.xlsx` y los datos del juego EN (las habilidades que la guía no lista). No editar a mano: cambia el roster o los supuestos y vuelve a generarlo.

Los dos turnos se eligen a la vez para rotar cada 12 h con depósito de oro compartido; el A es el que más produce. «Horas» es lo que aguanta el operador que antes se queda sin moral (24 de moral, CC lvl 5).

## Resumen diario

- **LMD/día:** 48.274
- **EXP/día:** 33.131
- **Total (LMD + EXP):** 81.406
- **Oro (media 24 h):** 87.0 barras/día fabricadas, 87.0 pedidas por los TP (depósito compartido entre turnos)
- **Fiammetta:** refresca la moral de **Closure** cada 12 h para trabajar en ambos turnos.

## Vista rápida (para poner en el juego)

- **Fábricas:** **2 Oro + 2 EXP fijas** (no cambiar recetas entre turnos).
- **Fijos (no rotan):** TR: Logos · WS: Kal'tsit Alter · DORM1: Entelechia, Conviction, Raidian · DORM2: Durin, Gracebearer, Fiammetta · DORM3: Lumen, Saileach · DORM4: Ambriel, Czerny.
- **Cada 12 h con Fiammetta:** pasa a **Closure** por el dormitorio de Fiammetta para recargar su moral al 100% y vuelve a ponerla en el TP.

**Turno A**
- `CC:` Amiya, Kal'tsit, Togawa Sakiko, Wakaba Mutsumi, Misumi Uika
- `Gold:` (1) Gravel, Kroos, Spot · (2) Bena, Bubble, Totter
- `EXP:` (3) Jessica, Mizuki, Vanilla · (4) Ceobe, Noir Corne, Vermeil
- `TP:` (1) Lappland, Proviso, Texas · (2) Closure, Hoederer, Mantra
- `PP:` Greyy Alter, Blaze Alter, Goldenglow · `RR:` Ch'en Alter 2, Ines · `HR:` Penance
- `Drones:` Gold FAC (41%, +7.3 barras/día) + EXP FAC (59%, +4.203 EXP/día)

**Turno B**
- `CC:` Paprika, Mon3tr, Civilight Eterna, Yahata Umiri, Wiš'adel
- `Gold:` (1) Fang, Haze, Purestream · (2) Almond, Aroma, Popukar
- `EXP:` (3) Crownslayer, Perfumer, Tragodia · (4) Dorothy, Steward, Vigna
- `TP:` (1) Archetto, Closure, Quartz · (2) Mitm, Shamare, Tequila
- `PP:` Greyy, Indigo, Liskarm · `RR:` Saria, Vigil · `HR:` Haruka
- `Drones:` Gold FAC (+16.5 barras/día)

## Turno A

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="shift-a-dark.svg">
  <img alt="Plano de base de iggykimi, Turno A" src="shift-a-light.svg">
</picture>

| Instalación | Operadores | Producto | Productividad | Por día | Horas |
|---|---|---|---|---|---|
| CC | Amiya, Kal'tsit, Togawa Sakiko, Wakaba Mutsumi, Misumi Uika | — | — | — | 30.0 |
| FAC1 | Gravel, Kroos, Spot | Gold | +95.5% | 39 barras | 36.9 |
| FAC2 | Bena, Bubble, Totter | Gold | +76.5% | 35 barras | 36.9 |
| FAC3 | Jessica, Mizuki, Vanilla | EXP | +95.0% | 15.600 EXP | 36.9 |
| FAC4 | Ceobe, Noir Corne, Vermeil | EXP | +90.8% | 15.260 EXP | 36.9 |
| TP1 | Lappland, Proviso, Texas | LMD | +171.6% | 27.876 LMD | 25.3 |
| TP2 | Closure, Hoederer, Mantra | LMD | +122.1% | 22.800 LMD | 36.9 |
| PP1 | Greyy Alter | drones | +28.0% | — | 32.0 |
| PP2 | Blaze Alter | drones | +25.0% | — | 32.0 |
| PP3 | Goldenglow | drones | +25.0% | — | 32.0 |
| RR | Ch'en Alter 2, Ines | pistas | +125.5% | — | 32.0 |
| HR | Penance | contacto | +55.0% | — | 19.2 |

- **LMD/día:** 50.676
- **EXP/día:** 35.063
- **Oro:** 81.7 barras/día fabricadas, 93.8 pedidas por los TP (drones incluidos)
- **Drones:** +78% de recuperación -> Gold FAC (41%, +7.3 barras/día) + EXP FAC (59%, +4.203 EXP/día)

## Turno B

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="shift-b-dark.svg">
  <img alt="Plano de base de iggykimi, Turno B" src="shift-b-light.svg">
</picture>

| Instalación | Operadores | Producto | Productividad | Por día | Horas |
|---|---|---|---|---|---|
| CC | Paprika, Mon3tr, Civilight Eterna, Yahata Umiri, Wiš'adel | — | — | — | 34.3 |
| FAC1 | Fang, Haze, Purestream | Gold | +98.8% | 40 barras | 53.3 |
| FAC2 | Almond, Aroma, Popukar | Gold | +80.0% | 36 barras | 34.3 |
| FAC3 | Crownslayer, Perfumer, Tragodia | EXP | +100.0% | 16.000 EXP | 53.3 |
| FAC4 | Dorothy, Steward, Vigna | EXP | +90.0% | 15.200 EXP | 53.3 |
| TP1 | Archetto, Closure, Quartz | LMD | +126.8% | 23.280 LMD | 53.3 |
| TP2 | Mitm, Shamare, Tequila | LMD | +120.1% | 22.592 LMD | 34.3 |
| PP1 | Greyy | drones | +25.0% | — | 43.6 |
| PP2 | Indigo | drones | +20.0% | — | 43.6 |
| PP3 | Liskarm | drones | +20.0% | — | 43.6 |
| RR | Saria, Vigil | pistas | +120.0% | — | 43.6 |
| HR | Haruka | contacto | +60.0% | — | 43.6 |

- **LMD/día:** 45.872
- **EXP/día:** 31.200
- **Oro:** 92.2 barras/día fabricadas, 80.2 pedidas por los TP (drones incluidos)
- **Drones:** +65% de recuperación -> Gold FAC (+16.5 barras/día)

## Fijos

- **TR (entrenador):** Logos
- **WS:** Kal'tsit Alter
- **DORM1:** Entelechia (+0.30 AoE) + Conviction (+0.70 ST) + Raidian (pasivo base); 2 plazas para descansar
- **DORM2:** Durin (+0.25 AoE) + Gracebearer (+0.70 ST) + Fiammetta (refresca a Closure); 2 plazas para descansar
- **DORM3:** Lumen (+0.25 AoE) + Saileach (+0.70 ST); 3 plazas para descansar
- **DORM4:** Ambriel (+0.20 AoE) + Czerny (+0.65 ST); 3 plazas para descansar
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
