"""Vista 3D en PDF de un escenario LayPLAN, dibujada en alámbrico a partir de la posición de cada pieza.

Los bloques de LayPLAN son sólidos ACIS que no se pueden renderizar fuera de AutoCAD, así que cada
referencia se dibuja con su forma simplificada (montante = línea vertical, horizontal = línea de 2,07 m,
diagonal, tarima = rectángulo...). Sirve para revisar y presentar, no sustituye al plano.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import ezdxf
from ezdxf.math import Matrix44

from .layplan import articulo, contar_piezas, describir


def _segmentos_pieza(art: str, m: Matrix44, u: float):
    """Segmentos 3D (en metros) de una pieza en coordenadas de bloque, transformados por m."""
    L = 2070
    segs = []
    if art.startswith(("2603", "2604")):
        largo = int(art[4:]) * 10
        segs.append(((0, 0, 0), (0, 0, largo)))
    elif art.startswith("4001"):
        segs.append(((0, 0, 0), (0, 0, 170)))
    elif art.startswith("2602"):
        segs.append(((0, 0, 0), (0, 0, 100)))
    elif art.startswith(("2683", "2682")):  # diagonales
        alto = 1500 if art.startswith("2682") else 2000
        segs.append(((0, 0, 0), (L, 0, alto)))
    elif art.startswith("54022"):  # tarima (2,07 en local Y, ~1,035 en local X)
        p = [(0, 0, 0), (1035, 0, 0), (1035, L, 0), (0, L, 0)]
        segs += [(p[i], p[(i + 1) % 4]) for i in range(4)]
    elif art.startswith("3812"):  # plataforma 0,32
        p = [(0, 0, 0), (L, 0, 0), (L, -320, 0), (0, -320, 0)]
        segs += [(p[i], p[(i + 1) % 4]) for i in range(4)]
    elif re.match(r"^\d{4}(207|257|157|073|307)$", art):  # piezas horizontales de vano
        largo = {"207": 2070, "257": 2570, "157": 1570, "073": 730, "307": 3070}[art[4:]]
        segs.append(((0, 0, 0), (largo, 0, 0)))
    else:
        segs.append(((0, 0, 0), (0, 0, 50)))
    return [(tuple(c * u for c in m.transform(a)), tuple(c * u for c in m.transform(b))) for a, b in segs]


def segmentos(doc) -> tuple[list, list]:
    """Devuelve (segmentos de estructura, segmentos de tarima) en metros."""
    u = {4: 0.001, 5: 0.01, 6: 1.0}.get(doc.units, 0.001)
    estructura, tarimas = [], []

    def recorrer(insert, m: Matrix44):
        art = articulo(insert.dxf.name)
        mi = insert.matrix44() @ m
        if art:
            if art.startswith("4001"):
                pass
            # se escala a metros después; la matriz trabaja en unidades de dibujo
            dest = tarimas if art.startswith(("54022", "3812")) else estructura
            dest += _segmentos_pieza(art, mi, u)
            return
        blk = insert.doc.blocks.get(insert.dxf.name) if insert.doc else None
        if blk is None or insert.dxf.name.startswith("*"):
            return
        for e in blk:
            if e.dxftype() == "INSERT":
                recorrer(e, mi)

    for e in doc.modelspace().query("INSERT"):
        recorrer(e, Matrix44())
    return estructura, tarimas


def _recortar(segs, caja):
    (x0, y0), (x1, y1) = caja
    return [s for s in segs if x0 <= s[0][0] <= x1 and y0 <= s[0][1] <= y1]


def generar_pdf(ruta_dxf: Path, destino: Path, titulo: str, notas: list[str] | None = None) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from mpl_toolkits.mplot3d.art3d import Line3DCollection

    doc = ezdxf.readfile(ruta_dxf)
    est, tar = segmentos(doc)
    # caja del escenario = zona de husillos de base, con margen (descarta piezas sueltas lejos del escenario)
    bases = [s[0] for s in est if abs(s[1][2] - s[0][2] - 0.17) < 0.01]
    xs, ys = [p[0] for p in bases], [p[1] for p in bases]
    caja = ((min(xs) - 3, min(ys) - 3), (max(xs) + 3, max(ys) + 3))
    est, tar = _recortar(est, caja), _recortar(tar, caja)
    cx, cy = (min(xs) + max(xs)) / 2, min(ys)
    mover = lambda segs: [tuple((p[0] - cx, p[1] - cy, p[2]) for p in s) for s in segs]  # noqa: E731
    est, tar = mover(est), mover(tar)
    todos = est + tar
    X = [p[0] for s in todos for p in s]; Y = [p[1] for s in todos for p in s]; Z = [p[2] for s in todos for p in s]
    morado, amarillo = "#6b1f7a", "#c99700"

    def vista(ax, elev, azim, nombre, orto=True, zoom=1.0):
        ax.add_collection3d(Line3DCollection(est, colors=morado, linewidths=0.35))
        ax.add_collection3d(Line3DCollection(tar, colors=amarillo, linewidths=0.5))
        ax.set_xlim(min(X), max(X)); ax.set_ylim(min(Y), max(Y)); ax.set_zlim(0, max(Z))
        ax.set_box_aspect((max(X) - min(X), max(Y) - min(Y), max(Z)), zoom=zoom)
        ax.view_init(elev=elev, azim=azim)
        if orto:
            ax.set_proj_type("ortho")
        ax.set_axis_off()
        ax.text2D(0.02, 0.98, nombre, transform=ax.transAxes, fontsize=12, fontweight="bold", va="top")

    destino.parent.mkdir(parents=True, exist_ok=True)
    piezas, _ = contar_piezas(doc)
    ancho, fondo, alto = max(xs) - min(xs), max(ys) - min(ys), max(Z)
    with PdfPages(destino) as pdf:
        fig = plt.figure(figsize=(16.5, 11.7))
        fig.suptitle(titulo, x=0.03, ha="left", fontsize=18, fontweight="bold", color=morado)
        fig.text(0.03, 0.925, f"Huella de estructura {ancho:.2f} x {fondo:.2f} m · altura máx. {alto:.2f} m · "
                 "vista alámbrica generada desde las piezas LayPLAN (morado estructura, amarillo tarimas)", fontsize=10)
        vista(fig.add_axes([0.0, 0.05, 1.0, 0.86], projection="3d"), 22, -58, "Vista 3D", orto=False, zoom=1.2)
        pdf.savefig(fig); plt.close(fig)
        fig = plt.figure(figsize=(16.5, 11.7))
        fig.suptitle(f"{titulo} · planta y alzados", x=0.03, ha="left", fontsize=16, fontweight="bold", color=morado)
        vista(fig.add_axes([0.02, 0.50, 0.46, 0.42], projection="3d"), 90, -90, "Planta (público abajo)", zoom=1.2)
        vista(fig.add_axes([0.52, 0.50, 0.46, 0.42], projection="3d"), 0, -90, "Alzado frontal", zoom=1.2)
        vista(fig.add_axes([0.02, 0.04, 0.46, 0.42], projection="3d"), 0, 0, "Alzado lateral", zoom=1.2)
        vista(fig.add_axes([0.52, 0.04, 0.46, 0.42], projection="3d"), 30, -130, "Vista trasera", zoom=1.2)
        pdf.savefig(fig); plt.close(fig)
        fig = plt.figure(figsize=(11.7, 16.5))
        fig.text(0.06, 0.96, "Despiece Layher orientativo", fontsize=16, fontweight="bold", color=morado)
        filas = [(f"{a[:4]}.{a[4:]}", str(n), describir(a)) for a, n in piezas.most_common()]
        y = 0.93
        for ref, n, d in filas:
            fig.text(0.06, y, ref, fontsize=10, family="monospace"); fig.text(0.2, y, n, fontsize=10, ha="right")
            fig.text(0.24, y, d, fontsize=10); y -= 0.022
        y -= 0.02
        for nota in (notas or []) + ["Estimación orientativa: estructura, cubierta, lastres y cargas los valida Layher / ingeniero."]:
            fig.text(0.06, y, "· " + nota, fontsize=10, wrap=True); y -= 0.03
        pdf.savefig(fig); plt.close(fig)
    return destino
