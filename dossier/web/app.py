"""Interfaz web local: python -m dossier web <carpeta de eventos>."""
from __future__ import annotations

import base64
import datetime as dt
import json
import types
import typing
from pathlib import Path

import yaml
from ..sincronizar import guardar_url, sincronizar, sincronizar_si_toca, url_calendario
from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for
from pydantic import BaseModel, ValidationError

from .. import calculos
from ..cli import carpeta_fichas, cargar_fichas, guardar_ficha, slug
from ..evento import (Acometida, Cargas, Evento, Gasto, ItemDotacion, Show, Tema, TramoCarga, Vehiculo,
                      ZonaAparcamiento, cargar_evento)
from ..modelos import EfectoSFX, FichaBanda, Tarima, VehiculoRider

# Secciones editables del evento: (título, modelo, columnas)
SECCIONES = {
    "shows": ("Shows y horarios", Show, ["artista", "dia", "escenario", "llegada", "prueba_inicio", "prueba_fin",
                                         "show_inicio", "show_fin", "carpeta_riders", "notas"]),
    "vehiculos": ("Vehículos y matrículas", Vehiculo, ["dia", "artista", "categoria", "tipo", "matricula",
                                                       "remolque_matricula", "conductor", "telefono", "llegada",
                                                       "salida", "zona", "corriente_tipo", "acreditado", "notas"]),
    "zonas_aparcamiento": ("Zonas de aparcamiento", ZonaAparcamiento, ["nombre", "plazas", "admite", "notas"]),
    "cargas": ("Cargas y descargas", Cargas, ["dia", "concepto", "personas", "tramos", "personas_real",
                                              "tramos_real"]),
    "gastos": ("Gastos", Gasto, ["dia", "proveedor", "concepto", "categoria", "artista", "importe"]),
    "corrientes_festival": ("Corrientes del proveedor técnico", Acometida, ["proveedor", "uso", "tipo", "cantidad",
                                                                            "ubicacion", "dias"]),
    "dotacion": ("Dotación del festival", ItemDotacion, ["categoria", "descripcion", "cantidad"]),
}
SECCIONES_FICHA = {
    "tarimas": ("Tarimas (sets)", Tarima, ["uso", "ancho_m", "fondo_m", "alto_cm", "cantidad", "con_ruedas",
                                           "proveedor", "notas"]),
    "sfx": ("SFX y pirotecnia", EfectoSFX, ["tipo", "descripcion", "cantidad", "proveedor", "posicion", "control",
                                            "operador", "documentacion", "distancia_seguridad"]),
    "vehiculos": ("Vehículos del rider", VehiculoRider, ["tipo", "cantidad", "descripcion", "necesita_corriente",
                                                         "corriente_tipo", "largo_m"]),
}
ETIQUETAS = {
    "dia": "Día", "llegada": "Llegada", "prueba_inicio": "Prueba desde", "prueba_fin": "Prueba hasta",
    "show_inicio": "Show desde", "show_fin": "Show hasta", "carpeta_riders": "Carpeta de riders",
    "remolque_matricula": "Matrícula remolque", "corriente_tipo": "Corriente (toma)", "personas_real": "Personas real",
    "tramos": "Tramos (08:00-13:00 / 00:30-03:30)", "tramos_real": "Tramos real", "ancho_m": "Ancho (m)",
    "fondo_m": "Fondo (m)", "alto_cm": "Alto (cm)", "con_ruedas": "Ruedas", "largo_m": "Largo (m)",
    "necesita_corriente": "Pide corriente", "distancia_seguridad": "Distancia seg.", "documentacion": "Documentación",
    "ubicacion": "Posición", "dias": "Días (vacío = todos)", "admite": "Admite (vacío = todos)",
}


# ---------------------------------------------------------------- tipos de columna

def _base(anot):
    origen = typing.get_origin(anot)
    if origen in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(anot) if a is not type(None)]
        return _base(args[0])
    return anot


