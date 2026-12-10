"""Importa el calendario de conciertos de un evento (Excel tipo 'CALENDARIO BAHÍA SOUND') a shows."""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from pathlib import Path

from openpyxl import load_workbook

from .evento import Show

NO_SON_ARTISTAS = ("POOL PARTY", "FIESTA", "OPENING", "CIERRE", "CLOSING", "RESIDENTE", "TBC", "EVENTO",
                   "BAHIA SOUND DAY", "BAHÍA SOUND DAY", "LA FLAMENCA", "SHOW ")


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper()


def separar_artistas(texto: str) -> list[str]:
    """'BAHÍA SOUND DAY / VIVA SUECIA + SILOÉ + BESMAYA' -> ['VIVA SUECIA', 'SILOÉ', 'BESMAYA']."""
    if not texto:
        return []
    texto = re.sub(r"\d{1,2}[.:]\d{2}h?\s*-\s*\d{1,2}[.:]\d{2}h?", "", texto)
    partes = re.split(r"\s*[+/&]\s*|\s+y\s+", texto.strip())
    res = []
    for p in partes:
        p = p.strip(" -:")
        if ":" in p:  # 'FIESTA PURETA: MALAMANERA' -> 'MALAMANERA'
            p = p.split(":", 1)[1].strip()
        if p and not any(_norm(p).startswith(_norm(x).strip()) for x in NO_SON_ARTISTAS):
            res.append(p)
    return res


def buscar_carpeta(riders: Path | None, dia: dt.date, artista: str) -> str | None:
    """Carpetas tipo 'CONCIERTOS/ESCENARIO PPAL/07-26 EL KANKA'."""
    if not riders or not riders.exists():
        return None
    clave = f"{dia:%m-%d}"
    candidatos = [p for p in riders.iterdir() if p.is_dir() and p.name.startswith(clave)]
    for c in candidatos:
        for sub in c.iterdir():
            if sub.is_dir() and _norm(artista)[:6] in _norm(sub.name):
                return str(sub)
    return str(candidatos[0]) if candidatos else None


def importar_calendario(ruta: Path, carpeta_riders: Path | None = None,
                        escenarios: dict[str, str] | None = None) -> list[Show]:
    """Lee columnas FECHA y una columna por escenario. escenarios = {cabecera: nombre}."""
    ws = load_workbook(ruta, data_only=True).worksheets[0]
    filas = list(ws.iter_rows(values_only=True))
    cab = [str(c or "").strip().upper() for c in filas[0]]
    i_fecha = next(i for i, c in enumerate(cab) if "FECHA" in c)
    escenarios = escenarios or {}
    cols = {}
    for i, c in enumerate(cab):
        if i == i_fecha or c in ("MES", "FORMATO", ""):
            continue
        cols[i] = escenarios.get(c) or ("PRINCIPAL" if "CONCIERTO" in c or "ARTISTA" in c else c.split("-")[-1].strip())
    shows = []
    for f in filas[1:]:
        fecha = f[i_fecha]
        if not isinstance(fecha, (dt.date, dt.datetime)):
            continue
        dia = fecha.date() if isinstance(fecha, dt.datetime) else fecha
        for i, esc in cols.items():
            for art in separar_artistas(str(f[i] or "")):
                shows.append(Show(artista=art.upper(), dia=dia, escenario=esc,
                                  carpeta_riders=buscar_carpeta(carpeta_riders, dia, art) if esc == "PRINCIPAL" else None))
    return shows
