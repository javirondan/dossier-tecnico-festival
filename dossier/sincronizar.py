"""Sincroniza un evento con su Google Calendar (dirección secreta iCal guardada en local, fuera del repo)."""
from __future__ import annotations

import time
from pathlib import Path

import yaml

from .modelos import FichaBanda

ARCHIVO_URL = "calendario-ics.txt"  # en la carpeta del evento; está en .gitignore (la dirección es privada)
_ultima: dict[Path, float] = {}


def url_calendario(ruta_evento: Path) -> str | None:
    p = ruta_evento.parent / ARCHIVO_URL
    if p.exists():
        return p.read_text(encoding="utf-8").strip() or None
    return None


def guardar_url(ruta_evento: Path, url: str) -> None:
    (ruta_evento.parent / ARCHIVO_URL).write_text(url.strip() + "\n", encoding="utf-8")


def sincronizar(ruta_evento: Path, origen: str | None = None) -> dict:
    """Trae los shows del calendario al evento sin pisar lo escrito a mano y crea fichas vacías.
    Devuelve {'calendario': n, 'shows': n, 'fichas_nuevas': [...], 'avisos': [...]}."""
    from .calendario_import import fusionar_shows, importar_ics
    from .cli import cargar_fichas, carpeta_fichas, guardar_ficha, slug

    origen = origen or url_calendario(ruta_evento)
    if not origen:
        raise ValueError("Este evento no tiene calendario enlazado")
    texto = ruta_evento.read_text(encoding="utf-8")
    datos = yaml.safe_load(texto) or {}
    nuevos = importar_ics(origen, datos.get("edicion"))
    shows, avisos = fusionar_shows(datos.get("shows") or [], nuevos)
    if shows != (datos.get("shows") or []):
        datos["shows"] = shows
        cabecera = "".join(l + "\n" for l in texto.splitlines()[:20] if l.startswith("#"))
        ruta_evento.write_text(cabecera + yaml.safe_dump(datos, allow_unicode=True, sort_keys=False, width=200),
                               encoding="utf-8")
    existentes = {slug(k) for k in cargar_fichas(ruta_evento)}
    creadas = []
    for s in shows:
        if slug(s["artista"]) not in existentes:
            guardar_ficha(FichaBanda(artista=s["artista"],
                                     dudas_y_pendientes=["Falta el rider: buscarlo en el correo o en Drive"]),
                          carpeta_fichas(ruta_evento) / f"{slug(s['artista'])}.json")
            existentes.add(slug(s["artista"]))
            creadas.append(s["artista"])
    _ultima[ruta_evento.resolve()] = time.time()
    return {"calendario": len(nuevos), "shows": len(shows), "fichas_nuevas": creadas, "avisos": avisos}


def sincronizar_si_toca(ruta_evento: Path, cada_s: int = 300) -> dict | None:
    """Sincroniza si hay calendario enlazado y han pasado más de cada_s segundos. Sin red no rompe nada."""
    if not url_calendario(ruta_evento) or time.time() - _ultima.get(ruta_evento.resolve(), 0) < cada_s:
        return None
    try:
        return sincronizar(ruta_evento)
    except Exception as e:  # sin conexión, URL caducada...
        _ultima[ruta_evento.resolve()] = time.time()
        return {"error": f"No se pudo leer el calendario: {e}"}
