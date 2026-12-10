"""Plano esquemático de escenario Layher en DXF (AutoCAD / Vectorworks) y lista de material orientativa.

Medidas de catálogo Layher Allround / Event (montantes Ø48,3 mm con rosetas cada 0,50 m; vanos de
2,07 y 2,57 m; tarimas Event 2,07 x 1,04 y 2,07 x 0,86). Es un ESQUEMA de trabajo: la lista de material
definitiva, la estabilidad, el lastre y el cálculo estructural los da el montador / Layher / el ingeniero.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Optional

import ezdxf
from ezdxf.enums import TextEntityAlignment
from pydantic import BaseModel, Field

from ..modelos import Tarima

# Módulos Event: vano (x = ancho escenario, y = fondo), tarima y nº de tarimas por vano
MODULOS = {
    "EV104": {"vano": (2.07, 2.07), "tarima": (2.07, 1.04), "por_vano": 2, "carga": "7,5 kN/m²"},
    "EV86": {"vano": (2.07, 2.57), "tarima": (2.07, 0.86), "por_vano": 3, "carga": "5,0 kN/m² (7,5 con refuerzo)"},
    "EV100": {"vano": (2.00, 2.00), "tarima": (2.00, 1.00), "por_vano": 2, "carga": "7,5 kN/m²"},
}
LARGOS_MONTANTE = [4.0, 3.0, 2.0, 1.5, 1.0, 0.5]  # m (con espiga)
ESPESOR_TARIMA = 0.18                           # travesaño Event + tarima, aprox.
HUSILLO_MIN, HUSILLO_MAX = 0.10, 0.40           # recorrido útil del husillo de base


class Ala(BaseModel):
    lado: Literal["IZQUIERDA", "DERECHA", "TRASERA"]
    vanos_ancho: int = Field(2, description="Vanos de la plataforma de PA/monitores")
    vanos_fondo: int = Field(2)
    altura_m: Optional[float] = Field(None, description="Si no se indica, la del escenario")
    uso: str = "PA / MONITORES"


class Escalera(BaseModel):
    lado: Literal["IZQUIERDA", "DERECHA", "TRASERA"] = "IZQUIERDA"
    posicion: Literal["FRONTAL", "CENTRO", "TRASERA"] = "TRASERA"


class SetColocado(BaseModel):
    """Set de tarimas de banda colocado sobre el escenario (coordenadas desde el centro del borde frontal)."""
    artista: str
    tarima: Tarima
    x_m: float
    y_m: float
    rotado: bool = False


class EscenarioLayher(BaseModel):
    nombre: str = "ESCENARIO"
    ancho_m: float = 12.0
    fondo_m: float = 10.0
    altura_m: float = 1.40
    modulo: Literal["EV104", "EV86", "EV100"] = "EV104"
    alas: list[Ala] = []
    escaleras: list[Escalera] = [Escalera()]
    barandilla_frontal: bool = False
    cubierta: bool = True
    altura_libre_cubierta_m: float = 8.0
    angulo_cubierta: float = 11.0
    tipo_cubierta: Literal["KEDER", "CASSETTE"] = "KEDER"
    rampa: bool = False
    sets: list[SetColocado] = []


@dataclass
class Plataforma:
    nombre: str
    x0: float
    y0: float
    nx: int
    ny: int
    vx: float
    vy: float
    altura: float

    @property
    def ancho(self) -> float:
        return self.nx * self.vx

    @property
    def fondo(self) -> float:
        return self.ny * self.vy

    def nodos(self):
        return [(self.x0 + i * self.vx, self.y0 + j * self.vy) for i in range(self.nx + 1) for j in range(self.ny + 1)]


@dataclass
class Material:
    piezas: Counter = field(default_factory=Counter)
    notas: list[str] = field(default_factory=list)

    def add(self, nombre: str, n: int = 1):
        self.piezas[nombre] += n


# ---------------------------------------------------------------- geometría

def plataformas(e: EscenarioLayher) -> list[Plataforma]:
    vx, vy = MODULOS[e.modulo]["vano"]
    nx, ny = math.ceil(round(e.ancho_m / vx, 3)), math.ceil(round(e.fondo_m / vy, 3))
    principal = Plataforma(e.nombre, -nx * vx / 2, 0.0, nx, ny, vx, vy, e.altura_m)
    res = [principal]
    for a in e.alas:
        alt = a.altura_m or e.altura_m
        if a.lado == "IZQUIERDA":
            p = Plataforma(f"ALA IZQ ({a.uso})", principal.x0 - a.vanos_ancho * vx, 0.0, a.vanos_ancho, a.vanos_fondo, vx, vy, alt)
        elif a.lado == "DERECHA":
            p = Plataforma(f"ALA DCHA ({a.uso})", principal.x0 + principal.ancho, 0.0, a.vanos_ancho, a.vanos_fondo, vx, vy, alt)
        else:
            p = Plataforma(f"TRASERA ({a.uso})", -a.vanos_ancho * vx / 2, principal.fondo, a.vanos_ancho, a.vanos_fondo, vx, vy, alt)
        res.append(p)
    return res


def combinacion_montantes(alto_necesario: float) -> list[float]:
    """Montantes que suman la altura hasta el travesaño de la tarima, dejando el resto al husillo."""
    objetivo = alto_necesario - HUSILLO_MIN
    if objetivo <= 0:
        return []
    mejor: list[float] = []
    resto = objetivo
    for l in LARGOS_MONTANTE:
        while resto - l >= -1e-6:
            mejor.append(l)
            resto -= l
    # si el husillo no llega, se añade el montante más corto que cubra el hueco
    if resto > HUSILLO_MAX - HUSILLO_MIN:
        mejor.append(min(l for l in LARGOS_MONTANTE if l >= resto))
    return mejor


def material(e: EscenarioLayher) -> Material:
    m = Material()
    mod = MODULOS[e.modulo]
    vx, vy = mod["vano"]
    for p in plataformas(e):
        nodos = (p.nx + 1) * (p.ny + 1)
        alto_estructura = max(p.altura - ESPESOR_TARIMA, 0)
        m.add("Husillo de base con placa (60 cm)", nodos)
        m.add("Collarín de base", nodos)
        for l in combinacion_montantes(alto_estructura):
            m.add(f"Montante Allround {l:g} m", nodos)
        niveles = 1 + (1 if alto_estructura > 1.0 else 0) + max(0, math.floor((alto_estructura - 1.0) / 2.0))
        h_x = p.nx * (p.ny + 1)
        h_y = p.ny * (p.nx + 1)
        m.add(f"Horizontal (O-ledger) {vx:g} m", h_x * niveles)
        m.add(f"Horizontal (O-ledger) {vy:g} m", h_y * (niveles - 1))
        m.add(f"Travesaño Event {vy:g} m (apoyo de tarimas)", h_y)
        m.add(f"Tarima Event {mod['tarima'][0]:g} x {mod['tarima'][1]:g} m", p.nx * p.ny * mod["por_vano"])
        m.add("Grapa antilevantamiento de tarima", p.nx * p.ny * mod["por_vano"] * 2)
        # diagonales: un vano de cada dos en el perímetro, por cada tramo vertical de 2 m
        tramos = max(1, math.ceil(alto_estructura / 2.0))
        m.add(f"Diagonal vertical vano {vx:g} m", 2 * math.ceil(p.nx / 2) * tramos)
        m.add(f"Diagonal vertical vano {vy:g} m", 2 * math.ceil(p.ny / 2) * tramos)
        if p.altura > 0.5:
            lados = 2 * p.ny + p.nx + (p.nx if e.barandilla_frontal else 0)
            m.add(f"Barandilla Event (1,00 m) {vx:g}/{vy:g} m", lados)
            m.add("Poste de barandilla", lados + 2)
    for esc in e.escaleras:
        tramos = math.ceil(e.altura_m / 0.85)
        m.add("Escalera U-750 (5 peldaños, 0,85 m)", tramos)
        m.add("Barandilla de escalera 750", tramos * 2)
    if e.cubierta:
        m.notas.append(f"Cubierta {e.tipo_cubierta.capitalize()} (torres, cerchas, base universal y lastres) no incluida: la define Layher "
                       f"o el montador según luz ({e.ancho_m:g} m), carga de rigging y viento del recinto.")
    m.notas.append(f"Carga admisible de tarima en {e.modulo}: {mod['carga']} (catálogo Layher Event).")
    m.notas.append("Lista orientativa para pedir presupuesto. La definitiva la da el montador (LayPLAN).")
    return m


# ---------------------------------------------------------------- bloques

def crear_bloques(doc, modulo: str):
    """Crea los bloques Layher si el dibujo no los tiene ya (p. ej. importados de tus DXF)."""
    mod = MODULOS[modulo]
    tx, ty = mod["tarima"]
    if "LAYHER_MONTANTE" not in doc.blocks:
        b = doc.blocks.new("LAYHER_MONTANTE")
        b.add_circle((0, 0), 0.02415, dxfattribs={"layer": "0"})
        b.add_circle((0, 0), 0.06, dxfattribs={"layer": "0"})       # roseta
    nombre_t = f"LAYHER_TARIMA_{int(tx*100)}x{int(ty*100)}"
    if nombre_t not in doc.blocks:
        b = doc.blocks.new(nombre_t)
        b.add_lwpolyline([(0, 0), (tx, 0), (tx, ty), (0, ty)], close=True)
        for k in range(1, 6):  # lamas
            b.add_line((0, ty * k / 6), (tx, ty * k / 6), dxfattribs={"color": 8})
    if "LAYHER_TARIMA_BANDA_2x1" not in doc.blocks:
        b = doc.blocks.new("LAYHER_TARIMA_BANDA_2x1")
        b.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)
        b.add_line((0, 0), (2, 1), dxfattribs={"color": 8})
    if "LAYHER_ESCALERA_750" not in doc.blocks:
        b = doc.blocks.new("LAYHER_ESCALERA_750")
        b.add_lwpolyline([(0, 0), (1.0, 0), (1.0, 1.57), (0, 1.57)], close=True)
        for k in range(1, 5):
            b.add_line((0, 1.57 * k / 5), (1.0, 1.57 * k / 5))
    if "LAYHER_LASTRE_1250" not in doc.blocks:
        b = doc.blocks.new("LAYHER_LASTRE_1250")
        b.add_lwpolyline([(0, 0), (2.13, 0), (2.13, 1.20), (0, 1.20)], close=True)
        b.add_line((0, 0), (2.13, 1.20))
        b.add_line((0, 1.20), (2.13, 0))
    return nombre_t


def importar_bloques(doc, origen: Path, mapa: dict[str, str]) -> list[str]:
    """Trae bloques de un DXF tuyo y los usa en lugar de los generados. mapa = {LAYHER_MONTANTE: 'tu bloque'}."""
    from ezdxf.addons import Importer

    fuente = ezdxf.readfile(origen)
    imp = Importer(fuente, doc)
    disponibles = [n for n in mapa.values() if n in fuente.blocks]
    imp.import_blocks(disponibles)
    imp.finalize()
    usados = []
    for nuestro, suyo in mapa.items():
        if suyo in doc.blocks and nuestro not in doc.blocks:
            b = doc.blocks.new(nuestro)
            b.add_blockref(suyo, (0, 0))
            usados.append(f"{nuestro} ← {suyo}")
    return usados


# ---------------------------------------------------------------- dibujo

CAPAS = {"LAYHER_MONTANTES": 1, "LAYHER_HORIZONTALES": 8, "LAYHER_TARIMAS": 9, "LAYHER_DIAGONALES": 30,
         "LAYHER_BARANDILLAS": 3, "LAYHER_ESCALERAS": 4, "LAYHER_CUBIERTA": 5, "TARIMAS_BANDA": 6,
         "TEXTOS": 7, "COTAS": 2}


def _texto(msp, texto, pos, alto=0.2, capa="TEXTOS", alin=TextEntityAlignment.MIDDLE_CENTER):
    msp.add_text(texto, height=alto, dxfattribs={"layer": capa}).set_placement(pos, align=alin)


def _cota(msp, p1, p2, distancia):
    """Cota dibujada con líneas y texto (sin entidad DIMENSION, para máxima compatibilidad con AutoCAD/Vectorworks)."""
    at = {"layer": "COTAS"}
    if p1[1] == p2[1]:
        y = p1[1] + distancia
        a, b = (p1[0], y), (p2[0], y)
        msp.add_line(p1, a, dxfattribs=at)
        msp.add_line(p2, b, dxfattribs=at)
        medio, rot = ((a[0] + b[0]) / 2, y + 0.15), 0
    else:
        x = p1[0] + distancia
        a, b = (x, p1[1]), (x, p2[1])
        msp.add_line(p1, a, dxfattribs=at)
        msp.add_line(p2, b, dxfattribs=at)
        medio, rot = (x - 0.15, (a[1] + b[1]) / 2), 90
    msp.add_line(a, b, dxfattribs=at)
    for q in (a, b):
        msp.add_line((q[0] - 0.1, q[1] - 0.1), (q[0] + 0.1, q[1] + 0.1), dxfattribs=at)
    largo = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
    msp.add_text(f"{largo:.2f}", height=0.25, rotation=rot, dxfattribs=at).set_placement(
        medio, align=TextEntityAlignment.BOTTOM_CENTER)


def dibujar_planta(msp, e: EscenarioLayher, nombre_tarima: str):
    mod = MODULOS[e.modulo]
    tx, ty = mod["tarima"]
    for p in plataformas(e):
        for (x, y) in p.nodos():
            msp.add_blockref("LAYHER_MONTANTE", (x, y), dxfattribs={"layer": "LAYHER_MONTANTES"})
        for i in range(p.nx + 1):
            msp.add_line((p.x0 + i * p.vx, p.y0), (p.x0 + i * p.vx, p.y0 + p.fondo), dxfattribs={"layer": "LAYHER_HORIZONTALES"})
        for j in range(p.ny + 1):
            msp.add_line((p.x0, p.y0 + j * p.vy), (p.x0 + p.ancho, p.y0 + j * p.vy), dxfattribs={"layer": "LAYHER_HORIZONTALES"})
        # tarimas: largo 2,07 en X, apiladas en Y dentro de cada vano
        for i in range(p.nx):
            for j in range(p.ny):
                for k in range(mod["por_vano"]):
                    msp.add_blockref(nombre_tarima, (p.x0 + i * p.vx, p.y0 + j * p.vy + k * ty),
                                     dxfattribs={"layer": "LAYHER_TARIMAS"})
        _texto(msp, f"{p.nombre}  {p.ancho:.2f} x {p.fondo:.2f} m  h={p.altura:.2f} m",
               (p.x0 + p.ancho / 2, p.y0 - 0.6), 0.25)
    pr = plataformas(e)[0]
    _cota(msp, (pr.x0, pr.y0), (pr.x0 + pr.ancho, pr.y0), -1.4)
    _cota(msp, (pr.x0 + pr.ancho, pr.y0), (pr.x0 + pr.ancho, pr.y0 + pr.fondo), 1.2)
    # escaleras
    for esc in e.escaleras:
        y = {"FRONTAL": 0.2, "CENTRO": pr.fondo / 2 - 0.5, "TRASERA": pr.fondo - 1.2}[esc.posicion]
        planta_alas = {a.lado for a in e.alas}
        if esc.lado == "IZQUIERDA":
            x = (pr.x0 - (next(a.vanos_ancho for a in e.alas if a.lado == "IZQUIERDA") * pr.vx) if "IZQUIERDA" in planta_alas else pr.x0) - 1.6
            msp.add_blockref("LAYHER_ESCALERA_750", (x, y), dxfattribs={"layer": "LAYHER_ESCALERAS", "rotation": -90})
        elif esc.lado == "DERECHA":
            x = (pr.x0 + pr.ancho + (next(a.vanos_ancho for a in e.alas if a.lado == "DERECHA") * pr.vx) if "DERECHA" in planta_alas else pr.x0 + pr.ancho) + 1.6
            msp.add_blockref("LAYHER_ESCALERA_750", (x, y + 1.0), dxfattribs={"layer": "LAYHER_ESCALERAS", "rotation": 90})
        else:
            msp.add_blockref("LAYHER_ESCALERA_750", (-0.5, pr.fondo), dxfattribs={"layer": "LAYHER_ESCALERAS"})
    # rampa de carga (esquemática) en el lateral derecho, al fondo
    if e.rampa:
        largo = round(e.altura_m / 0.20, 1)  # pendiente ~20 %, como la rampa de tu plano de San Antonio
        x_borde = pr.x0 + pr.ancho
        y0 = pr.fondo - 2.07
        msp.add_lwpolyline([(x_borde, y0), (x_borde + largo, y0), (x_borde + largo, y0 + 2.07), (x_borde, y0 + 2.07)],
                           close=True, dxfattribs={"layer": "LAYHER_ESCALERAS"})
        msp.add_line((x_borde, y0 + 1.035), (x_borde + largo, y0 + 1.035), dxfattribs={"layer": "LAYHER_ESCALERAS"})
        _texto(msp, f"RAMPA {largo:g} m (~20 %)", (x_borde + largo / 2, y0 + 1.4), 0.2, "LAYHER_ESCALERAS")
    # sets de banda
    for s in e.sets:
        t = s.tarima
        w, d = (t.fondo_m, t.ancho_m) if s.rotado else (t.ancho_m, t.fondo_m)
        x0, y0 = s.x_m - w / 2, s.y_m - d / 2
        msp.add_lwpolyline([(x0, y0), (x0 + w, y0), (x0 + w, y0 + d), (x0, y0 + d)], close=True,
                           dxfattribs={"layer": "TARIMAS_BANDA", "lineweight": 50})
        # divisiones de tarimas 2x1
        paso_x, paso_y = (2.0, 1.0) if w >= d else (1.0, 2.0)
        x = x0 + paso_x
        while x < x0 + w - 1e-6:
            msp.add_line((x, y0), (x, y0 + d), dxfattribs={"layer": "TARIMAS_BANDA"})
            x += paso_x
        y = y0 + paso_y
        while y < y0 + d - 1e-6:
            msp.add_line((x0, y), (x0 + w, y), dxfattribs={"layer": "TARIMAS_BANDA"})
            y += paso_y
        alto = f"{t.alto_cm:g} cm" if t.alto_cm else "h?"
        _texto(msp, f"{t.uso.upper()}", (s.x_m, s.y_m + 0.15), 0.18, "TARIMAS_BANDA")
        _texto(msp, f"{w:g}x{d:g} · {alto}", (s.x_m, s.y_m - 0.15), 0.14, "TARIMAS_BANDA")
    _texto(msp, "FRENTE / PÚBLICO", (0, -2.4), 0.3)


def dibujar_alzado(msp, e: EscenarioLayher, origen_y: float):
    """Alzado frontal esquemático: montantes, horizontales, diagonales, tarima y cubierta."""
    pr = plataformas(e)[0]
    for p in plataformas(e):
        if p.nombre.startswith("TRASERA"):
            continue
        base = origen_y
        alto = p.altura - ESPESOR_TARIMA
        for i in range(p.nx + 1):
            x = p.x0 + i * p.vx
            msp.add_line((x, base), (x, base + alto), dxfattribs={"layer": "LAYHER_MONTANTES"})
            r = 0.5
            while r < alto:
                msp.add_circle((x, base + r), 0.04, dxfattribs={"layer": "LAYHER_MONTANTES"})
                r += 0.5
        niveles = [0.2] + ([1.0 + 2.0 * k for k in range(int((alto - 1.0) // 2.0) + 1)] if alto > 1.0 else [])
        for h in niveles + [alto]:
            msp.add_line((p.x0, base + h), (p.x0 + p.ancho, base + h), dxfattribs={"layer": "LAYHER_HORIZONTALES"})
        for i in range(0, p.nx, 2):
            x = p.x0 + i * p.vx
            msp.add_line((x, base + 0.2), (x + p.vx, base + alto), dxfattribs={"layer": "LAYHER_DIAGONALES"})
        msp.add_lwpolyline([(p.x0, base + alto), (p.x0 + p.ancho, base + alto), (p.x0 + p.ancho, base + p.altura),
                            (p.x0, base + p.altura)], close=True, dxfattribs={"layer": "LAYHER_TARIMAS"})
        if p.altura > 0.5:
            sup = base + p.altura
            msp.add_line((p.x0, sup + 1.0), (p.x0 + p.ancho, sup + 1.0), dxfattribs={"layer": "LAYHER_BARANDILLAS", "linetype": "DASHED"})
    msp.add_line((pr.x0 - 12, origen_y), (pr.x0 + pr.ancho + 12, origen_y), dxfattribs={"layer": "TEXTOS"})
    if e.cubierta:
        top = origen_y + e.altura_m + e.altura_libre_cubierta_m
        x0, x1 = pr.x0 - pr.vx, pr.x0 + pr.ancho + pr.vx
        for x in (x0, pr.x0, pr.x0 + pr.ancho, x1):  # torres de cubierta esquemáticas
            msp.add_line((x, origen_y), (x, top), dxfattribs={"layer": "LAYHER_CUBIERTA"})
        cumbre = top + (x1 - x0) / 2 * math.tan(math.radians(e.angulo_cubierta))
        msp.add_lwpolyline([(x0, top), (0, cumbre), (x1, top)], dxfattribs={"layer": "LAYHER_CUBIERTA"})
        msp.add_line((x0, top - 0.8), (x1, top - 0.8), dxfattribs={"layer": "LAYHER_CUBIERTA"})
        _texto(msp, f"CUBIERTA {e.tipo_cubierta} ESQUEMÁTICA · libre {e.altura_libre_cubierta_m:g} m · {e.angulo_cubierta:g}°",
               (0, cumbre + 0.6), 0.3, "LAYHER_CUBIERTA")
    _cota(msp, (pr.x0 + pr.ancho, origen_y), (pr.x0 + pr.ancho, origen_y + e.altura_m), 1.0)
    _texto(msp, "ALZADO FRONTAL (esquema)", (0, origen_y - 1.2), 0.35)


def generar_dxf(e: EscenarioLayher, destino: Path, bloques_dxf: Path | None = None,
                mapa_bloques: dict[str, str] | None = None) -> tuple[Path, Material, list[str]]:
    doc = ezdxf.new("R2010")
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[0.75, 0.5, -0.25], description="Discontinua __ __ __")
    doc.units = ezdxf.units.M
    for capa, color in CAPAS.items():
        if capa not in doc.layers:
            doc.layers.add(capa, color=color)
    usados = importar_bloques(doc, bloques_dxf, mapa_bloques or {}) if bloques_dxf else []
    nombre_tarima = crear_bloques(doc, e.modulo)
    msp = doc.modelspace()
    dibujar_planta(msp, e, nombre_tarima)
    pr = plataformas(e)[0]
    dibujar_alzado(msp, e, pr.fondo + 6)
    mat = material(e)
    # cajetín con material
    x, y = max(p.x0 + p.ancho for p in plataformas(e)) + (e.altura_m / 0.20 if e.rampa else 0) + 6, pr.fondo + 2
    _texto(msp, f"{e.nombre} · LAYHER {e.modulo} · MATERIAL ORIENTATIVO", (x, y), 0.3, alin=TextEntityAlignment.LEFT)
    for k, (pieza, n) in enumerate(sorted(mat.piezas.items())):
        _texto(msp, f"{n:>4}  {pieza}", (x, y - 0.5 - k * 0.35), 0.22, alin=TextEntityAlignment.LEFT)
    for k, nota in enumerate(mat.notas):
        _texto(msp, nota, (x, y - 1.0 - (len(mat.piezas) + k) * 0.35), 0.18, alin=TextEntityAlignment.LEFT)
    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(destino)
    return destino, mat, usados


def colocar_sets(tarimas: list[Tarima], artista: str, e: EscenarioLayher) -> list[SetColocado]:
    """Reparto automático: batería centrada al fondo, el resto a los lados en la línea de fondo."""
    pr = plataformas(e)[0]
    fondo_linea = pr.fondo - 2.5
    res, izq, dcha = [], -1.5, 1.5
    orden = sorted(tarimas, key=lambda t: 0 if "bater" in t.uso.lower() or "drum" in t.uso.lower() else 1)
    for t in orden:
        for _ in range(t.cantidad):
            if not res:
                res.append(SetColocado(artista=artista, tarima=t, x_m=0, y_m=fondo_linea))
                izq, dcha = -t.ancho_m / 2 - 0.5, t.ancho_m / 2 + 0.5
            elif len(res) % 2:
                res.append(SetColocado(artista=artista, tarima=t, x_m=izq - t.ancho_m / 2, y_m=fondo_linea))
                izq -= t.ancho_m + 0.5
            else:
                res.append(SetColocado(artista=artista, tarima=t, x_m=dcha + t.ancho_m / 2, y_m=fondo_linea))
                dcha += t.ancho_m + 0.5
    return res