def tipo_columna(modelo: type[BaseModel], campo: str) -> dict:
    anot = _base(modelo.model_fields[campo].annotation)
    origen = typing.get_origin(anot)
    if origen is typing.Literal:
        return {"tipo": "select", "opciones": list(typing.get_args(anot))}
    if origen is list:
        interno = typing.get_args(anot)[0]
        return {"tipo": "tramos" if interno is TramoCarga else ("fechas" if interno is dt.date else "lista")}
    return {"tipo": {dt.date: "date", dt.time: "time", int: "number", float: "decimal", bool: "check"}.get(anot, "text")}


def valor_a_texto(v, tipo: str):
    if v is None:
        return ""
    if tipo == "tramos":
        return " / ".join(f"{t.entrada:%H:%M}-{t.salida:%H:%M}" for t in v)
    if tipo in ("lista", "fechas"):
        return ", ".join(x.isoformat() if isinstance(x, dt.date) else str(x) for x in v)
    if isinstance(v, dt.time):
        return v.strftime("%H:%M")
    if isinstance(v, dt.date):
        return v.isoformat()
    return v


def texto_a_valor(texto, tipo: str):
    if tipo == "check":
        return bool(texto)
    if texto is None or (isinstance(texto, str) and not texto.strip()):
        return [] if tipo in ("tramos", "lista", "fechas") else None
    texto = str(texto).strip()
    if tipo == "tramos":
        res = []
        for parte in texto.replace(",", "/").split("/"):
            if "-" in parte:
                a, b = parte.strip().split("-")
                res.append({"entrada": a.strip(), "salida": b.strip()})
        return res
    if tipo in ("lista", "fechas"):
        return [x.strip() for x in texto.split(",") if x.strip()]
    if tipo == "number":
        return int(float(texto.replace(",", ".")))
    if tipo == "decimal":
        return float(texto.replace(",", "."))
    return texto


OPCIONES_VEHICULO = {"categoria": ["ARTISTA", "TECNICO_LOCAL", "PROVEEDOR", "PRODUCCION"],
                     "tipo": ["FURGONETA", "TURISMO", "CAMION", "TRAILER", "NIGHTLINER", "SPLITTER", "OTRO"]}
OPCIONES_GASTO = {"categoria": ["EQUIPOS", "EXTRAS", "CARGAS", "ALQUILERES", "ESTRUCTURA", "PERSONAL", "OTROS"]}
DIAS_CORTOS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def columnas(modelo, campos, ev: Evento | None = None):
    extra = {}
    if modelo is Vehiculo:
        extra = dict(OPCIONES_VEHICULO)
        if ev and ev.zonas_aparcamiento:
            extra["zona"] = [""] + [z.nombre for z in ev.zonas_aparcamiento]
    elif modelo is Gasto:
        extra = dict(OPCIONES_GASTO)
    cols = []
    for c in campos:
        col = {"campo": c, "etiqueta": ETIQUETAS.get(c, c.replace("_", " ").capitalize()), **tipo_columna(modelo, c)}
        if c in extra:
            col.update(tipo="select", opciones=extra[c])
        if c == "artista" and ev:
            col["lista"] = "artistas"
        cols.append(col)
    return cols


def filas(objetos, cols):
    return [{c["campo"]: valor_a_texto(getattr(o, c["campo"]), c["tipo"]) for c in cols} for o in objetos]


def parsear_filas(datos: list[dict], modelo, cols, extra_por_fila: list[dict] | None = None):
    res = []
    for i, fila in enumerate(datos):
        if not any(str(v).strip() for k, v in fila.items() if v not in (None, False)):
            continue
        valores = dict(extra_por_fila[i]) if extra_por_fila and i < len(extra_por_fila) else {}
        for c in cols:
            v = texto_a_valor(fila.get(c["campo"]), c["tipo"])
            if v is None:
                valores.pop(c["campo"], None)
            else:
                valores[c["campo"]] = v
        res.append(modelo.model_validate(valores))
    return res


# ---------------------------------------------------------------- eventos en disco

def _id(ruta: Path, base: Path) -> str:
    return base64.urlsafe_b64encode(str(ruta.relative_to(base)).encode()).decode().rstrip("=")


