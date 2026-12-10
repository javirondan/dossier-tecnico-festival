"""Trabajo con planos 3D de LayPLAN CAD (bloques Layher "1234567_LCD_xx").

- analizar(): mide la rejilla del escenario y saca el despiece por referencia Layher.
- estirar(): añade vanos a un escenario existente copiando la estructura de los vanos centrales
  (así un escenario de San Antonio sirve de base para Bahia Sound, con tus mismos bloques).
- biblioteca(): copia tus bloques Layher a un DXF limpio para reutilizarlos.

Todo es orientativo: la estructura resultante la tiene que revisar y calcular Layher / el montador.
"""
from __future__ import annotations

import bisect
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf import bbox

PATRON_LCD = re.compile(r"^(\d{7})(g?)_LCD", re.I)

# Descripciones de referencias que conozco con seguridad. El resto sale como "ref. Layher" para que
# la completes (puedes ampliar este diccionario o pasar un YAML con articulos=).
ARTICULOS = {
    "2602000": "Allround collarín de base",
    "4001060": "Husillo de base 60 cm",
    "3812207": "Plataforma de acero 0,32 x 2,07 m",
}


def describir(art: str, extra: dict[str, str] | None = None) -> str:
    if extra and art in extra:
        return extra[art]
    if art in ARTICULOS:
        return ARTICULOS[art]
    if art.startswith("2603"):
        return f"Allround montante con espiga {int(art[4:]) / 100:.2f} m"
    if art.startswith("2604"):
        return f"Allround montante sin espiga {int(art[4:]) / 100:.2f} m"
    return "ref. Layher (completar descripción)"


def articulo(nombre_bloque: str) -> str | None:
    m = PATRON_LCD.match(nombre_bloque)
    return m.group(1) if m else None


@dataclass
class Rejilla:
    xs: list[float]
    ys: list[float]
    unidad_m: float  # metros por unidad de dibujo

    @property
    def vano(self) -> float:
        difs = Counter(round(b - a) for a, b in zip(self.xs, self.xs[1:]))
        return float(difs.most_common(1)[0][0])


@dataclass
class Analisis:
    rejilla: Rejilla
    piezas: Counter = field(default_factory=Counter)
    otros_bloques: Counter = field(default_factory=Counter)
    altura_tarima_m: float | None = None
    altura_max_m: float | None = None

    def resumen(self) -> str:
        r = self.rejilla
        u = r.unidad_m
        lineas = [
            f"Rejilla: {len(r.xs)} ejes en X, {len(r.ys)} en Y, vano {r.vano * u:.2f} m",
            f"Huella total: {(r.xs[-1] - r.xs[0]) * u:.2f} x {(r.ys[-1] - r.ys[0]) * u:.2f} m",
        ]
        if self.altura_tarima_m:
            lineas.append(f"Nivel de tarima aprox.: {self.altura_tarima_m:.2f} m")
        if self.altura_max_m:
            lineas.append(f"Altura máxima de estructura: {self.altura_max_m:.2f} m")
        return "\n".join(lineas)


def _unidad_m(doc) -> float:
    return {4: 0.001, 5: 0.01, 6: 1.0}.get(doc.units, 0.001)


def _rejilla(msp, u: float) -> Rejilla:
    """Ejes = posiciones de husillos/collarines de base (o de montantes si no hay)."""
    pts = [e.dxf.insert for e in msp.query("INSERT") if (articulo(e.dxf.name) or "").startswith(("4001", "2602"))]
    if not pts:
        pts = [e.dxf.insert for e in msp.query("INSERT") if (articulo(e.dxf.name) or "").startswith(("2603", "2604"))]
    tol = 0.02 / u

    def ejes(vals):
        res = []
        for v in sorted(vals):
            if not res or v - res[-1] > tol:
                res.append(v)
        return [round(v) if u < 1 else round(v, 3) for v in res]

    return Rejilla(ejes(p.x for p in pts), ejes(p.y for p in pts), u)


def contar_piezas(doc, articulos_extra=None) -> tuple[Counter, Counter]:
    """Cuenta piezas Layher del espacio modelo, entrando en los bloques contenedores (rampa, escalera...)."""
    piezas, otros = Counter(), Counter()

    def recorrer(entidades, mult=1):
        for e in entidades:
            if e.dxftype() != "INSERT":
                continue
            art = articulo(e.dxf.name)
            if art:
                piezas[art] += mult
            elif e.dxf.name in doc.blocks and not e.dxf.name.startswith("*"):
                otros[e.dxf.name] += mult
                recorrer(doc.blocks[e.dxf.name], mult)

    recorrer(doc.modelspace())
    return piezas, otros


