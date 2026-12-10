"""Actualiza un plano de disposición (implantación) con los datos del evento.

Copia tu DXF y añade capas nuevas con prefijo del año: zonas de aparcamiento con sus vehículos,
cuadro de acometidas eléctricas y una leyenda con la revisión. No borra ni mueve nada de lo tuyo.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from ..calculos import kva_toma
from ..evento import Evento


def _unidad_m(doc) -> float:
    return {4: 0.001, 5: 0.01, 6: 1.0}.get(doc.units, 1.0)


def _zona_util(msp) -> tuple[float, float, float, float]:
    """Caja del dibujo sin elementos sueltos lejanos (percentiles 5-95 de los puntos de inserción)."""
    pts = [e.dxf.insert for e in msp.query("INSERT TEXT MTEXT")]
    if not pts:
        return 0, 0, 100, 100
    xs, ys = sorted(p.x for p in pts), sorted(p.y for p in pts)
    k = lambda v, q: v[min(len(v) - 1, int(len(v) * q))]  # noqa: E731
    return k(xs, 0.05), k(ys, 0.05), xs[-1], k(ys, 0.95)


def actualizar(origen: Path, destino: Path, evento: Evento,
               posiciones: dict[str, tuple[float, float]] | None = None,
               ancla: tuple[float, float] | None = None) -> list[str]:
    """posiciones: {nombre de zona: (x, y)} en coordenadas de tu plano. ancla: dónde poner la leyenda."""
    doc = ezdxf.readfile(origen)
    msp = doc.modelspace()
    m = 1 / _unidad_m(doc)  # unidades de dibujo por metro
    año = evento.edicion
    capas = {f"{año}_APARCAMIENTOS": 3, f"{año}_LEYENDA": 7, f"{año}_ACOMETIDAS": 1}
    for c, color in capas.items():
        if c not in doc.layers:
            doc.layers.add(c, color=color)
    cap_ap, cap_ley, cap_ac = capas
    x0, y0, x1, y1 = _zona_util(msp)
    ax, ay = ancla or (x1 + 25 * m, y1)
    h = 0.8 * m
    avisos = []

    def txt(t, x, y, alto=h, capa=cap_ley):
        msp.add_text(t, height=alto, dxfattribs={"layer": capa}).set_placement((x, y), align=TextEntityAlignment.LEFT)

    vehiculos_zona = Counter((v.zona or "SIN ZONA") for v in evento.vehiculos)
    y = ay
    txt(f"{evento.festival.upper()} {año} · ACTUALIZACIÓN DE IMPLANTACIÓN", ax, y, 1.2 * h)
    y -= 1.6 * h
    txt(f"Rev. generada por la app el {dt.date.today():%d/%m/%Y} · revisar antes de enviar", ax, y, 0.6 * h)
    y -= 2 * h
    txt("ZONAS DE APARCAMIENTO", ax, y, h)
    y -= 1.4 * h
    for z in evento.zonas_aparcamiento:
        n = vehiculos_zona.get(z.nombre, 0)
        plazas = f"{z.plazas} plazas" if z.plazas else "plazas sin confirmar"
        pos = (posiciones or {}).get(z.nombre)
        txt(f"P  {z.nombre}: {n} vehículos registrados · {plazas}" + ("" if pos else " · ubicación por marcar"), ax, y, 0.7 * h)
        y -= 1.1 * h
        if pos:
            msp.add_circle(pos, 2.5 * m, dxfattribs={"layer": cap_ap})
            msp.add_text("P", height=2.5 * m, dxfattribs={"layer": cap_ap}).set_placement(pos, align=TextEntityAlignment.MIDDLE_CENTER)
            txt(f"{z.nombre} ({n})", pos[0] + 3 * m, pos[1], 1.0 * m, cap_ap)
        else:
            avisos.append(f"Zona {z.nombre}: sin coordenadas, sólo aparece en la leyenda")
    if vehiculos_zona.get("SIN ZONA"):
        txt(f"!  {vehiculos_zona['SIN ZONA']} vehículos sin zona asignada", ax, y, 0.7 * h)
        y -= 1.1 * h
    y -= h
    txt("ACOMETIDAS ELÉCTRICAS", ax, y, h, cap_ac)
    y -= 1.4 * h
    total = 0.0
    for a in evento.corrientes_festival:
        kva = (kva_toma(a.tipo) or 0) * a.cantidad
        total += kva
        txt(f"{a.cantidad} x {a.tipo}  {a.proveedor} · {a.uso} · {a.ubicacion or 'ubicación por definir'} (~{kva:.0f} kVA)",
            ax, y, 0.7 * h, cap_ac)
        y -= 1.1 * h
    txt(f"Total orientativo: {total:.0f} kVA (simultaneidad a definir con el electricista)", ax, y, 0.7 * h, cap_ac)
    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(destino)
    return avisos
