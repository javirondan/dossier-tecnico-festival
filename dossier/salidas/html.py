"""Dossier HTML tematizado con la estética de la edición (imprimible a PDF desde el navegador)."""
from __future__ import annotations

import base64
import datetime as dt
import mimetypes
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .. import calculos
from ..evento import Evento
from ..modelos import FichaBanda
from ..tema import texto_sobre
from .excel import COLUMNAS_TECNICA, fila_tecnica

PLANTILLAS = Path(__file__).resolve().parent.parent / "plantillas"
DIAS = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]


def _rango(a, b):
    return f"{a:%H:%M} - {b:%H:%M}" if a and b else (f"{a:%H:%M}" if a else "")


def _logo(ruta: str | None, base: Path) -> str | None:
    if not ruta:
        return None
    p = Path(ruta)
    p = p if p.is_absolute() else base / p
    if not p.exists():
        return None
    mime = mimetypes.guess_type(p.name)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def generar_html(evento: Evento, fichas: dict[str, FichaBanda], destino: Path, base: Path | None = None) -> Path:
    base = base or destino.parent
    env = Environment(loader=FileSystemLoader(PLANTILLAS), autoescape=select_autoescape())
    horarios = []
    for dia in evento.dias():
        shows = evento.shows_del_dia(dia)
        if shows:
            horarios.append((f"{DIAS[dia.weekday()]} {dia:%d/%m/%Y}", [
                {"artista": s.artista, "escenario": s.escenario,
                 "llegada": f"{s.llegada:%H:%M}" if s.llegada else "",
                 "prueba": _rango(s.prueba_inicio, s.prueba_fin), "show": _rango(s.show_inicio, s.show_fin),
                 "notas": s.notas}
                for s in sorted(shows, key=lambda s: calculos.minutos(s.prueba_inicio or s.show_inicio) or 0)]))
    shows_por_artista = {s.artista: s for s in evento.shows}
    lista = []
    for art, f in fichas.items():
        s = shows_por_artista.get(art)
        lista.append({"ficha": f, "show": s,
                      "show_prueba": _rango(s.prueba_inicio, s.prueba_fin) if s else "",
                      "show_show": _rango(s.show_inicio, s.show_fin) if s else "",
                      "tecnica": list(zip(COLUMNAS_TECNICA, fila_tecnica(f))),
                      "necesidades": calculos.necesidades_vs_dotacion(f, evento)})
    lista.sort(key=lambda x: (x["show"].dia if x["show"] else dt.date.max,
                              calculos.minutos(x["show"].show_inicio) or 0 if x["show"] else 0))
    gastos = calculos.gastos_por_dia(evento)
    convivencia = [(f"{DIAS[d.weekday()]} {d:%d/%m}", calculos.convivencia_dia(evento, fichas, d))
                   for d in evento.dias() if evento.shows_del_dia(d)]
    sfx = [(f"{DIAS[d.weekday()]} {d:%d/%m}", c) for d in evento.dias()
           if (c := calculos.sfx_dia(evento, fichas, d))["filas"]]
    corrientes = []
    for dia in evento.dias():
        lineas = calculos.cuadro_corrientes(evento, fichas, dia)
        if lineas:
            corrientes.append((f"{DIAS[dia.weekday()]} {dia:%d/%m}", lineas, calculos.resumen_corrientes(lineas)))
    html = env.get_template("dossier.html.j2").render(
        ev=evento, t=evento.tema, sobre_p=texto_sobre(evento.tema.color_primario),
        sobre_s=texto_sobre(evento.tema.color_secundario), logo=_logo(evento.tema.logo, base),
        hoy=dt.date.today().strftime("%d/%m/%Y"), horarios=horarios,
        avisos_horario=calculos.revisar_horarios(evento), planes=calculos.plan_tarimas(evento, fichas),
        modulo="{:g}x{:g}".format(*evento.tarima_modulo), cargas=calculos.resumir_cargas(evento),
        gastos=gastos, categorias=sorted({c for d in gastos.values() for c in d}), fichas=lista, corrientes=corrientes, convivencia=convivencia, sfx=sfx, vehiculos=calculos.control_vehiculos(evento, fichas),
        buses=calculos.sleeper_buses(evento, fichas), sugerencias=calculos.sugerencias(evento, fichas),
        columnas_conv=calculos.COLUMNAS_CONVIVENCIA)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html, encoding="utf-8")
    return destino
