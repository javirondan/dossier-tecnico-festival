"""Libro Excel del evento con el formato de las hojas de producción (TECNICA, HORARIOS, CARGAS...)."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .. import calculos
from ..evento import Evento
from ..modelos import FichaBanda
from ..tema import texto_sobre

COLUMNAS_TECNICA = ["TARIMAS", "MANGUERAS", "VIDEO", "CORRIENTE", "MESA DE PA", "MESA MONITORES",
                    "INFRA SONIDO ESCENARIO", "IEM", "WIRELESS", "FRECUENCIAS", "MONITORES",
                    "MESA DE LUCES", "FLOOR PACK", "BACKLINE", "SFX", "COMENTARIOS"]

FINO = Side(style="thin", color="999999")
BORDE = Border(left=FINO, right=FINO, top=FINO, bottom=FINO)
AJUSTE = Alignment(wrap_text=True, vertical="top")


class Estilo:
    def __init__(self, evento: Evento):
        p, s = evento.tema.color_primario.lstrip("#"), evento.tema.color_secundario.lstrip("#")
        self.cab = PatternFill("solid", fgColor=p)
        self.cab_font = Font(bold=True, color=texto_sobre(evento.tema.color_primario).lstrip("#"))
        self.sub = PatternFill("solid", fgColor=s)
        self.sub_font = Font(bold=True, color=texto_sobre(evento.tema.color_secundario).lstrip("#"))
        self.titulo = Font(bold=True, size=16, color=p)


def _cabecera(ws, fila, valores, est: Estilo, sub=False):
    for i, v in enumerate(valores, 1):
        c = ws.cell(fila, i, v)
        c.fill, c.font = (est.sub, est.sub_font) if sub else (est.cab, est.cab_font)
        c.border, c.alignment = BORDE, AJUSTE


def _fila(ws, fila, valores):
    for i, v in enumerate(valores, 1):
        c = ws.cell(fila, i, v)
        c.border, c.alignment = BORDE, AJUSTE


def _anchos(ws, anchos):
    for i, a in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(i)].width = a


def _proveedor(item) -> str:
    if item is None:
        return ""
    return "FESTIVAL" if item.proveedor == "FESTIVAL" else ("ARTISTA" if item.proveedor == "ARTISTA" else item.descripcion)


def _items(items) -> str:
    return "\n".join(f"{i.cantidad} x {i.descripcion}" + (" (artista)" if i.proveedor == "ARTISTA" else "")
                     for i in items)


def fila_tecnica(f: FichaBanda) -> list[str]:
    s, il, v = f.sonido, f.iluminacion, f.video
    iem = [w for w in s.inalambricos if w.tipo == "IEM"]
    wl = [w for w in s.inalambricos if w.tipo != "IEM"]
    return [
        "\n".join(f"SET {i} {t.uso.upper()}: " + calculos.texto_tarima(t) + (" (propia)" if t.proveedor == "ARTISTA" else "")
                  for i, t in enumerate(f.tarimas, 1)),
        "\n".join(s.mangueras_y_cableado),
        "\n".join([*(f"{p.cantidad} x {p.descripcion}" for p in v.pantallas), *v.senal,
                   *([v.contenido] if v.contenido else [])]),
        "\n".join(f"{c.cantidad} x {c.tipo} {c.uso}" + (f" {c.ubicacion}" if c.ubicacion else "") for c in f.corriente),
        (f"{s.mesa_foh.descripcion} ({s.mesa_foh.proveedor.lower()})" if s.mesa_foh else ""),
        (f"{s.mesa_monitores.descripcion} ({s.mesa_monitores.proveedor.lower()})" if s.mesa_monitores else ""),
        s.infra_escenario or "",
        "\n".join(f"{w.cantidad} x {w.modelo or 'IEM'}" for w in iem),
        "\n".join(f"{w.cantidad} x {w.modelo or w.tipo.lower()}" for w in wl),
        "\n".join(f"{w.rango_frecuencias}" for w in s.inalambricos if w.rango_frecuencias),
        "\n".join(f"{m.cantidad} x {m.tipo}" for m in s.monitores),
        ("SHOW PROPIO" if il.trae_show_propio else "") + (f"\n{il.mesa.descripcion}" if il.mesa else ""),
        _items(il.floor_pack),
        _items(f.backline),
        "\n".join(f"{e.cantidad} x {e.descripcion} ({e.tipo.lower()}, {e.proveedor.lower()})" for e in f.sfx),
        "\n".join([*(p.descripcion for p in f.peticiones_especiales if p.critica),
                   *(f"PENDIENTE: {d}" for d in f.dudas_y_pendientes)]),
    ]


def hoja_tecnica(wb, evento, fichas, est):
    ws = wb.create_sheet("TECNICA")
    ws["A1"] = f"{evento.festival} {evento.edicion} · TÉCNICA POR ARTISTA"
    ws["A1"].font = est.titulo
    fila = 3
    for show in sorted(evento.shows, key=lambda s: (s.dia, calculos.minutos(s.show_inicio) or 0)):
        _cabecera(ws, fila, [f"{show.artista} · {show.dia:%d/%m} · {show.escenario}", *COLUMNAS_TECNICA], est)
        ficha = fichas.get(show.artista)
        valores = fila_tecnica(ficha) if ficha else ["SIN RIDER"] + [""] * (len(COLUMNAS_TECNICA) - 1)
        _fila(ws, fila + 1, ["", *valores])
        fila += 3
    _anchos(ws, [26] + [22] * len(COLUMNAS_TECNICA))


def hoja_horarios(wb, evento, est):
    ws = wb.create_sheet("HORARIOS")
    ws["A1"] = f"{evento.festival} {evento.edicion} · HORARIOS"
    ws["A1"].font = est.titulo
    fila = 3
    for dia in evento.dias():
        shows = evento.shows_del_dia(dia)
        if not shows:
            continue
        _cabecera(ws, fila, [f"{dia:%A %d/%m}".upper(), "ESCENARIO", "LLEGADA", "PRUEBA", "SHOW", "NOTAS"], est)
        fila += 1
        for s in sorted(shows, key=lambda s: calculos.minutos(s.prueba_inicio or s.show_inicio) or 0):
            def r(a, b):
                return f"{a:%H:%M} - {b:%H:%M}" if a and b else (f"{a:%H:%M}" if a else "")
            _fila(ws, fila, [s.artista, s.escenario, f"{s.llegada:%H:%M}" if s.llegada else "",
                             r(s.prueba_inicio, s.prueba_fin), r(s.show_inicio, s.show_fin), s.notas or ""])
            fila += 1
        fila += 1
    avisos = calculos.revisar_horarios(evento)
    if avisos:
        _cabecera(ws, fila, ["AVISOS DE HORARIO"], est, sub=True)
        for a in avisos:
            fila += 1
            ws.cell(fila, 1, a)
    _anchos(ws, [28, 14, 10, 16, 16, 40])


def hoja_tarimas(wb, evento, fichas, est):
    ws = wb.create_sheet("TARIMAS")
    a, b = evento.tarima_modulo
    ws["A1"] = f"TARIMAS: SETS, ALTURAS Y ESTIBA (tarima estándar {a:g}x{b:g} m)"
    ws["A1"].font = est.titulo
    fila = 3
    for plan in calculos.plan_tarimas(evento, fichas):
        _cabecera(ws, fila, [f"{plan.dia:%d/%m} · {plan.escenario}", "SET", "USO", "MEDIDAS (m)", "ALTURA",
                             "TARIMAS", "RUEDAS", "QUIÉN", "NOTAS"], est)
        fila += 1
        for art in plan.orden:
            sets = plan.sets.get(art, [])
            if not sets:
                _fila(ws, fila, [art, "", "SIN TARIMAS" if art in fichas else "SIN RIDER", "", "", 0, "", "", ""])
                fila += 1
            for c in sets:
                t = c.tarima
                _fila(ws, fila, [art, f"SET {c.set_n}", t.uso.upper(), f"{t.ancho_m:g} x {t.fondo_m:g}"
                                 + (f" (x{t.cantidad})" if t.cantidad > 1 else ""), c.altura, c.modulos,
                                 "SÍ" if t.con_ruedas else "", t.proveedor, t.notas or ""])
                if not t.alto_cm:
                    ws.cell(fila, 5).font = Font(bold=True, color="C00000")
                fila += 1
        _cabecera(ws, fila, ["Máximo en un cambio (en escena + siguiente)", "", "", "", "", plan.maximo_simultaneo],
                  est, sub=True)
        _fila(ws, fila + 1, ["Si se premonta todo sobre ruedas", "", "", "", "", plan.total_si_todo_premontado])
        fila += 2
        if plan.por_altura:
            ws.cell(fila, 1, "Patas por altura en el peor cambio: " +
                    " · ".join(f"{n} tarimas a {alt}" for alt, n in plan.por_altura.items())).font = Font(bold=True)
            fila += 1
        ws.cell(fila, 1, "ESTIBA (en laterales, lo que toca antes queda más accesible):").font = Font(bold=True)
        fila += 1
        for linea in plan.estiba:
            ws.cell(fila, 1, linea)
            fila += 1
        for av in plan.avisos:
            ws.cell(fila, 1, "⚠ " + av).font = Font(bold=True, color="C00000")
            fila += 1
        fila += 1
    _anchos(ws, [30, 8, 18, 16, 12, 10, 8, 12, 30])


def hoja_cargas(wb, evento, est):
    ws = wb.create_sheet("CARGAS")
    ws["A1"] = f"CONTROL DE CARGAS · {evento.tarifa_carga_hora:g} €/h"
    ws["A1"].font = est.titulo
    _cabecera(ws, 3, ["DÍA", "CONCEPTO", "PERSONAS", "TRAMOS", "HORAS/PERSONA", "TOTAL HORAS", "COSTE PREVISTO",
                      "PERSONAS REAL", "HORAS REAL", "COSTE REAL", "DESVÍO"], est)
    fila = 4
    for r in calculos.resumir_cargas(evento):
        c = r.carga
        tramos = " / ".join(f"{t.entrada:%H:%M}-{t.salida:%H:%M}" for t in c.tramos)
        desvio = (r.coste_real - r.coste) if r.coste_real is not None else None
        _fila(ws, fila, [c.dia.strftime("%d/%m"), c.concepto, c.personas, tramos, r.horas_persona, r.total_horas,
                         round(r.coste, 2), c.personas_real, r.total_horas_real,
                         round(r.coste_real, 2) if r.coste_real is not None else None,
                         round(desvio, 2) if desvio is not None else None])
        fila += 1
    _anchos(ws, [8, 30, 10, 26, 14, 12, 14, 14, 12, 12, 10])


def hoja_gastos(wb, evento, est):
    ws = wb.create_sheet("GASTOS")
    ws["A1"] = "GASTOS POR DÍA"
    ws["A1"].font = est.titulo
    tabla = calculos.gastos_por_dia(evento)
    categorias = sorted({c for d in tabla.values() for c in d})
    _cabecera(ws, 3, ["DÍA", *categorias, "TOTAL"], est)
    fila = 4
    for dia, cats in tabla.items():
        vals = [round(cats.get(c, 0), 2) for c in categorias]
        _fila(ws, fila, [dia, *vals, round(sum(vals), 2)])
        fila += 1
    totales = [round(sum(t.get(c, 0) for t in tabla.values()), 2) for c in categorias]
    _cabecera(ws, fila, ["TOTAL", *totales, round(sum(totales), 2)], est, sub=True)
    fila += 2
    _cabecera(ws, fila, ["DÍA", "PROVEEDOR", "CONCEPTO", "CATEGORÍA", "ARTISTA", "IMPORTE"], est)
    for g in sorted(evento.gastos, key=lambda g: (str(g.dia), g.proveedor)):
        fila += 1
        _fila(ws, fila, [g.dia.strftime("%d/%m") if g.dia else "GENERAL", g.proveedor, g.concepto, g.categoria,
                         g.artista or "", g.importe])
    _anchos(ws, [12] + [16] * (len(categorias) + 1))


def hoja_necesidades(wb, evento, fichas, est):
    ws = wb.create_sheet("NECESIDADES")
    ws["A1"] = "LO QUE PIDE CADA BANDA AL FESTIVAL VS DOTACIÓN"
    ws["A1"].font = est.titulo
    _cabecera(ws, 3, ["ARTISTA", "CATEGORÍA", "PIDE", "PROVEEDOR EN RIDER", "DOTACIÓN QUE PARECE CUBRIRLO", "ESTADO"], est)
    fila = 4
    for art, ficha in fichas.items():
        for n in calculos.necesidades_vs_dotacion(ficha, evento):
            _fila(ws, fila, [art, n["categoria"], n["pide"], n["proveedor"], n["dotacion"], n["estado"]])
            if n["estado"] == "POSIBLE EXTRA":
                ws.cell(fila, 6).font = Font(bold=True, color="C00000")
            fila += 1
        for p in ficha.peticiones_especiales:
            _fila(ws, fila, [art, p.categoria, p.descripcion, "", "", "IMPRESCINDIBLE" if p.critica else "PETICIÓN"])
            fila += 1
    _anchos(ws, [22, 12, 50, 14, 40, 16])


def hoja_convivencia(wb, evento, fichas, est):
    ws = wb.create_sheet("CONSOLAS Y TECNICOS")
    ws["A1"] = "POR DÍA: CONSOLAS PROPIAS, MANGUERAS Y TÉCNICOS QUE TRAE CADA BANDA"
    ws["A1"].font = est.titulo
    fila = 3
    for dia in evento.dias():
        if not evento.shows_del_dia(dia):
            continue
        c = calculos.convivencia_dia(evento, fichas, dia)
        _cabecera(ws, fila, [f"{dia:%d/%m}", "ESCENARIO", *calculos.COLUMNAS_CONVIVENCIA], est)
        fila += 1
        for f in c["filas"]:
            _fila(ws, fila, [f["artista"], f["escenario"], *f["valores"]])
            for i, v in enumerate(f["valores"], 3):
                if v == "PROPIA":
                    ws.cell(fila, i).font = Font(bold=True, color="C00000")
            fila += 1
        for av in c["avisos"]:
            ws.cell(fila, 1, "⚠ " + av).font = Font(bold=True, color="C00000")
            fila += 1
        fila += 1
    _anchos(ws, [24, 12, 12, 12, 12, 12, 30] + [10] * 6)


def hoja_sfx(wb, evento, fichas, est):
    ws = wb.create_sheet("SFX")
    ws["A1"] = "SFX Y PIROTECNIA POR BANDA"
    ws["A1"].font = est.titulo
    fila = 3
    for dia in evento.dias():
        c = calculos.sfx_dia(evento, fichas, dia)
        if not c["filas"]:
            continue
        _cabecera(ws, fila, [f"{dia:%d/%m}", "TIPO", "EFECTO", "CANT.", "QUIÉN", "POSICIÓN", "CONTROL",
                             "OPERA", "DOCUMENTACIÓN", "DISTANCIA"], est)
        fila += 1
        for f in c["filas"]:
            e = f["efecto"]
            _fila(ws, fila, [f["artista"], e.tipo, e.descripcion, e.cantidad, e.proveedor, e.posicion, e.control,
                             e.operador, "\n".join(e.documentacion), e.distancia_seguridad])
            fila += 1
        for av in c["avisos"]:
            ws.cell(fila, 1, "⚠ " + av).font = Font(bold=True, color="C00000")
            fila += 1
        fila += 1
    if fila == 3:
        ws.cell(3, 1, "Ninguna banda pide SFX ni pirotecnia.")
    _anchos(ws, [22, 14, 30, 7, 12, 16, 16, 18, 40, 12])


def hoja_vehiculos(wb, evento, fichas, est):
    ws = wb.create_sheet("VEHICULOS")
    ws["A1"] = "CONTROL DE VEHÍCULOS, MATRÍCULAS Y APARCAMIENTO"
    ws["A1"].font = est.titulo
    c = calculos.control_vehiculos(evento, fichas)
    _cabecera(ws, 3, ["DÍA", "ARTISTA / EMPRESA", "CATEGORÍA", "TIPO", "MATRÍCULA", "REMOLQUE", "LARGO (m)", "CONDUCTOR",
                      "TELÉFONO", "LLEGADA", "SALIDA", "ZONA", "ACREDITADO", "NOTAS"], est)
    fila = 4
    for v in c["vehiculos"]:
        dia = v.dia or c["show_dia"].get(v.artista)
        _fila(ws, fila, [dia.strftime("%d/%m") if dia else "", v.artista, v.categoria, v.tipo, v.matricula or "FALTA",
                         v.remolque_matricula, v.largo_m, v.conductor, v.telefono,
                         f"{v.llegada:%H:%M}" if v.llegada else "", f"{v.salida:%H:%M}" if v.salida else "",
                         v.zona or "SIN ASIGNAR", "SÍ" if v.acreditado else "NO", v.notas])
        for col, malo in ((5, not v.matricula), (12, not v.zona), (13, not v.acreditado)):
            if malo:
                ws.cell(fila, col).font = Font(bold=True, color="C00000")
        fila += 1
    for p in c["pendientes"]:
        _fila(ws, fila, [p["dia"].strftime("%d/%m") if p["dia"] else "", p["artista"], "ARTISTA", p["tipo"],
                         f"POR REGISTRAR ({p['pedidos'] - p['registrados']})", "", "", "", "", "", "", "", "", "Según rider"])
        ws.cell(fila, 5).font = Font(bold=True, color="C00000")
        fila += 1
    fila += 1
    buses = calculos.sleeper_buses(evento, fichas)
    if buses:
        _cabecera(ws, fila, ["DÍA", "SLEEPER BUS", "CANT.", "CORRIENTE (SHORE POWER)", "MATRÍCULA", "ZONA"], est, sub=True)
        for b in buses:
            fila += 1
            _fila(ws, fila, [b["dia"].strftime("%d/%m") if b["dia"] else "", b["artista"], b["cantidad"],
                             b["corriente"], b["matricula"], b["zona"]])
        fila += 2
    if evento.zonas_aparcamiento:
        _cabecera(ws, fila, ["ZONA", "PLAZAS", "ADMITE", "OCUPACIÓN POR DÍA"], est, sub=True)
        for z in evento.zonas_aparcamiento:
            fila += 1
            occ = " · ".join(f"{d:%d/%m}: {n}" if d else f"{n}" for (d, zn), n in sorted(
                c["ocupacion"].items(), key=lambda x: str(x[0][0])) if zn == z.nombre)
            _fila(ws, fila, [z.nombre, z.plazas, ", ".join(z.admite) or "Todos", occ])
        fila += 2
    for av in c["avisos"]:
        ws.cell(fila, 1, "⚠ " + av).font = Font(color="C00000")
        fila += 1
    _anchos(ws, [8, 22, 14, 12, 14, 14, 9, 16, 14, 8, 8, 16, 10, 24])


def hoja_corrientes(wb, evento, fichas, est):
    ws = wb.create_sheet("CORRIENTES")
    ws["A1"] = "NECESIDADES ELÉCTRICAS POR DÍA (festival + bandas)"
    ws["A1"].font = est.titulo
    ws["A2"] = ("kVA = potencia instalada orientativa de las tomas, no consumo real. "
                "El dimensionado del grupo/acometida lo valida el instalador eléctrico.")
    fila = 4
    for dia in evento.dias():
        lineas = calculos.cuadro_corrientes(evento, fichas, dia)
        if not lineas:
            continue
        _cabecera(ws, fila, [f"{dia:%d/%m}", "TIPO", "CANT.", "USO", "QUIÉN", "kVA (orient.)"], est)
        fila += 1
        for l in lineas:
            _fila(ws, fila, [l.ubicacion, l.tipo, l.cantidad, l.uso, l.quien, l.kva])
            fila += 1
        r = calculos.resumen_corrientes(lineas)
        tipos = " · ".join(f"{n} x {t}" for t, n in r["por_tipo"].items())
        _cabecera(ws, fila, ["TOTAL", tipos, "", "", "", r["kva_instalado"]], est, sub=True)
        fila += 1
        if r["sin_dato"]:
            ws.cell(fila, 1, "Sin amperaje claro: " + "; ".join(r["sin_dato"])).font = Font(color="C00000")
            fila += 1
        fila += 1
    _anchos(ws, [12, 22, 8, 22, 26, 14])


def hoja_sugerencias(wb, evento, fichas, est):
    ws = wb.create_sheet("SUGERENCIAS", 0)
    ws["A1"] = "SUGERENCIAS DE MEJORA Y AVISOS"
    ws["A1"].font = est.titulo
    _cabecera(ws, 3, ["TIPO", "DÍA / BANDA", "SUGERENCIA"], est)
    fila = 4
    colores = {"CONFLICTO": "C00000", "RIESGO": "C55A11", "PENDIENTE": "7F6000", "AHORRO": "38761D", "MEJORA": "1F4E79"}
    for sg in calculos.sugerencias(evento, fichas):
        _fila(ws, fila, [sg.tipo, sg.ambito, sg.texto])
        ws.cell(fila, 1).font = Font(bold=True, color=colores.get(sg.tipo, "000000"))
        fila += 1
    if fila == 4:
        ws.cell(4, 1, "Sin sugerencias.")
    _anchos(ws, [12, 16, 110])


def hoja_ficha(wb, ficha: FichaBanda, est):
    nombre = "".join(ch for ch in ficha.artista if ch not in r"[]:*?/\\")[:28]
    ws = wb.create_sheet(nombre)
    ws["A1"] = f"{ficha.artista} · CHECKLIST TÉCNICO"
    ws["A1"].font = est.titulo
    ws["A2"] = f"Fuentes: {', '.join(ficha.archivos_fuente)}"
    fila = 4

    def seccion(titulo, filas):
        nonlocal fila
        _cabecera(ws, fila, [titulo, ""], est)
        fila += 1
        for k, v in filas:
            if v:
                _fila(ws, fila, [k, v])
                fila += 1
        fila += 1

    s, il, v = ficha.sonido, ficha.iluminacion, ficha.video
    seccion("0) DATOS", [("Formación", "\n".join(ficha.formacion)), ("Personas en gira", ficha.num_personas_gira),
                         ("Contactos", "\n".join(f"{c.rol}: {c.nombre or ''} {c.telefono or ''} {c.email or ''}"
                                                 for c in ficha.contactos)),
                         ("Versión rider", ficha.version_rider)])
    tp = ficha.tecnicos_propios
    seccion("TÉCNICOS PROPIOS", [(k, ("SÍ" if v else "NO") if v is not None else "?") for k, v in (
        ("FOH", tp.sonido_foh), ("Monitores", tp.monitores), ("Luces", tp.luces), ("Video", tp.video),
        ("Realización", tp.realizacion), ("Backline", tp.backline), ("RF", tp.radiofrecuencia),
        ("Stage manager", tp.stage_manager))] + [("Pide al festival", tp.notas)])
    seccion("1) ESCENARIO Y TARIMAS", [("Escenario mínimo", ficha.escenario_minimo),
                                       ("Tarimas (sets)", "\n".join(
                                           f"SET {i} · {t.uso.upper()}: {t.ancho_m:g} x {t.fondo_m:g} m"
                                           f"{f' x{t.cantidad}' if t.cantidad > 1 else ''} a "
                                           f"{f'{t.alto_cm:g} cm' if t.alto_cm else 'ALTURA PENDIENTE'}"
                                           f"{' con ruedas' if t.con_ruedas else ''} → "
                                           f"{calculos.modulos_tarima(t)} tarimas ({t.proveedor.lower()})"
                                           for i, t in enumerate(ficha.tarimas, 1))),
                                       ("Tiempos", ficha.tiempos)])
    seccion("2) SONIDO", [("Mesa FOH", s.mesa_foh and f"{s.mesa_foh.descripcion} ({s.mesa_foh.proveedor.lower()})"),
                          ("Mesa monitores", s.mesa_monitores and f"{s.mesa_monitores.descripcion} ({s.mesa_monitores.proveedor.lower()})"),
                          ("PA", s.sistema_pa), ("Monitores", "\n".join(f"{m.cantidad} x {m.tipo}" for m in s.monitores)),
                          ("Inalámbricos / IEM", "\n".join(f"{w.cantidad} x {w.tipo} {w.modelo or ''} {w.rango_frecuencias or ''}"
                                                           for w in s.inalambricos)),
                          ("Mangueras", "\n".join(s.mangueras_y_cableado)), ("Infra escenario", s.infra_escenario),
                          ("Otros", _items(s.otros))])
    seccion("3) ILUMINACIÓN", [("Show propio", "SÍ" if il.trae_show_propio else "NO"),
                               ("Mesa", il.mesa and il.mesa.descripcion), ("Equipos", _items(il.equipos)),
                               ("Floor pack", _items(il.floor_pack)), ("Rigging", "\n".join(il.rigging_puntos)),
                               ("Humo", _items(il.humo)), ("Seguimiento", il.seguimiento), ("Notas", il.notas)])
    seccion("4) VIDEO Y REALIZACIÓN", [("Pantallas", _items(v.pantallas)), ("Señal", "\n".join(v.senal)),
                                       ("Contenido", v.contenido), ("Cámaras", _items(v.realizacion_camaras)),
                                       ("Notas", v.notas)])
    seccion("5) BACKLINE", [("Backline", _items(ficha.backline))])
    seccion("6) SFX Y PIROTECNIA", [(f"{e.tipo}", f"{e.cantidad} x {e.descripcion} · {e.proveedor.lower()}"
                                     f"{' · ' + e.posicion if e.posicion else ''}{' · control ' + e.control if e.control else ''}"
                                     f"{' · opera ' + e.operador if e.operador else ''}"
                                     f"{chr(10) + 'Docs: ' + ', '.join(e.documentacion) if e.documentacion else ''}")
                                    for e in ficha.sfx])
    seccion("7) CORRIENTE", [("Acometidas", "\n".join(f"{c.cantidad} x {c.tipo} · {c.uso} · {c.ubicacion or ''}"
                                                      for c in ficha.corriente))])
    seccion("8) LOGÍSTICA Y HOSPITALIDAD", [("Vehículos (rider)", "\n".join(
        f"{v.cantidad} x {'sleeper bus' if v.tipo == 'NIGHTLINER' else v.tipo.lower()}"
        + (f" ({v.descripcion})" if v.descripcion else "")
        + (f" · corriente {v.corriente_tipo or 'sin especificar'}" if v.necesita_corriente else "")
        for v in ficha.vehiculos)),
                                            ("Logística", ficha.logistica), ("Hospitalidad", ficha.hospitalidad_resumen)])
    seccion("9) PETICIONES Y PENDIENTES", [("Peticiones", "\n".join(("❗ " if p.critica else "") + p.descripcion
                                                                    for p in ficha.peticiones_especiales)),
                                           ("Pendiente", "\n".join(ficha.dudas_y_pendientes))])
    if s.input_list:
        _cabecera(ws, fila, ["INPUT LIST", "", "", "", ""], est)
        _cabecera(ws, fila + 1, ["CH", "FUENTE", "MICRO / DI", "PIE", "NOTAS"], est, sub=True)
        fila += 2
        for c in s.input_list:
            _fila(ws, fila, [c.numero, c.fuente, c.micro_di, c.pie, c.notas])
            fila += 1
    _anchos(ws, [24, 60, 22, 14, 30])


def generar_excel(evento: Evento, fichas: dict[str, FichaBanda], destino: Path) -> Path:
    est = Estilo(evento)
    wb = Workbook()
    wb.remove(wb.active)
    hoja_horarios(wb, evento, est)
    hoja_tecnica(wb, evento, fichas, est)
    hoja_convivencia(wb, evento, fichas, est)
    hoja_tarimas(wb, evento, fichas, est)
    hoja_necesidades(wb, evento, fichas, est)
    hoja_sfx(wb, evento, fichas, est)
    hoja_corrientes(wb, evento, fichas, est)
    hoja_vehiculos(wb, evento, fichas, est)
    hoja_cargas(wb, evento, est)
    hoja_gastos(wb, evento, est)
    for f in fichas.values():
        hoja_ficha(wb, f, est)
    hoja_sugerencias(wb, evento, fichas, est)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino
