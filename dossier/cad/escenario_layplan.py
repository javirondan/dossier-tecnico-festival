"""Escenario Layher montado con piezas LayPLAN reales (bloques con sólidos 3D) a partir de un Escenario3D.

Toma las piezas de un DXF de LayPLAN que ya tenga Javi (p. ej. el escenario de San Antonio) y monta
otro escenario con las mismas reglas que usa ese dibujo:
- husillo 4001.060 + collarín 2602.000 + montantes 2603.200 (2 m) y remate 2604.xxx sin espiga;
- largueros 2601.207 cada 2 m en las dos direcciones y diagonales 2683.207 en las caras exteriores;
- vigas 5400.050 y tarimas de escenario 5402.209 (2,07 x 1,035) al nivel de tarima;
- cabezas de cubierta (2656.000, 5915.000, 2673.207) en lo alto de las torres;
- la rampa y la escalera del dibujo origen, giradas y llevadas a su sitio.
La cubierta Cassette no está en la biblioteca: se dibuja en líneas en su capa.
Unidades: mm. Todo orientativo: validar con Layher / ingeniero.
"""
from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import ezdxf
from ezdxf.math import Matrix44

from .escenario3d import Escenario3D, V, _bloques, geometria

VM = round(V * 1000)          # 2070 mm
Z_BASE_TARIMA = 1600          # nivel de tarima del dibujo origen (San Antonio)
REMATES = {500: "2604050_LCD_2", 1000: "2604100_LCD_2", 1500: "2604150_LCD_2", 2000: "2604200_LCD_2"}


class Montador:
    def __init__(self, origen: Path):
        self.doc = ezdxf.readfile(origen)
        self.msp = self.doc.modelspace()
        for e in list(self.msp):
            self.msp.delete_entity(e)
        self.doc.header["$INSUNITS"] = 4
        for capa, color in {"LAYHER_ESCENARIO": 5, "LAYHER_CUBIERTA_CASSETTE": 4, "TEXTOS": 7}.items():
            if capa not in self.doc.layers:
                self.doc.layers.add(capa, color=color)
        self.cuenta: Counter = Counter()

    def pieza(self, nombre: str, x: float, y: float, z: float, rot: float = 0, m0: Matrix44 | None = None):
        if nombre not in self.doc.blocks:
            return
        e = self.msp.add_blockref(nombre, (0, 0, 0), dxfattribs={"layer": "LAYHER_ESCENARIO"})
        m = (m0 or Matrix44()) @ Matrix44.z_rotate(math.radians(rot)) @ Matrix44.translate(x, y, z)
        e.transform(m)
        self.cuenta[nombre.split("_")[0]] += 1

    def conjunto(self, nombre: str, desde: tuple[float, float], hacia: tuple[float, float, float], rot: float):
        """Coloca un bloque-conjunto (rampa, escalera) cuyo contenido está en coordenadas absolutas."""
        if nombre not in self.doc.blocks:
            return
        b = self.doc.blocks.get(nombre)
        bp = b.block.dxf.base_point
        m = (Matrix44.translate(bp.x - desde[0], bp.y - desde[1], 0) @ Matrix44.z_rotate(math.radians(rot))
             @ Matrix44.translate(*hacia))
        e = self.msp.add_blockref(nombre, (0, 0, 0), dxfattribs={"layer": "LAYHER_ESCENARIO"})
        e.transform(m)
        for s in b.query("INSERT"):
            self.cuenta[s.dxf.name.split("_")[0]] += 1


def montar(e: Escenario3D, origen: Path, destino: Path) -> tuple[Path, Counter]:
    mo = Montador(origen)
    P = mo.pieza
    xc = e.boca_vanos * V / 2
    dz = round(e.tarima_m * 1000) - Z_BASE_TARIMA          # se absorbe con los husillos
    bloques = _bloques(e)

    # nudos: altura máxima y si llevan tarima
    alto: dict[tuple[int, int], float] = {}
    for b in bloques:
        for i in range(b.nx + 1):
            for j in range(b.ny + 1):
                k = (b.x0 + i, b.y0 + j)
                alto[k] = max(alto.get(k, 0), b.alto_m)
    X = lambda i: round((i * V - xc) * 1000)
    Y = lambda j: round(j * V * 1000)

    for (i, j), h in alto.items():
        x, y = X(i), Y(j)
        P("4001060_LCD_21", x, y, 0)
        P("2602000_LCD_21", x, y, 6 + dz)
        z, resto = 171 + dz, round(h * 1000) - 171 - dz
        if resto <= 2000:  # sólo tarima
            P(REMATES[min(REMATES, key=lambda r: abs(r - max(resto, 500)))], x, y, z)
            continue
        while resto > 2000 + 250:
            P("2603200g_LCD_21", x, y, z); z += 2000; resto -= 2000
        P(REMATES[min(REMATES, key=lambda r: abs(r - resto))], x, y, z)

    def niveles(h: float) -> list[int]:
        return [62 + dz + 2000 * k for k in range(int((h * 1000 - 62 - dz) // 2000) + 1)]

    # largueros en x (rot 0) e y (rot 270, desde el nudo de atrás), y diagonales en caras exteriores
    hechos = set()
    for b in bloques:
        for i in range(b.nx + 1):
            for j in range(b.ny + 1):
                a = (b.x0 + i, b.y0 + j)
                for d, rot in (((1, 0), 0), ((0, -1), 270)):
                    c = (a[0] + d[0], a[1] + d[1])
                    if c not in alto or (a, c) in hechos:
                        continue
                    hechos.add((a, c))
                    h = min(alto[a], alto[c])
                    for k, z in enumerate(niveles(h)):
                        P("2601207_LCD_21", X(a[0]), Y(a[1]), z + (0 if rot == 0 else 9), rot)
        # diagonales: frente/fondo (rot 0) y laterales (rot 270)
        for k, z in enumerate(niveles(b.alto_m)[:-1] if b.alto_m > 2.2 else niveles(b.alto_m)):
            for i in range(b.nx):
                if (i + k) % 2 == 0:
                    for jj in (b.y0, b.y0 + b.ny):
                        P("2683207_LCD_21", X(b.x0 + i), Y(jj), z + 9, 0)
            for j in range(b.ny):
                if (j + k) % 2 == 0:
                    for ii in (b.x0, b.x0 + b.nx):
                        P("2683207_LCD_21", X(ii), Y(b.y0 + j + 1), z + 9, 270)

    # tarimas de escenario: vigas 5400.050 en los nudos y dos tableros 5402.209 por vano
    zt = 1571 + dz
    vanos = set()
    for b in bloques:
        if b.tarima_m:
            for i in range(b.nx):
                for j in range(b.ny):
                    vanos.add((b.x0 + i, b.y0 + j))
    nudos_t = {(i + di, j + dj) for i, j in vanos for di in (0, 1) for dj in (0, 1)}
    for i, j in nudos_t:
        P("5400050_LCD_21", X(i), Y(j), zt, 90)
    for i, j in vanos:
        P("5402209g_LCD_21", X(i), Y(j + 1), zt, 270)
        P("5402209g_LCD_21", X(i), Y(j + 1) - 1035, zt, 270)

    # cabezas de cubierta en lo alto de las torres (como en San Antonio)
    t = e.torre_cubierta_vanos
    for x0 in (-t, e.boca_vanos):
        xm = round(((x0 + t / 2) * V - xc) * 1000)
        htop = max(alto[(x0, 0)], alto[(x0 + t, 0)])
        ztop = 171 + dz + 2000 * int((htop * 1000 - 171 - dz - 250) // 2000)
        ztop = round(htop * 1000)
        for j in range(e.fondo_vanos + 1):
            P("2673207_LCD_21", X(x0), Y(j), ztop - 100, 0)
            P("2656000_LCD_21", xm, Y(j), ztop - 75, 180)
            P("5915000g_LCD_2", xm, Y(j), ztop, 0)

    # cubierta Cassette (líneas, en mm)
    lineas, _, _ = geometria(e)
    for a, b in lineas:
        if min(a[2], b[2]) >= e.cercha_inferior_m - 0.01:
            mo.msp.add_line([v * 1000 for v in a], [v * 1000 for v in b], dxfattribs={"layer": "LAYHER_CUBIERTA_CASSETTE"})

    # rampa y escalera del dibujo origen
    if e.rampa:
        x, y, a, l = e.rampa
        # en el origen la rampa sube hacia +x y su cabeza está en (11165, 79688): la giramos para que suba hacia +y
        mo.conjunto("rampa", (11165, 79688), ((x - xc + a / 2) * 1000, (y + l) * 1000, dz), 90)
    if e.escalera:
        x, y, l = e.escalera
        # en el origen la escalera sube hacia -x con la cabeza en (32597, 79688): la giramos 180°
        mo.conjunto("escalera", (32597, 79688), ((x - xc + l) * 1000, (y + 0.6) * 1000, dz), 180)

    for b in bloques:
        mo.msp.add_text(b.nombre, height=300, dxfattribs={"layer": "TEXTOS"}).set_placement(
            (((b.x0 + b.nx / 2) * V - xc) * 1000, (b.y0 + b.ny / 2) * V * 1000, (b.tarima_m or b.alto_m) * 1000 + 300))
    mo.doc.audit()
    destino.parent.mkdir(parents=True, exist_ok=True)
    mo.doc.saveas(destino)
    return destino, mo.cuenta
