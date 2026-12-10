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


def cmd_sincronizar_calendario(a):
    from .calendario_import import fusionar_shows, importar_ics

    ruta = Path(a.evento)
    texto = ruta.read_text(encoding="utf-8")
    datos = yaml.safe_load(texto) or {}
    nuevos = importar_ics(a.calendario, datos.get("edicion"))
    shows, avisos = fusionar_shows(datos.get("shows") or [], nuevos)
    datos["shows"] = shows
    cabecera = "".join(l + "\n" for l in texto.splitlines()[:20] if l.startswith("#"))
    ruta.write_text(cabecera + yaml.safe_dump(datos, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    print(f"{len(nuevos)} shows en el calendario; {len(shows)} en el evento")
    existentes = {slug(k) for k in cargar_fichas(ruta)}
    for s in shows:
        if slug(s["artista"]) in existentes:
            continue
        ficha = FichaBanda(artista=s["artista"], dudas_y_pendientes=["Falta el rider: buscarlo en el correo o en Drive"])
        guardar_ficha(ficha, carpeta_fichas(ruta) / f"{slug(s['artista'])}.json")
        existentes.add(slug(s["artista"]))
        print(f"- Ficha vacía creada para {s['artista']}")
    for av in avisos:
        print("AVISO:", av)


def cmd_web(a):
    from .web.app import arrancar

    arrancar(Path(a.carpeta), a.puerto, not a.sin_navegador)


def cmd_plano_layher(a):
    from .cad.layher import Ala, EscenarioLayher, colocar_sets, generar_dxf

    if a.config:
        e = EscenarioLayher.model_validate(yaml.safe_load(Path(a.config).read_text(encoding="utf-8")) or {})
    else:
        e = EscenarioLayher(ancho_m=a.ancho, fondo_m=a.fondo, altura_m=a.altura, modulo=a.modulo,
                            cubierta=not a.sin_cubierta,
                            alas=[Ala(lado=l.strip().upper()) for l in (a.alas or "").split(",") if l.strip()])
    nombre = e.nombre
    if a.artista:
        if not a.evento:
            sys.exit("Para colocar los sets de una banda indica también el evento.yaml")
        fichas = cargar_fichas(Path(a.evento))
        f = next((f for k, f in fichas.items() if slug(k) == slug(a.artista)), None)
        if not f:
            sys.exit(f"No hay ficha de {a.artista}. Fichas: {', '.join(fichas)}")
        e.sets = colocar_sets(f.tarimas, f.artista, e)
        nombre = f"{e.nombre} {f.artista}"
    e.nombre = nombre
    mapa = dict(m.split("=", 1) for m in (a.mapa or []))
    destino = Path(a.salida or f"plano-layher-{slug(nombre)}.dxf")
    _, mat, usados = generar_dxf(e, destino, Path(a.bloques) if a.bloques else None, mapa)
    print(f"Plano: {destino}")
    if usados:
        print("Bloques importados de tu DXF:", ", ".join(usados))
    print("Material orientativo (validar con Layher / ingeniero):")
    for pieza, n in sorted(mat.piezas.items()):
        print(f"  {n:>4}  {pieza}")
    for nota in mat.notas:
        print(f"  * {nota}")


def cmd_cad_analizar(a):
    from .cad.layplan import analizar, describir

    r = analizar(Path(a.dxf))
    print(r.resumen())
    print("\nDespiece por referencia Layher (orientativo):")
    filas = [(art, n, describir(art)) for art, n in r.piezas.most_common()]
    for art, n, d in filas:
        print(f"  {n:>5}  {art[:4]}.{art[4:]}  {d}")
    if a.csv:
        import csv
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["REFERENCIA", "CANTIDAD", "DESCRIPCION"])
            w.writerows(filas)
        print(f"\nCSV: {a.csv}")


def cmd_cad_estirar(a):
    from .cad.layplan import describir, estirar

    r, avisos = estirar(Path(a.dxf), Path(a.salida), a.vanos_x, a.vanos_y, a.eje_x, a.eje_y)
    print(f"Plano: {a.salida}")
    print(r.resumen())
    for av in avisos:
        print(f"  * {av}")


def cmd_cad_biblioteca(a):
    from .cad.layplan import biblioteca

    n = biblioteca(Path(a.dxf), Path(a.salida), a.extra)
    print(f"{len(n)} bloques copiados a {a.salida}")


def cmd_disposicion(a):
    from .cad.disposicion import actualizar

    pos = {}
    for p in a.zona or []:
        nombre, xy = p.rsplit("=", 1)
        x, y = xy.split(",")
        pos[nombre.strip().upper()] = (float(x), float(y))
    avisos = actualizar(Path(a.dxf), Path(a.salida), cargar_evento(Path(a.evento)), pos)
    print(f"Plano: {a.salida}")
    for av in avisos:
        print(f"  * {av}")


def cmd_cad_pdf(a):
    from .cad.vista3d import generar_pdf

    print(f"PDF: {generar_pdf(Path(a.dxf), Path(a.salida), a.titulo or Path(a.dxf).stem.upper())}")


def cmd_escenario_layplan(a):
    from .cad.escenario3d import bahia_sound
    from .cad.escenario_layplan import montar

    destino, cuenta = montar(bahia_sound(), Path(a.piezas), Path(a.salida))
    print(f"DXF: {destino}")
    for art, n in sorted(cuenta.items()):
        print(f"  {n:4d} x {art}")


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

    s = sub.add_parser("sincronizar-calendario",
                       help="Trae los conciertos de un calendario de Google (.ics o dirección secreta iCal) al evento")
    s.add_argument("evento", help="evento.yaml (se actualiza su lista de shows)")
    s.add_argument("calendario", help="Archivo .ics o URL 'Dirección secreta en formato iCal'")
    s.set_defaults(f=cmd_sincronizar_calendario)

    s = sub.add_parser("web", help="Abre la interfaz web en el navegador")
    s.add_argument("carpeta", nargs="?", default=".", help="Carpeta donde están (o se crean) los eventos")
    s.add_argument("--puerto", type=int, default=8765)
    s.add_argument("--sin-navegador", action="store_true")
    s.set_defaults(f=cmd_web)

    s = sub.add_parser("plano-layher", help="Plano DXF de escenario Layher (planta, alzado, sets de banda, material)")
    s.add_argument("evento", nargs="?", help="evento.yaml (necesario con --artista)")
    s.add_argument("--artista", help="Coloca los sets de tarimas de esta banda")
    s.add_argument("--config", help="YAML con el escenario (ancho_m, fondo_m, altura_m, alas, escaleras...)")
    s.add_argument("--ancho", type=float, default=12.0)
    s.add_argument("--fondo", type=float, default=10.0)
    s.add_argument("--altura", type=float, default=1.4)
    s.add_argument("--modulo", default="EV104", choices=["EV104", "EV86", "EV100"])
    s.add_argument("--alas", help="IZQUIERDA,DERECHA,TRASERA")
    s.add_argument("--sin-cubierta", action="store_true")
    s.add_argument("--bloques", help="DXF tuyo con bloques Layher para reutilizarlos")
    s.add_argument("--mapa", nargs="*", help="LAYHER_MONTANTE=TuBloque ... para usar tus bloques en lugar de los de la app")
    s.add_argument("-o", "--salida")
    s.set_defaults(f=cmd_plano_layher)

    s = sub.add_parser("cad-analizar", help="Mide un escenario de LayPLAN (DXF) y saca su despiece Layher")
    s.add_argument("dxf")
    s.add_argument("--csv")
    s.set_defaults(f=cmd_cad_analizar)

    s = sub.add_parser("cad-estirar", help="Añade vanos a un escenario LayPLAN repitiendo sus vanos centrales")
    s.add_argument("dxf")
    s.add_argument("salida")
    s.add_argument("--vanos-x", type=int, default=0, help="Vanos nuevos de boca")
    s.add_argument("--vanos-y", type=int, default=0, help="Vanos nuevos de fondo")
    s.add_argument("--eje-x", type=int, help="Eje que se repite (por defecto el central)")
    s.add_argument("--eje-y", type=int)
    s.set_defaults(f=cmd_cad_estirar)

    s = sub.add_parser("cad-biblioteca", help="Copia tus bloques Layher de un DXF a una biblioteca limpia")
    s.add_argument("dxf")
    s.add_argument("salida")
    s.add_argument("--extra", nargs="*", help="Otros bloques a incluir (rampa, escalera...)")
    s.set_defaults(f=cmd_cad_biblioteca)

    s = sub.add_parser("disposicion", help="Añade al plano de implantación aparcamientos, acometidas y leyenda del evento")
    s.add_argument("dxf")
    s.add_argument("evento", help="evento.yaml")
    s.add_argument("salida")
    s.add_argument("--zona", nargs="*", help='"BACKSTAGE=358,640" coordenadas de cada zona en tu plano')
    s.set_defaults(f=cmd_disposicion)

    s = sub.add_parser("escenario-layplan", help="Monta el escenario de Bahia Sound con piezas LayPLAN reales de otro DXF")
    s.add_argument("piezas", help="DXF de LayPLAN del que se toman las piezas (p. ej. el de San Antonio)")
    s.add_argument("salida")
    s.set_defaults(f=cmd_escenario_layplan)

    s = sub.add_parser("cad-pdf", help="PDF con vista 3D, planta, alzados y despiece de un escenario LayPLAN")
    s.add_argument("dxf")
    s.add_argument("salida")
    s.add_argument("--titulo")
    s.set_defaults(f=cmd_cad_pdf)

    args = p.parse_args(argv)
    args.f(args)


if __name__ == "__main__":
    sys.exit(main())
