"""Línea de comandos: python -m dossier <comando>."""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import yaml

from .evento import cargar_evento
from .modelos import FichaBanda


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def carpeta_fichas(ruta_evento: Path) -> Path:
    return ruta_evento.parent / "fichas"


def cargar_fichas(ruta_evento: Path) -> dict[str, FichaBanda]:
    fichas = {}
    for p in sorted(carpeta_fichas(ruta_evento).glob("*.json")):
        f = FichaBanda.model_validate_json(p.read_text(encoding="utf-8"))
        fichas[f.artista] = f
    return fichas


def guardar_ficha(ficha: FichaBanda, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(ficha.model_dump_json(indent=2), encoding="utf-8")


def cmd_extraer(a):
    from .extractor import extraer_desde_carpeta

    ficha, avisos = extraer_desde_carpeta(Path(a.carpeta), a.artista)
    destino = Path(a.salida) if a.salida else Path("fichas") / f"{slug(ficha.artista)}.json"
    guardar_ficha(ficha, destino)
    for av in avisos:
        print("AVISO:", av)
    print(f"Ficha guardada en {destino}")


def cmd_extraer_evento(a):
    from .extractor import extraer_desde_carpeta

    ruta = Path(a.evento)
    ev = cargar_evento(ruta)
    base = Path(ev.carpeta_base) if ev.carpeta_base else ruta.parent
    contexto = f"Festival {ev.festival} {ev.edicion}" + (f", {ev.recinto}" if ev.recinto else "")
    for show in ev.shows:
        if not show.carpeta_riders:
            print(f"- {show.artista}: sin carpeta de riders, se salta")
            continue
        destino = carpeta_fichas(ruta) / f"{slug(show.artista)}.json"
        if destino.exists() and not a.forzar:
            print(f"- {show.artista}: ya tiene ficha (usa --forzar para rehacerla)")
            continue
        carpeta = Path(show.carpeta_riders)
        carpeta = carpeta if carpeta.is_absolute() else base / carpeta
        print(f"- {show.artista}: leyendo {carpeta} ...", flush=True)
        try:
            ficha, avisos = extraer_desde_carpeta(carpeta, show.artista, contexto)
        except Exception as e:  # seguimos con las demás bandas
            print(f"  ERROR: {e}")
            continue
        ficha.artista = show.artista  # el nombre del evento manda, para cruzar con horarios
        guardar_ficha(ficha, destino)
        for av in avisos:
            print("  AVISO:", av)


def cmd_generar(a):
    from .salidas.excel import generar_excel
    from .salidas.calendario import generar_ics
    from .salidas.html import generar_html

    ruta = Path(a.evento)
    ev = cargar_evento(ruta)
    fichas = cargar_fichas(ruta)
    salida = Path(a.salida) if a.salida else ruta.parent / "salida"
    nombre = f"Dossier {ev.festival} {ev.edicion}"
    x = generar_excel(ev, fichas, salida / f"{nombre}.xlsx")
    h = generar_html(ev, fichas, salida / f"{nombre}.html", base=ruta.parent)
    c = generar_ics(ev, fichas, salida / f"{nombre}.ics")
    print(f"Excel: {x}\nDossier: {h}  (ábrelo en el navegador y usa Imprimir > Guardar como PDF)\n"
          f"Calendario: {c}  (impórtalo en Google Calendar: Configuración > Importar)")


def cmd_tema(a):
    from .tema import tema_desde_imagen

    t = tema_desde_imagen(Path(a.imagen), Path(a.logo) if a.logo else None, a.tipografia)
    print(yaml.safe_dump({"tema": t.model_dump(exclude_none=True)}, allow_unicode=True, sort_keys=False))


def cmd_importar_dotacion(a):
    from .dotacion import corrientes_desde_dotacion, leer_texto, parsear_dotacion

    items = parsear_dotacion(leer_texto(Path(a.archivo)))
    datos = {"dotacion": [i.model_dump() for i in items]}
    if a.proveedor:
        datos["corrientes_festival"] = [c.model_dump(exclude_defaults=True) | {"proveedor": c.proveedor}
                                        for c in corrientes_desde_dotacion(items, a.proveedor)]
    print(yaml.safe_dump(datos, allow_unicode=True, sort_keys=False))


def cmd_plantilla_vehiculos(a):
    from .vehiculos import crear_plantilla

    dias = cargar_evento(Path(a.evento)).dias() if a.evento else []
    print(f"Plantilla: {crear_plantilla(Path(a.salida), a.empresa or '', dias)}")


def cmd_importar_vehiculos(a):
    from .vehiculos import importar

    vs = importar(Path(a.archivo))
    print(yaml.safe_dump({"vehiculos": [v.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
                                        | {"artista": v.artista, "tipo": v.tipo} for v in vs]},
                         allow_unicode=True, sort_keys=False))


def cmd_importar_calendario(a):
    from .calendario_import import importar_calendario

    shows = importar_calendario(Path(a.archivo), Path(a.riders) if a.riders else None)
    print(yaml.safe_dump({"shows": [s.model_dump(mode="json", exclude_none=True) for s in shows]},
                         allow_unicode=True, sort_keys=False))


def cmd_web(a):
    from .web.app import arrancar

    arrancar(Path(a.carpeta), a.puerto, not a.sin_navegador)


def main(argv=None):
    p = argparse.ArgumentParser(prog="dossier", description="Dossier técnico de festival")
    sub = p.add_subparsers(required=True)

    s = sub.add_parser("extraer", help="Lee los riders de una carpeta de banda y crea su ficha")
    s.add_argument("carpeta")
    s.add_argument("--artista")
    s.add_argument("-o", "--salida")
    s.set_defaults(f=cmd_extraer)

    s = sub.add_parser("extraer-evento", help="Crea las fichas de todas las bandas del evento")
    s.add_argument("evento", help="evento.yaml")
    s.add_argument("--forzar", action="store_true")
    s.set_defaults(f=cmd_extraer_evento)

    s = sub.add_parser("generar", help="Genera el Excel y el dossier del evento")
    s.add_argument("evento", help="evento.yaml")
    s.add_argument("-o", "--salida")
    s.set_defaults(f=cmd_generar)

    s = sub.add_parser("tema", help="Saca colores de un cartel o post de la edición")
    s.add_argument("imagen")
    s.add_argument("--logo")
    s.add_argument("--tipografia")
    s.set_defaults(f=cmd_tema)

    s = sub.add_parser("importar-dotacion", help="Convierte el rider del proveedor técnico en dotación (YAML)")
    s.add_argument("archivo")
    s.add_argument("--proveedor", help="Nombre de la empresa, para sacar también sus tomas eléctricas")
    s.set_defaults(f=cmd_importar_dotacion)

    s = sub.add_parser("plantilla-vehiculos", help="Excel para que una empresa rellene sus vehículos")
    s.add_argument("salida")
    s.add_argument("--empresa")
    s.add_argument("--evento", help="evento.yaml para precargar los días")
    s.set_defaults(f=cmd_plantilla_vehiculos)

    s = sub.add_parser("importar-vehiculos", help="Lee la plantilla rellena y la pasa a YAML para el evento")
    s.add_argument("archivo")
    s.set_defaults(f=cmd_importar_vehiculos)

    s = sub.add_parser("importar-calendario", help="Pasa el calendario de conciertos (Excel) a shows del evento")
    s.add_argument("archivo")
    s.add_argument("--riders", help="Carpeta con subcarpetas 'MM-DD ARTISTA' para enlazar riders")
    s.set_defaults(f=cmd_importar_calendario)

    s = sub.add_parser("web", help="Abre la interfaz web en el navegador")
    s.add_argument("carpeta", nargs="?", default=".", help="Carpeta donde están (o se crean) los eventos")
    s.add_argument("--puerto", type=int, default=8765)
    s.add_argument("--sin-navegador", action="store_true")
    s.set_defaults(f=cmd_web)

    args = p.parse_args(argv)
    args.f(args)


if __name__ == "__main__":
    sys.exit(main())