def _ruta(eid: str, base: Path) -> Path:
    rel = base64.urlsafe_b64decode(eid + "=" * (-len(eid) % 4)).decode()
    ruta = (base / rel).resolve()
    if base.resolve() not in ruta.parents or ruta.name != "evento.yaml" or not ruta.exists():
        abort(404)
    return ruta


def buscar_eventos(base: Path) -> list[Path]:
    return sorted(p for p in base.glob("**/evento.yaml") if "salida" not in p.parts and len(p.relative_to(base).parts) <= 4)


def guardar_evento(ev: Evento, ruta: Path) -> None:
    datos = ev.model_dump(mode="json", exclude_none=True)
    ruta.write_text("# Editado desde la interfaz web de dossier-tecnico-festival\n"
                    + yaml.safe_dump(datos, allow_unicode=True, sort_keys=False), encoding="utf-8")


def ruta_ficha(ruta_ev: Path, artista: str) -> Path:
    for p in carpeta_fichas(ruta_ev).glob("*.json"):
        try:
            if json.loads(p.read_text(encoding="utf-8")).get("artista") == artista:
                return p
        except json.JSONDecodeError:
            pass
    return carpeta_fichas(ruta_ev) / f"{slug(artista)}.json"


# ---------------------------------------------------------------- aplicación

def _avisar_sync(r: dict | None) -> None:
    if not r:
        return
    if "error" in r:
        flash(r["error"])
        return
    msg = f"Calendario sincronizado: {r['shows']} shows"
    if r["fichas_nuevas"]:
        msg += ". Fichas nuevas: " + ", ".join(r["fichas_nuevas"])
    flash(msg)
    for av in r["avisos"]:
        flash(av)


