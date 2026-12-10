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


# --- Google Calendar (.ics o "dirección secreta en formato iCal") ---------------------------------

PREFIJOS_CALENDARIO = ("BS ", "BAHIA SOUND ", "BAHÍA SOUND ")
_HORA = r"(\d{1,2})[:.](\d{2})"


def _leer_ics(origen: str) -> str:
    if origen.startswith(("http://", "https://", "webcal://")):
        import requests

        r = requests.get(origen.replace("webcal://", "https://"), timeout=30)
        r.raise_for_status()
        return r.text
    return Path(origen).read_text(encoding="utf-8")


def _eventos_ics(texto: str) -> list[dict]:
    lineas = []
    for l in texto.splitlines():  # despliega líneas partidas (RFC 5545)
        if l[:1] in (" ", "\t") and lineas:
            lineas[-1] += l[1:]
        else:
            lineas.append(l)
    eventos, ev = [], None
    for l in lineas:
        if l == "BEGIN:VEVENT":
            ev = {}
        elif l == "END:VEVENT" and ev is not None:
            eventos.append(ev)
            ev = None
        elif ev is not None and ":" in l:
            k, v = l.split(":", 1)
            nombre, *params = k.split(";")
            v = v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\;", ";")
            ev[nombre.upper()] = (v, params)
    return eventos


def _fecha_hora(valor: tuple[str, list[str]]) -> tuple[dt.date, dt.time | None]:
    v, params = valor
    if "VALUE=DATE" in params or len(v) == 8:
        return dt.datetime.strptime(v[:8], "%Y%m%d").date(), None
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        from zoneinfo import ZoneInfo

        d = d.replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo("Europe/Madrid")).replace(tzinfo=None)
    return d.date(), d.time()


def _horas_descripcion(desc: str) -> dict:
    """Líneas opcionales en la descripción: 'LLEGADA 10:00', 'PRUEBA 12:00-13:00', 'SHOW 21:20-22:20', 'ESCENARIO BEACH'."""
    res = {}
    t = _norm(desc or "")
    if m := re.search(r"LLEGADA\s*" + _HORA, t):
        res["llegada"] = dt.time(int(m[1]) % 24, int(m[2]))
    for clave in ("PRUEBA", "SHOW"):
        if m := re.search(clave + r"\s*" + _HORA + r"\s*-\s*" + _HORA, t):
            res[f"{clave.lower()}_inicio"] = dt.time(int(m[1]) % 24, int(m[2]))
            res[f"{clave.lower()}_fin"] = dt.time(int(m[3]) % 24, int(m[4]))
    if m := re.search(r"ESCENARIO\s*:?\s*([A-Z0-9 ]+)", t):
        res["escenario"] = m[1].strip()
    return res


def importar_ics(origen: str, anio: int | None = None) -> list[Show]:
    """Shows desde un calendario de Google. Título 'BS ARTISTA + ARTISTA'; evento de día completo o con hora
    (la hora del evento se toma como hora de show). Detalles opcionales en la descripción."""
    shows = []
    for ev in _eventos_ics(_leer_ics(origen)):
        if "DTSTART" not in ev or ev.get("STATUS", ("",))[0].upper() == "CANCELLED":
            continue
        dia, hora = _fecha_hora(ev["DTSTART"])
        if anio and dia.year != anio:
            continue
        titulo = ev.get("SUMMARY", ("",))[0].strip()
        for p in PREFIJOS_CALENDARIO:
            if _norm(titulo).startswith(_norm(p)):
                titulo = titulo[len(p):].strip()
        extra = _horas_descripcion(ev.get("DESCRIPTION", ("",))[0])
        if hora and "show_inicio" not in extra:
            extra["show_inicio"] = hora
            if "DTEND" in ev:
                extra["show_fin"] = _fecha_hora(ev["DTEND"])[1]
        for art in separar_artistas(titulo):
            shows.append(Show(artista=art.upper(), dia=dia, **extra))
    return sorted(shows, key=lambda s: (s.dia, s.show_inicio or dt.time(0)))


def fusionar_shows(actuales: list[dict], nuevos: list[Show]) -> tuple[list[dict], list[str]]:
    """Añade al evento los shows del calendario sin pisar lo que ya está escrito a mano.
    Devuelve los shows fusionados y avisos (shows del evento que ya no están en el calendario)."""
    clave = lambda artista, dia: (_norm(str(artista)), str(dia))
    por_clave = {clave(s["artista"], s["dia"]): s for s in actuales}
    vistos = set()
    for n in nuevos:
        k = clave(n.artista, n.dia)
        vistos.add(k)
        d = n.model_dump(mode="json", exclude_none=True)
        if k in por_clave:
            for campo, valor in d.items():
                por_clave[k].setdefault(campo, valor)
        else:
            por_clave[k] = d
    avisos = [f"{s['artista']} ({s['dia']}) está en el evento pero no en el calendario"
              for k, s in por_clave.items() if k not in vistos]
    return sorted(por_clave.values(), key=lambda s: (str(s["dia"]), str(s.get("show_inicio", "")))), avisos
