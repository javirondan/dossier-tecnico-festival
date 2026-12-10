"""Calendario .ics del evento (Google Calendar, Apple Calendar, Outlook)."""
from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

from .. import calculos
from ..evento import Evento
from ..modelos import FichaBanda


def _momento(dia: dt.date, t: dt.time) -> dt.datetime:
    d = dia + dt.timedelta(days=1) if t < calculos.CORTE_NOCHE else dia
    return dt.datetime.combine(d, t)


def _fmt(x: dt.datetime) -> str:
    return x.strftime("%Y%m%dT%H%M%S")


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\n", "\\n")


def _evento_ics(uid: str, ini: dt.datetime, fin: dt.datetime, titulo: str, desc: str, lugar: str) -> list[str]:
    return ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_fmt(dt.datetime.now(dt.timezone.utc))}Z",
            f"DTSTART;TZID=Europe/Madrid:{_fmt(ini)}", f"DTEND;TZID=Europe/Madrid:{_fmt(fin)}",
            f"SUMMARY:{_esc(titulo)}", f"DESCRIPTION:{_esc(desc)}", f"LOCATION:{_esc(lugar)}", "END:VEVENT"]


def generar_ics(evento: Evento, fichas: dict[str, FichaBanda], destino: Path) -> Path:
    """Un evento por prueba, show, llegada y turno de carga. El UID es estable: al reimportar se actualiza."""
    lugar = ", ".join(x for x in (evento.recinto, evento.ciudad) if x)
    base = f"{evento.festival}-{evento.edicion}"
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//dossier-tecnico-festival//ES", "CALSCALE:GREGORIAN",
              f"X-WR-CALNAME:{_esc(f'{evento.festival} {evento.edicion}')}", "X-WR-TIMEZONE:Europe/Madrid"]

    def uid(*partes):
        return hashlib.sha1("|".join([base, *map(str, partes)]).encode()).hexdigest() + "@dossier"

    for s in evento.shows:
        f = fichas.get(s.artista)
        resumen = []
        if f:
            tp = f.tecnicos_propios
            resumen.append("Consolas: FOH " + (f.sonido.mesa_foh.proveedor if f.sonido.mesa_foh else "?")
                           + " / MON " + (f.sonido.mesa_monitores.proveedor if f.sonido.mesa_monitores else "?"))
            if f.tarimas:
                resumen.append("Tarimas: " + ", ".join(f"{t.uso} {calculos.texto_tarima(t)}" for t in f.tarimas))
            if f.sfx:
                resumen.append("SFX: " + ", ".join(f"{e.cantidad} {e.descripcion}" for e in f.sfx))
            if tp.notas:
                resumen.append(tp.notas)
        desc = "\n".join([f"Escenario: {s.escenario}", *resumen, s.notas or ""])
        if s.llegada:
            ini = _momento(s.dia, s.llegada)
            lineas += _evento_ics(uid(s.artista, "llegada"), ini, ini + dt.timedelta(minutes=30),
                                  f"LLEGADA {s.artista}", desc, lugar)
        if s.prueba_inicio:
            ini = _momento(s.dia, s.prueba_inicio)
            fin = _momento(s.dia, s.prueba_fin) if s.prueba_fin else ini + dt.timedelta(hours=1)
            lineas += _evento_ics(uid(s.artista, "prueba"), ini, fin, f"PRUEBA {s.artista} · {s.escenario}", desc, lugar)
        if s.show_inicio:
            ini = _momento(s.dia, s.show_inicio)
            fin = _momento(s.dia, s.show_fin) if s.show_fin else ini + dt.timedelta(hours=1, minutes=30)
            lineas += _evento_ics(uid(s.artista, "show"), ini, fin, f"SHOW {s.artista} · {s.escenario}", desc, lugar)
    for c in evento.cargas:
        for i, t in enumerate(c.tramos):
            ini, fin = _momento(c.dia, t.entrada), _momento(c.dia, t.salida)
            if fin <= ini:
                fin += dt.timedelta(days=1)
            lineas += _evento_ics(uid("carga", c.dia, c.concepto, i), ini, fin,
                                  f"CARGAS {c.concepto} ({c.personas} pers.)", "", lugar)
    lineas.append("END:VCALENDAR")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text("\r\n".join(lineas) + "\r\n", encoding="utf-8")
    return destino
