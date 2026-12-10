"""Escenario Layher en 3D (alámbrico + tarimas como caras), en metros, a partir de medidas por vanos.

Pensado para el escenario de Bahia Sound medido de su plano real: boca y fondo en vanos de 2,07 m,
torres de cubierta a cada lado, alas (torres de PA / pantallas), trasera, rampa y escalera.
Genera un DXF 3D limpio (sólo LINE y 3DFACE, formato 2010) y un PDF con vistas.
Todo es orientativo: la estructura, la cubierta y los lastres los define y valida Layher / un ingeniero.
"""
from __future__ import annotations

import math
from pathlib import Path

import ezdxf
from pydantic import BaseModel

V = 2.07


class Bloque(BaseModel):
    nombre: str
    x0: int          # eje inicial en vanos desde el eje izquierdo del escenario principal (puede ser negativo)
    y0: int          # eje inicial en vanos desde el frente
    nx: int
    ny: int
    alto_m: float    # altura de la estructura (montantes)
    tarima_m: float | None = None  # nivel de tarima, si lleva


class Escenario3D(BaseModel):
    nombre: str = "BAHIA SOUND"
    boca_vanos: int = 8
    fondo_vanos: int = 6
    tarima_m: float = 1.73
    torre_cubierta_vanos: int = 1
    altura_torres_m: float = 13.6
    cercha_inferior_m: float = 13.8
    cumbrera_m: float = 15.8
    alas: list[Bloque] = []
    extras: list[Bloque] = []
    rampa: tuple[float, float, float, float] | None = None  # x, y, ancho, largo (m)
    escalera: tuple[float, float, float] | None = None      # x, y, largo (m)


def bahia_sound() -> Escenario3D:
    """Medidas leídas del plano 'Escenario Bahia Sound' 2026 (DXF) y del dossier técnico."""
    return Escenario3D(
        alas=[Bloque(nombre="ALA SL (PA / PANTALLA)", x0=-3, y0=0, nx=2, ny=2, alto_m=12.0, tarima_m=1.73),
              Bloque(nombre="ALA SR (PA / PANTALLA)", x0=9, y0=0, nx=2, ny=2, alto_m=12.0, tarima_m=1.73)],
        extras=[Bloque(nombre="TRASERA", x0=1, y0=6, nx=6, ny=1, alto_m=1.73, tarima_m=1.73)],
        rampa=(10 * V, 8.31, V, 9.2),
        escalera=(-9.63, 6.22, 3.0),
    )


def _bloques(e: Escenario3D) -> list[Bloque]:
    t = e.torre_cubierta_vanos
    return [
        Bloque(nombre="ESCENARIO", x0=0, y0=0, nx=e.boca_vanos, ny=e.fondo_vanos, alto_m=e.tarima_m, tarima_m=e.tarima_m),
        Bloque(nombre="TORRE CUBIERTA SL", x0=-t, y0=0, nx=t, ny=e.fondo_vanos, alto_m=e.altura_torres_m, tarima_m=e.tarima_m),
        Bloque(nombre="TORRE CUBIERTA SR", x0=e.boca_vanos, y0=0, nx=t, ny=e.fondo_vanos, alto_m=e.altura_torres_m, tarima_m=e.tarima_m),
    ] + e.alas + e.extras