def crear_app(base: Path) -> Flask:
    base = base.resolve()
    app = Flask(__name__)
    app.secret_key = "dossier-local"

    @app.context_processor
    def globales():
        return {"secciones": SECCIONES, "dia_corto": lambda d: f"{DIAS_CORTOS[d.weekday()]} {d:%d/%m}"}

    @app.get("/")
    def inicio():
        eventos = []
        for r in buscar_eventos(base):
            try:
                ev = cargar_evento(r)
                eventos.append({"id": _id(r, base), "ev": ev, "ruta": r.parent.relative_to(base),
                                "fichas": len(list(carpeta_fichas(r).glob("*.json")))})
            except (ValidationError, yaml.YAMLError) as e:
                eventos.append({"id": _id(r, base), "ev": None, "ruta": r.parent.relative_to(base), "error": str(e)[:300]})
        return render_template("inicio.html", eventos=eventos, base=base)

    @app.post("/nuevo")
    def nuevo():
        festival = request.form["festival"].strip()
        edicion = int(request.form["edicion"])
        carpeta = base / f"{slug(festival)}-{edicion}"
        ruta = carpeta / "evento.yaml"
        if ruta.exists():
            flash("Ya existe un evento en esa carpeta")
        else:
            carpeta.mkdir(parents=True, exist_ok=True)
            guardar_evento(Evento(festival=festival.upper(), edicion=edicion,
                                  carpeta_base=request.form.get("carpeta_base") or None), ruta)
        return redirect(url_for("evento", eid=_id(ruta, base)))

    @app.get("/e/<eid>")
    def evento(eid):
        ruta = _ruta(eid, base)
        _avisar_sync(sincronizar_si_toca(ruta))
        ev, fichas = cargar_evento(ruta), cargar_fichas(ruta)
        estado = []
        for s in sorted(ev.shows, key=lambda s: (s.dia, calculos.minutos(s.show_inicio) or 0)):
            f = fichas.get(s.artista)
            estado.append({"show": s, "ficha": f, "pendientes": len(f.dudas_y_pendientes) if f else None})
        salida = ruta.parent / "salida"
        archivos = sorted(p for p in salida.glob("*") if p.is_file()) if salida.exists() else []
        por_dia = {}
        if (salida / "por dia").exists():
            for c in sorted((salida / "por dia").iterdir()):
                if c.is_dir():
                    por_dia[c.name] = [f.relative_to(salida).as_posix() for f in sorted(c.glob("*")) if f.is_file()]
        return render_template("evento.html", eid=eid, ev=ev, estado=estado, calendario=url_calendario(ruta), por_dia=por_dia,
                               sugerencias=calculos.sugerencias(ev, fichas),
                               horarios=calculos.revisar_horarios(ev), archivos=archivos)

    @app.route("/e/<eid>/s/<seccion>", methods=["GET", "POST"])
    def seccion(eid, seccion):
        if seccion not in SECCIONES:
            abort(404)
        ruta = _ruta(eid, base)
        ev = cargar_evento(ruta)
        titulo, modelo, campos = SECCIONES[seccion]
        cols = columnas(modelo, campos, ev)
        if request.method == "POST":
            datos = json.loads(request.form["datos"])
            try:
                nuevos = parsear_filas(datos, modelo, cols)
            except (ValidationError, ValueError) as e:
                flash(f"No se ha guardado: revisa los datos ({str(e)[:400]})")
                return render_template("tabla.html", eid=eid, ev=ev, titulo=titulo, cols=cols, filas=datos,
                                       seccion=seccion, accion=url_for("seccion", eid=eid, seccion=seccion))
            setattr(ev, seccion, nuevos)
            guardar_evento(ev, ruta)
            flash(f"{titulo}: guardado ({len(nuevos)} filas)")
            return redirect(url_for("seccion", eid=eid, seccion=seccion))
        return render_template("tabla.html", eid=eid, ev=ev, titulo=titulo, cols=cols,
                               filas=filas(getattr(ev, seccion), cols), seccion=seccion,
                               accion=url_for("seccion", eid=eid, seccion=seccion))

    @app.route("/e/<eid>/datos", methods=["GET", "POST"])
    def datos(eid):
        ruta = _ruta(eid, base)
        ev = cargar_evento(ruta)
        if request.method == "POST":
            f = request.form
            try:
                ev.festival, ev.edicion = f["festival"], int(f["edicion"])
                for k in ("ciudad", "recinto", "coordinador", "carpeta_base"):
                    setattr(ev, k, f.get(k) or None)
                ev.tarima_modulo = (float(f["tarima_ancho"]), float(f["tarima_fondo"]))
                ev.tarimas_disponibles = int(f["tarimas_disponibles"]) if f.get("tarimas_disponibles") else None
                ev.tarifa_carga_hora = float(f["tarifa_carga_hora"].replace(",", "."))
                ev.tema = Tema(color_primario=f["color_primario"], color_secundario=f["color_secundario"],
                               color_fondo=f["color_fondo"], color_texto=f["color_texto"],
                               tipografia=f["tipografia"], logo=f.get("logo") or None)
                if f.get("imagen_tema"):
                    from ..tema import tema_desde_imagen

                    img = Path(f["imagen_tema"]).expanduser()
                    img = img if img.is_absolute() else ruta.parent / img
                    t = tema_desde_imagen(img, Path(ev.tema.logo) if ev.tema.logo else None, ev.tema.tipografia)
                    ev.tema = t
                    flash("Colores sacados de la imagen")
                guardar_evento(ev, ruta)
                flash("Datos del evento guardados")
            except (ValueError, ValidationError, OSError) as e:
                flash(f"No se ha guardado: {str(e)[:300]}")
            return redirect(url_for("datos", eid=eid))
        return render_template("datos.html", eid=eid, ev=ev)

    @app.post("/e/<eid>/importar/<tipo>")
    def importar(eid, tipo):
        ruta = _ruta(eid, base)
        ev = cargar_evento(ruta)
        archivo = request.files.get("archivo")
        if not archivo or not archivo.filename:
            flash("Elige un archivo")
            return redirect(request.referrer or url_for("evento", eid=eid))
        tmp = ruta.parent / ".subidas"
        tmp.mkdir(exist_ok=True)
        destino = tmp / Path(archivo.filename).name
        archivo.save(destino)
        try:
            if tipo == "dotacion":
                from ..dotacion import corrientes_desde_dotacion, leer_texto, parsear_dotacion

                items = parsear_dotacion(leer_texto(destino))
                ev.dotacion = items
                prov = request.form.get("proveedor")
                if prov:
                    ev.corrientes_festival += corrientes_desde_dotacion(items, prov)
                flash(f"Dotación importada: {len(items)} líneas")
            elif tipo == "vehiculos":
                from ..vehiculos import importar as importar_v

                vs = importar_v(destino)
                ev.vehiculos += vs
                flash(f"Vehículos importados: {len(vs)}")
            elif tipo == "calendario":
                from ..calendario_import import importar_calendario

                riders = request.form.get("riders")
                rp = Path(riders).expanduser() if riders else None
                shows = importar_calendario(destino, rp)
                existentes = {(s.artista, s.dia) for s in ev.shows}
                nuevos = [s for s in shows if (s.artista, s.dia) not in existentes]
                ev.shows += nuevos
                flash(f"Calendario: {len(nuevos)} shows nuevos (revísalos, puede haber nombres partidos)")
            else:
                abort(404)
            guardar_evento(ev, ruta)
        except Exception as e:  # mostrar el problema sin tirar la web
            flash(f"No se pudo importar: {str(e)[:300]}")
        return redirect(request.referrer or url_for("evento", eid=eid))

    @app.get("/e/<eid>/plantilla-vehiculos")
    def plantilla_vehiculos(eid):
        from ..vehiculos import crear_plantilla

        ruta = _ruta(eid, base)
        ev = cargar_evento(ruta)
        empresa = request.args.get("empresa", "")
        destino = ruta.parent / "salida" / f"Vehiculos {empresa or 'empresa'} {ev.festival} {ev.edicion}.xlsx"
        crear_plantilla(destino, empresa, ev.dias())
        return send_file(destino, as_attachment=True)

    # ------------------------------------------------ fichas

    @app.get("/e/<eid>/banda/<path:artista>")
    def ficha(eid, artista):
        ruta = _ruta(eid, base)
        ev, fichas = cargar_evento(ruta), cargar_fichas(ruta)
        f = fichas.get(artista)
        show = next((s for s in ev.shows if s.artista == artista), None)
        tablas = {}
        if f:
            for k, (titulo, modelo, campos) in SECCIONES_FICHA.items():
                cols = columnas(modelo, campos)
                tablas[k] = {"titulo": titulo, "cols": cols, "filas": filas(getattr(f, k), cols)}
        necesidades = calculos.necesidades_vs_dotacion(f, ev) if f else []
        from ..salidas.excel import COLUMNAS_TECNICA, fila_tecnica

        return render_template("ficha.html", eid=eid, ev=ev, artista=artista, f=f, show=show, tablas=tablas,
                               necesidades=necesidades,
                               tecnica=list(zip(COLUMNAS_TECNICA, fila_tecnica(f))) if f else [],
                               json_ficha=f.model_dump_json(indent=2) if f else "")

    @app.post("/e/<eid>/banda/<path:artista>/tabla/<campo>")
    def guardar_tabla_ficha(eid, artista, campo):
        if campo not in SECCIONES_FICHA:
            abort(404)
        ruta = _ruta(eid, base)
        f = cargar_fichas(ruta).get(artista)
        if not f:
            abort(404)
        titulo, modelo, campos = SECCIONES_FICHA[campo]
        cols = columnas(modelo, campos)
        try:
            # conservar los campos que no salen en la tabla (p. ej. notas internas)
            previos = [o.model_dump() for o in getattr(f, campo)]
            setattr(f, campo, parsear_filas(json.loads(request.form["datos"]), modelo, cols, previos))
            guardar_ficha(f, ruta_ficha(ruta, artista))
            flash(f"{titulo} guardado")
        except (ValidationError, ValueError) as e:
            flash(f"No se ha guardado: {str(e)[:300]}")
        return redirect(url_for("ficha", eid=eid, artista=artista))

    @app.post("/e/<eid>/banda/<path:artista>/json")
    def guardar_json_ficha(eid, artista):
        ruta = _ruta(eid, base)
        try:
            f = FichaBanda.model_validate_json(request.form["json"])
            f.artista = artista
            guardar_ficha(f, ruta_ficha(ruta, artista))
            flash("Ficha guardada")
        except ValidationError as e:
            flash(f"JSON no válido: {str(e)[:400]}")
        return redirect(url_for("ficha", eid=eid, artista=artista))

    @app.post("/e/<eid>/banda/<path:artista>/leer")
    def leer_riders(eid, artista):
        from ..extractor import extraer_desde_carpeta

        ruta = _ruta(eid, base)
        ev = cargar_evento(ruta)
        show = next((s for s in ev.shows if s.artista == artista), None)
        if not show or not show.carpeta_riders:
            flash("Pon primero la carpeta de riders de esta banda en Shows y horarios")
            return redirect(url_for("ficha", eid=eid, artista=artista))
        carpeta = Path(show.carpeta_riders).expanduser()
        if not carpeta.is_absolute():
            carpeta = (Path(ev.carpeta_base).expanduser() if ev.carpeta_base else ruta.parent) / carpeta
        try:
            f, avisos = extraer_desde_carpeta(carpeta, artista, f"Festival {ev.festival} {ev.edicion}")
            f.artista = artista
            guardar_ficha(f, ruta_ficha(ruta, artista))
            flash("Riders leídos. Revisa la ficha." + (" Avisos: " + "; ".join(avisos) if avisos else ""))
        except Exception as e:
            flash(f"No se pudieron leer los riders: {str(e)[:400]}")
        return redirect(url_for("ficha", eid=eid, artista=artista))

    @app.post("/e/<eid>/banda/<path:artista>/vacia")
    def ficha_vacia(eid, artista):
        ruta = _ruta(eid, base)
        destino = ruta_ficha(ruta, artista)
        if not destino.exists():
            guardar_ficha(FichaBanda(artista=artista), destino)
        return redirect(url_for("ficha", eid=eid, artista=artista))

    # ------------------------------------------------ generar

    @app.post("/e/<eid>/calendario")
    def calendario(eid):
        ruta = _ruta(eid, base)
        if url := request.form.get("url", "").strip():
            guardar_url(ruta, url)
        try:
            _avisar_sync(sincronizar(ruta))
        except Exception as e:
            flash(f"No se pudo leer el calendario: {e}")
        return redirect(url_for("evento", eid=eid))

    @app.post("/e/<eid>/generar")
    def generar(eid):
        from ..salidas.por_dia import generar_todo

        ruta = _ruta(eid, base)
        _avisar_sync(sincronizar_si_toca(ruta, 0))
        ev, fichas = cargar_evento(ruta), cargar_fichas(ruta)
        salida = ruta.parent / "salida"
        try:
            generar_todo(ev, fichas, salida, ruta.parent)
            flash("Dossier generado: uno de temporada y uno por día")
        except PermissionError:
            flash("No se pudo escribir: ¿tienes el Excel abierto? Ciérralo y vuelve a generar")
        return redirect(url_for("evento", eid=eid))

    @app.get("/e/<eid>/archivo/<path:nombre>")
    def archivo(eid, nombre):
        ruta = _ruta(eid, base)
        p = (ruta.parent / "salida" / nombre).resolve()
        if (ruta.parent / "salida").resolve() not in p.parents or not p.exists():
            abort(404)
        return send_file(p, as_attachment=p.suffix != ".html")

    return app


def arrancar(base: Path, puerto: int = 8765, abrir: bool = True) -> None:
    app = crear_app(base)
    if abrir:
        import threading
        import webbrowser

        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{puerto}")).start()
    print(f"Abre http://127.0.0.1:{puerto} en el navegador (Ctrl+C para parar)")
    app.run(host="127.0.0.1", port=puerto, debug=False)
