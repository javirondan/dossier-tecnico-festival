"""Genera el dossier de la temporada y un dossier por día (cada día es un evento distinto)."""
from __future__ import annotations

from pathlib import Path

from ..evento import Evento, evento_del_dia, nombre_dia
from ..modelos import FichaBanda
from .calendario import generar_ics
from .excel import generar_excel
from .html import generar_html


def generar_todo(ev: Evento, fichas: dict[str, FichaBanda], salida: Path, base: Path) -> list[Path]:
    nombre = f"Dossier {ev.festival} {ev.edicion}"
    hechos = [generar_excel(ev, fichas, salida / f"{nombre}.xlsx"),
              generar_html(ev, fichas, salida / f"{nombre}.html", base=base),
              generar_ics(ev, fichas, salida / f"{nombre}.ics")]
    for dia in sorted({s.dia for s in ev.shows}):
        ed = evento_del_dia(ev, dia)
        fd = {k: f for k, f in fichas.items() if k in {s.artista for s in ed.shows}}
        carpeta = salida / "por dia" / nombre_dia(ev, dia)
        titulo = f"{ev.festival} {nombre_dia(ev, dia)}"
        hechos.append(generar_excel(ed, fd, carpeta / f"{titulo}.xlsx"))
        hechos.append(generar_html(ed, fd, carpeta / f"{titulo}.html", base=base))
    return [Path(h) for h in hechos if h]