def analizar(ruta: Path) -> Analisis:
    doc = ezdxf.readfile(ruta)
    msp = doc.modelspace()
    u = _unidad_m(doc)
    a = Analisis(_rejilla(msp, u))
    a.piezas, a.otros_bloques = contar_piezas(doc)
    zs_tarima = [e.dxf.insert.z for e in msp.query("INSERT") if (articulo(e.dxf.name) or "").startswith("54")]
    if zs_tarima:
        a.altura_tarima_m = Counter(round(z) for z in zs_tarima).most_common(1)[0][0] * u
    zs = [e.dxf.insert.z for e in msp.query("INSERT") if articulo(e.dxf.name)]
    if zs:
        a.altura_max_m = max(zs) * u
    return a


# ---------------------------------------------------------------- estirar

def _anclaje(v: float, ejes: list[float], tol: float) -> int:
    """Índice del eje en el que 'empieza' la pieza (el mayor eje <= v + tol)."""
    return max(0, bisect.bisect_right(ejes, v + tol) - 1)


def _x_ref(e) -> tuple[float, float] | None:
    if e.dxftype() == "INSERT":
        p = e.dxf.insert
        return p.x, p.y
    try:
        b = bbox.extents([e])
    except Exception:  # noqa: BLE001
        return None
    if not b.has_data:
        return None
    return b.extmin.x, b.extmin.y


def estirar(origen: Path, destino: Path, vanos_x: int = 0, vanos_y: int = 0,
            eje_x: int | None = None, eje_y: int | None = None) -> tuple[Analisis, list[str]]:
    """Añade vanos al escenario repitiendo el vano que empieza en el eje indicado (por defecto el central).

    vanos_x: vanos nuevos de ancho (boca). vanos_y: vanos nuevos de fondo.
    eje_x / eje_y: índice del eje cuya fila de piezas se repite (ver analizar().rejilla).
    """
    doc = ezdxf.readfile(origen)
    msp = doc.modelspace()
    u = _unidad_m(doc)
    rej = _rejilla(msp, u)
    vano = rej.vano
    tol = 0.02 / u
    avisos: list[str] = []

    def paso(ejes, n, eje, coord):
        if not n:
            return
        if eje is None:
            eje = len(ejes) // 2
        corte = ejes[eje]
        nuevos = []
        movidas = sinmover = 0
        for e in list(msp):
            ref = _x_ref(e)
            if ref is None:
                sinmover += 1
                continue
            v = ref[0] if coord == "x" else ref[1]
            i = _anclaje(v, ejes, tol)
            d = (n * vano, 0, 0) if coord == "x" else (0, n * vano, 0)
            if v + tol >= corte and i > eje:
                try:
                    e.translate(*d)
                    movidas += 1
                except Exception:  # noqa: BLE001
                    sinmover += 1
            elif i == eje and v + tol >= corte:
                for k in range(1, n + 1):
                    try:
                        c = e.copy()
                        c.translate(*((k * vano, 0, 0) if coord == "x" else (0, k * vano, 0)))
                        nuevos.append(c)
                    except Exception:  # noqa: BLE001
                        sinmover += 1
        for c in nuevos:
            msp.add_entity(c)
        if sinmover:
            avisos.append(f"{sinmover} entidades sin posición conocida (sólidos 3D sueltos) se han dejado donde estaban en {coord.upper()}")
        avisos.append(f"Estirado {n} vano(s) en {coord.upper()} repitiendo el eje {eje} ({corte * u:.2f} m): "
                      f"{len(nuevos)} piezas nuevas, {movidas} desplazadas")

    paso(rej.xs, vanos_x, eje_x, "x")
    paso(rej.ys, vanos_y, eje_y, "y")
    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(destino)
    avisos.append("Revisa cubierta, arriostramiento y lastres: al aumentar la luz cambia el cálculo (Layher / ingeniero).")
    return analizar(destino), avisos


# ---------------------------------------------------------------- biblioteca

def biblioteca(origen: Path, destino: Path, extra: list[str] | None = None) -> list[str]:
    """Copia los bloques Layher (y los que indiques en extra) a un DXF limpio, uno junto a otro."""
    from ezdxf.addons import Importer

    fuente = ezdxf.readfile(origen)
    nombres = [b.name for b in fuente.blocks if articulo(b.name) or b.name in (extra or [])]
    doc = ezdxf.new(fuente.dxfversion)
    doc.units = fuente.units
    imp = Importer(fuente, doc)
    imp.import_blocks(nombres)
    imp.finalize()
    msp = doc.modelspace()
    paso = 3000 if _unidad_m(fuente) < 1 else 3.0
    for i, n in enumerate(sorted(nombres)):
        x, y = (i % 10) * paso, -(i // 10) * paso
        msp.add_blockref(n, (x, y))
        art = articulo(n)
        msp.add_text(f"{n}  {describir(art) if art else ''}", height=paso / 30).set_placement((x, y - paso / 6))
    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(destino)
    return nombres