def geometria(e: Escenario3D):
    """Devuelve (lineas, caras, textos) en metros. X=0 en el centro de la boca, Y=0 en el frente."""
    xc = e.boca_vanos * V / 2
    lineas: set = set()
    caras = []

    def L(a, b):
        a = tuple(round(v, 3) for v in a); b = tuple(round(v, 3) for v in b)
        lineas.add((a, b) if a <= b else (b, a))

    for b in _bloques(e):
        xs = [(b.x0 + i) * V - xc for i in range(b.nx + 1)]
        ys = [(b.y0 + j) * V for j in range(b.ny + 1)]
        niveles = sorted({0.2, *[2.0 * k for k in range(1, int(b.alto_m // 2) + 1)], b.alto_m})
        niveles = [n for n in niveles if n <= b.alto_m + 1e-6]
        for x in xs:
            for y in ys:
                L((x, y, 0), (x, y, b.alto_m))
        for z in niveles:
            for x in xs:
                L((x, ys[0], z), (x, ys[-1], z))
            for y in ys:
                L((xs[0], y, z), (xs[-1], y, z))
        # diagonales en las caras exteriores, una de cada dos alturas
        for k, (z0, z1) in enumerate(zip(niveles, niveles[1:])):
            for i in range(b.nx):
                if (i + k) % 2 == 0:
                    L((xs[i], ys[0], z0), (xs[i + 1], ys[0], z1))
                    L((xs[i], ys[-1], z0), (xs[i + 1], ys[-1], z1))
            for j in range(b.ny):
                if (j + k) % 2 == 0:
                    L((xs[0], ys[j], z0), (xs[0], ys[j + 1], z1))
                    L((xs[-1], ys[j], z0), (xs[-1], ys[j + 1], z1))
        if b.tarima_m:
            z = b.tarima_m
            caras.append([(xs[0], ys[0], z), (xs[-1], ys[0], z), (xs[-1], ys[-1], z), (xs[0], ys[-1], z)])
    # cubierta a dos aguas: una cercha por eje de fondo entre torres
    xa, xb = -e.torre_cubierta_vanos * V - xc, (e.boca_vanos + e.torre_cubierta_vanos) * V - xc
    for j in range(e.fondo_vanos + 1):
        y = j * V
        L((xa, y, e.cercha_inferior_m), (xb, y, e.cercha_inferior_m))
        L((xa, y, e.cercha_inferior_m + 1.0), (0, y, e.cumbrera_m))
        L((0, y, e.cumbrera_m), (xb, y, e.cercha_inferior_m + 1.0))
        L((0, y, e.cercha_inferior_m), (0, y, e.cumbrera_m))
        n = 8
        for k in range(1, n):  # celosía
            x = xa + (xb - xa) * k / n
            ztop = e.cercha_inferior_m + 1.0 + (e.cumbrera_m - e.cercha_inferior_m - 1.0) * (1 - abs(x) / (xb - xa) * 2)
            L((x, y, e.cercha_inferior_m), (x, y, ztop))
    for x, z in ((xa, e.cercha_inferior_m + 1.0), (0, e.cumbrera_m), (xb, e.cercha_inferior_m + 1.0)):
        L((x, 0, z), (x, e.fondo_vanos * V, z))
    if e.rampa:
        x, y, a, l = e.rampa
        x -= xc
        caras.append([(x, y, 0.0), (x + a, y, 0.0), (x + a, y + l, e.tarima_m), (x, y + l, e.tarima_m)])
    if e.escalera:
        x, y, l = e.escalera
        x -= xc
        caras.append([(x, y, 0.0), (x + l, y, e.tarima_m), (x + l, y + 1.2, e.tarima_m), (x, y + 1.2, 0.0)])
    textos = [(b.nombre, ((b.x0 + b.nx / 2) * V - xc, (b.y0 + b.ny / 2) * V, (b.tarima_m or b.alto_m) + 0.3)) for b in _bloques(e)]
    return sorted(lineas), caras, textos


def generar_dxf(e: Escenario3D, destino: Path) -> Path:
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    for capa, color in {"LAYHER_ESTRUCTURA": 5, "LAYHER_TARIMAS": 2, "LAYHER_CUBIERTA": 4, "ACCESOS": 1, "TEXTOS": 7}.items():
        doc.layers.add(capa, color=color)
    msp = doc.modelspace()
    lineas, caras, textos = geometria(e)
    for a, b in lineas:
        capa = "LAYHER_CUBIERTA" if min(a[2], b[2]) >= e.cercha_inferior_m - 0.01 else "LAYHER_ESTRUCTURA"
        msp.add_line(a, b, dxfattribs={"layer": capa})
    for c in caras:
        capa = "ACCESOS" if abs(c[0][2] - c[2][2]) > 0.01 else "LAYHER_TARIMAS"
        msp.add_3dface(c, dxfattribs={"layer": capa})
    for t, p in textos:
        msp.add_text(t, height=0.35, dxfattribs={"layer": "TEXTOS"}).set_placement(p)
    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(destino)
    return destino


def resumen(e: Escenario3D) -> list[str]:
    ancho_total = (e.boca_vanos + 2 * e.torre_cubierta_vanos) * V + sum(a.nx * V for a in e.alas)
    return [
        f"Escenario {e.boca_vanos * V:.2f} x {e.fondo_vanos * V:.2f} m, tarima a {e.tarima_m:.2f} m",
        f"Torres de cubierta de {e.torre_cubierta_vanos * V:.2f} m a cada lado, hasta {e.altura_torres_m:.1f} m",
        f"Cubierta a dos aguas: cercha a {e.cercha_inferior_m:.1f} m, cumbrera a {e.cumbrera_m:.1f} m",
        *[f"{a.nombre}: {a.nx * V:.2f} x {a.ny * V:.2f} m, {a.alto_m:.1f} m de alto" for a in e.alas + e.extras],
        f"Ancho total aprox. {ancho_total:.2f} m",
    ]


def generar_pdf(e: Escenario3D, destino: Path, titulo: str, notas: list[str] | None = None) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection

    lineas, caras, textos = geometria(e)
    pts = [p for s in lineas for p in s]
    X = [p[0] for p in pts]; Y = [p[1] for p in pts]; Z = [p[2] for p in pts]
    azul, arena, coral = "#0b4f6c", "#e9c46a", "#ff6f59"

    def vista(ax, elev, azim, nombre, orto=True, zoom=1.15, rotulos=False):
        ax.add_collection3d(Line3DCollection(lineas, colors=azul, linewidths=0.45))
        planas = [c for c in caras if abs(c[0][2] - c[2][2]) < 0.01]
        inclinadas = [c for c in caras if abs(c[0][2] - c[2][2]) >= 0.01]
        ax.add_collection3d(Poly3DCollection(planas, facecolors=arena, edgecolors="#b08a2e", alpha=0.85, linewidths=0.4))
        ax.add_collection3d(Poly3DCollection(inclinadas, facecolors=coral, edgecolors=coral, alpha=0.8))
        ax.set_xlim(min(X), max(X)); ax.set_ylim(min(Y) - 4, max(Y)); ax.set_zlim(0, max(Z))
        ax.set_box_aspect((max(X) - min(X), max(Y) - min(Y) + 4, max(Z)), zoom=zoom)
        ax.view_init(elev=elev, azim=azim)
        if orto:
            ax.set_proj_type("ortho")
        if rotulos:
            for t, p in textos:
                ax.text(*p, t, fontsize=7, color="#14212a")
        ax.set_axis_off()
        ax.text2D(0.02, 0.98, nombre, transform=ax.transAxes, fontsize=12, fontweight="bold", va="top")

    destino.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(destino) as pdf:
        fig = plt.figure(figsize=(16.5, 11.7))
        fig.suptitle(titulo, x=0.03, ha="left", fontsize=18, fontweight="bold", color=azul)
        fig.text(0.03, 0.925, " · ".join(resumen(e)[:3]), fontsize=10)
        vista(fig.add_axes([0.0, 0.03, 1.0, 0.86], projection="3d"), 20, -62, "Vista 3D desde el público", orto=False, zoom=1.25)
        pdf.savefig(fig); plt.close(fig)
        fig = plt.figure(figsize=(16.5, 11.7))
        fig.suptitle(f"{titulo} · planta y alzados", x=0.03, ha="left", fontsize=16, fontweight="bold", color=azul)
        vista(fig.add_axes([0.02, 0.50, 0.46, 0.42], projection="3d"), 90, -90, "Planta (público abajo)", rotulos=True)
        vista(fig.add_axes([0.52, 0.50, 0.46, 0.42], projection="3d"), 0, -90, "Alzado frontal")
        vista(fig.add_axes([0.02, 0.04, 0.46, 0.42], projection="3d"), 0, 0, "Alzado lateral")
        vista(fig.add_axes([0.52, 0.04, 0.46, 0.42], projection="3d"), 28, 120, "Vista trasera (descarga)", orto=False)
        pdf.savefig(fig); plt.close(fig)
        fig = plt.figure(figsize=(11.7, 8.3))
        fig.text(0.06, 0.92, "Medidas", fontsize=16, fontweight="bold", color=azul)
        y = 0.86
        for linea in resumen(e) + [""] + (notas or []) + [
                "Modelo esquemático: montantes cada 2,07 m, horizontales cada 2 m y diagonales alternas.",
                "Estructura, cubierta, lastres y cargas: estimación orientativa, la valida Layher / ingeniero."]:
            fig.text(0.06, y, ("· " + linea) if linea else "", fontsize=11); y -= 0.045
        pdf.savefig(fig); plt.close(fig)
    return destino
