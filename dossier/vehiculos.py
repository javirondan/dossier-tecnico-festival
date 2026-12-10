"""Plantilla e importación de vehículos (técnicos locales, proveedores, artistas) desde Excel."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from .evento import Vehiculo

COLUMNAS = ["DÍA (dd/mm/aaaa)", "EMPRESA / ARTISTA", "CATEGORÍA", "CONDUCTOR", "TELÉFONO", "TIPO DE VEHÍCULO",
            "MATRÍCULA", "MATRÍCULA REMOLQUE", "LARGO (m)", "HORA LLEGADA", "HORA SALIDA", "NOTAS"]
TIPOS = "TURISMO, FURGONETA, CAMION, TRAILER, NIGHTLINER, SPLITTER, OTRO"


def crear_plantilla(destino: Path, empresa: str = "", dias: list[dt.date] | None = None) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "VEHICULOS"
    for i, c in enumerate(COLUMNAS, 1):
        cel = ws.cell(1, i, c)
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="1D1D1B")
        ws.column_dimensions[cel.column_letter].width = 18
    for n, d in enumerate(dias or [], 2):
        ws.cell(n, 1, d.strftime("%d/%m/%Y"))
        ws.cell(n, 2, empresa)
        ws.cell(n, 3, "TECNICO_LOCAL")
    ayuda = wb.create_sheet("INSTRUCCIONES")
    ayuda["A1"] = "Una fila por vehículo y día. Si un vehículo viene varios días, repite la fila con cada día."
    ayuda["A2"] = f"Tipo de vehículo: {TIPOS}."
    ayuda["A3"] = "Categoría: TECNICO_LOCAL, PROVEEDOR, ARTISTA o PRODUCCION."
    ayuda["A4"] = "Horas en formato HH:MM. La matrícula es obligatoria para acreditar el vehículo."
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino


def _fecha(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str) and v.strip():
        for f in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                return dt.datetime.strptime(v.strip(), f).date()
            except ValueError:
                pass
    return None


def _hora(v):
    if isinstance(v, dt.datetime):
        return v.time()
    if isinstance(v, dt.time):
        return v
    if isinstance(v, str) and ":" in v:
        h, m = v.strip().split(":")[:2]
        return dt.time(int(h), int(m))
    return None


def importar(ruta: Path) -> list[Vehiculo]:
    ws = load_workbook(ruta, data_only=True).worksheets[0]
    res = []
    for fila in ws.iter_rows(min_row=2, values_only=True):
        fila = list(fila) + [None] * (len(COLUMNAS) - len(fila))
        dia, empresa, cat, cond, tel, tipo, mat, rem, largo, lleg, sal, notas = fila[:12]
        if not empresa or not (tipo or mat):
            continue
        res.append(Vehiculo(artista=str(empresa).strip(), categoria=str(cat or "TECNICO_LOCAL").strip().upper(),
                            conductor=cond, telefono=str(tel) if tel else None,
                            tipo=str(tipo or "OTRO").strip().upper(),
                            matricula=str(mat).strip().upper() if mat else None,
                            remolque_matricula=str(rem).strip().upper() if rem else None,
                            largo_m=float(largo) if largo else None, dia=_fecha(dia), llegada=_hora(lleg),
                            salida=_hora(sal), notas=notas))
    return res
