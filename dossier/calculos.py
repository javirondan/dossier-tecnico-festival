"""Cálculos: tarimas y estiba, horarios, cargas y gastos, necesidades vs dotación."""
from __future__ import annotations

import datetime as dt
import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field

from .evento import Cargas, Evento, Show
from .modelos import FichaBanda, ItemEquipo, Tarima

# Las madrugadas (antes de las 8:00) cuentan como parte de la noche anterior.
CORTE_NOCHE = dt.time(8, 0)


def minutos(t: dt.time | None) -> int | None:
    if t is None:
        return None
    m = t.hour * 60 + t.minute
    return m + 24 * 60 if t < CORTE_NOCHE else m


# ---------------------------------------------------------------- tarimas

@dataclass
class TarimaCalculada:
    """Un set de tarimas de una banda, desglosado en tarimas estándar."""
    artista: str
    set_n: int
    tarima: Tarima
    modulos: int  # tarimas estándar necesarias para ese set (x cantidad)
    texto: str     # formato de la hoja TECNICA: 3x2x40

    @property
    def altura(self) -> str:
        return f"{self.tarima.alto_cm:g} cm" if self.tarima.alto_cm else "SIN ALTURA"

    @property
    def descripcion(self) -> str:
        return (f"SET {self.set_n} · {self.tarima.uso.upper()}: {self.texto} → {self.modulos} tarimas "
                f"a {self.altura}" + (" con ruedas" if self.tarima.con_ruedas else ""))


def modulos_tarima(t: Tarima, modulo: tuple[float, float] = (2.0, 1.0)) -> int:
    """Tarimas estándar necesarias para un riser, probando las dos orientaciones."""
    a, b = modulo
    op1 = math.ceil(round(t.ancho_m / a, 3)) * math.ceil(round(t.fondo_m / b, 3))
    op2 = math.ceil(round(t.ancho_m / b, 3)) * math.ceil(round(t.fondo_m / a, 3))
    return min(op1, op2) * t.cantidad


def texto_tarima(t: Tarima) -> str:
    def f(x: float) -> str:
        return f"{x:g}"
    alto = f"x{f(t.alto_cm)}" if t.alto_cm else ""
    pre = f"{t.cantidad} x " if t.cantidad > 1 else ""
    return f"{pre}{f(t.ancho_m)}x{f(t.fondo_m)}{alto}"


def tarimas_por_banda(fichas: dict[str, FichaBanda], modulo=(2.0, 1.0)) -> dict[str, list[TarimaCalculada]]:
    res = {}
    for artista, ficha in fichas.items():
        sets = [t for t in ficha.tarimas if t.proveedor != "ARTISTA"]
        res[artista] = [TarimaCalculada(artista, i, t, modulos_tarima(t, modulo), texto_tarima(t))
                        for i, t in enumerate(sets, 1)]
    return res


@dataclass
class PlanTarimasDia:
    dia: dt.date
    escenario: str
    orden: list[str]
    por_banda: dict[str, int]
    maximo_simultaneo: int          # en escena + siguiente montado en laterales
    total_si_todo_premontado: int   # si todos los risers se montan a la vez sobre ruedas
    estiba: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    sets: dict[str, list[TarimaCalculada]] = field(default_factory=dict)
    por_altura: dict[str, int] = field(default_factory=dict)  # tarimas (patas) por altura en el peor cambio


def plan_tarimas(evento: Evento, fichas: dict[str, FichaBanda]) -> list[PlanTarimasDia]:
    calc = tarimas_por_banda(fichas, evento.tarima_modulo)
    planes = []
    for dia in evento.dias():
        por_escenario: dict[str, list[Show]] = defaultdict(list)
        for s in evento.shows_del_dia(dia):
            por_escenario[s.escenario].append(s)
        for escenario, shows in por_escenario.items():
            shows.sort(key=lambda s: minutos(s.show_inicio) or 0)
            orden = [s.artista for s in shows]
            n = {a: sum(c.modulos for c in calc.get(a, [])) for a in orden}
            pares = [n[orden[i]] + n[orden[i + 1]] for i in range(len(orden) - 1)] or [max(n.values(), default=0)]
            plan = PlanTarimasDia(dia, escenario, orden, n, max(pares), sum(n.values()),
                                  sets={a: calc.get(a, []) for a in orden})
            plan.por_altura = alturas_peor_cambio(orden, calc)
            # Estiba: lo último en tocar va al fondo; lo primero, más accesible.
            # El cabeza de cartel suele montar primero (prueba primero) y tocar el último.
            capa = 0
            for a in reversed(orden):
                if n[a]:
                    capa += 1
                    i = capa
                    risers = ", ".join(f"{c.tarima.uso} {c.texto}" for c in calc[a])
                    plan.estiba.append(f"Capa {i} (desde el fondo): {a} — {n[a]} tarimas ({risers})")
            sin_alto = [f"{a}: {c.texto}" for a in orden for c in calc.get(a, []) if not c.tarima.alto_cm]
            if sin_alto:
                plan.avisos.append("Falta la altura de: " + "; ".join(sin_alto))
            sin_ficha = [a for a in orden if a not in fichas]
            if sin_ficha:
                plan.avisos.append("Sin ficha de rider: " + ", ".join(sin_ficha))
            if evento.tarimas_disponibles is not None and plan.maximo_simultaneo > evento.tarimas_disponibles:
                plan.avisos.append(f"Se necesitan {plan.maximo_simultaneo} tarimas en los cambios y hay "
                                   f"{evento.tarimas_disponibles}")
            planes.append(plan)
    return planes


def alturas_por_banda(sets: list[TarimaCalculada]) -> dict[str, int]:
    res: dict[str, int] = defaultdict(int)
    for c in sets:
        res[c.altura] += c.modulos
    return dict(res)


def alturas_peor_cambio(orden: list[str], calc: dict[str, list[TarimaCalculada]]) -> dict[str, int]:
    """Juegos de patas por altura que hacen falta a la vez (banda en escena + la siguiente)."""
    if not orden:
        return {}
    grupos = [orden[i:i + 2] for i in range(max(len(orden) - 1, 1))]
    total: dict[str, int] = {}
    for g in grupos:
        acum: dict[str, int] = defaultdict(int)
        for a in g:
            for alt, n in alturas_por_banda(calc.get(a, [])).items():
                acum[alt] += n
        for alt, n in acum.items():
            total[alt] = max(total.get(alt, 0), n)
    return dict(sorted(total.items()))


# ---------------------------------------------------------------- horarios

def revisar_horarios(evento: Evento, cambio_minimo: int = 20) -> list[str]:
    avisos = []
    for dia in evento.dias():
        por_escenario: dict[str, list[Show]] = defaultdict(list)
        for s in evento.shows_del_dia(dia):
            por_escenario[s.escenario].append(s)
        for escenario, shows in por_escenario.items():
            def rango(s, ini, fin):
                a, b = minutos(getattr(s, ini)), minutos(getattr(s, fin))
                return (a, b) if a is not None and b is not None else None
            for tipo, ini, fin in (("pruebas", "prueba_inicio", "prueba_fin"), ("shows", "show_inicio", "show_fin")):
                rs = sorted((r, s.artista) for s in shows if (r := rango(s, ini, fin)))
                for (r1, a1), (r2, a2) in zip(rs, rs[1:]):
                    if r2[0] < r1[1]:
                        avisos.append(f"{dia:%d/%m} {escenario}: se solapan {tipo} de {a1} y {a2}")
                    elif tipo == "shows" and r2[0] - r1[1] < cambio_minimo:
                        avisos.append(f"{dia:%d/%m} {escenario}: cambio de {r2[0] - r1[1]} min entre {a1} y {a2}")
            for s in shows:
                if s.prueba_inicio is None and s.show_inicio is not None:
                    avisos.append(f"{dia:%d/%m} {escenario}: {s.artista} sin hora de prueba")
    return avisos


# ---------------------------------------------------------------- cargas y gastos

def horas_tramos(tramos) -> float:
    total = 0
    for t in tramos:
        a, b = t.entrada.hour * 60 + t.entrada.minute, t.salida.hour * 60 + t.salida.minute
        total += (b - a) if b > a else (b + 24 * 60 - a)
    return total / 60


@dataclass
class ResumenCargas:
    carga: Cargas
    horas_persona: float
    total_horas: float
    coste: float
    total_horas_real: float | None
    coste_real: float | None


def resumir_cargas(evento: Evento) -> list[ResumenCargas]:
    res = []
    for c in evento.cargas:
        h = horas_tramos(c.tramos)
        th = h * c.personas
        if c.tramos_real or c.personas_real:
            hr = horas_tramos(c.tramos_real or c.tramos) * (c.personas_real or c.personas)
            cr = hr * evento.tarifa_carga_hora
        else:
            hr = cr = None
        res.append(ResumenCargas(c, h, th, th * evento.tarifa_carga_hora, hr, cr))
    return res


def gastos_por_dia(evento: Evento) -> dict[str, dict[str, float]]:
    """{día: {categoría: importe}}; las cargas entran como CARGAS (real si existe)."""
    tabla: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for g in evento.gastos:
        clave = g.dia.isoformat() if g.dia else "GENERAL"
        tabla[clave][g.categoria] += g.importe
    for r in resumir_cargas(evento):
        tabla[r.carga.dia.isoformat()]["CARGAS"] += r.coste_real if r.coste_real is not None else r.coste
    return {d: dict(c) for d, c in sorted(tabla.items())}


# ---------------------------------------------------------------- dotación

def _normalizar(s: str) -> set[str]:
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z0-9]+", s) if len(w) > 2 or w.isdigit()}


def cubierto_por_dotacion(item: ItemEquipo | str, evento: Evento) -> str | None:
    """Devuelve el item de dotación que parece cubrir la petición, o None."""
    texto = item if isinstance(item, str) else item.descripcion
    palabras = _normalizar(texto)
    mejor, puntos = None, 0
    for d in evento.dotacion:
        comunes = len(palabras & _normalizar(d.descripcion))
        if comunes > puntos:
            mejor, puntos = d, comunes
    return f"{mejor.descripcion} ({mejor.cantidad})" if mejor and puntos >= 1 else None


def necesidades_vs_dotacion(ficha: FichaBanda, evento: Evento) -> list[dict]:
    """Lista de lo que la banda pide al festival y si la dotación parece cubrirlo."""
    filas = []

    def add(categoria, item: ItemEquipo):
        if item.proveedor in ("FESTIVAL", "PENDIENTE"):
            cubre = cubierto_por_dotacion(item, evento)
            filas.append({"categoria": categoria, "pide": f"{item.cantidad} x {item.descripcion}",
                          "proveedor": item.proveedor, "dotacion": cubre or "",
                          "estado": "REVISAR" if cubre else "POSIBLE EXTRA"})

    s = ficha.sonido
    for it in filter(None, [s.mesa_foh, s.mesa_monitores]):
        add("SONIDO", it)
    for it in s.otros:
        add("SONIDO", it)
    for m in s.monitores:
        add("SONIDO", ItemEquipo(descripcion=m.tipo, cantidad=m.cantidad, proveedor="FESTIVAL"))
    for w in s.inalambricos:
        add("SONIDO", ItemEquipo(descripcion=f"{w.tipo} {w.modelo or ''}".strip(), cantidad=w.cantidad,
                                 proveedor=w.proveedor))
    il = ficha.iluminacion
    for it in [*filter(None, [il.mesa]), *il.equipos, *il.floor_pack, *il.humo]:
        add("LUCES", it)
    for it in [*ficha.video.pantallas, *ficha.video.realizacion_camaras]:
        add("VIDEO", it)
    for it in ficha.backline:
        add("BACKLINE", it)
    for it in ficha.sfx:
        add("SFX", ItemEquipo(descripcion=f"{it.tipo} {it.descripcion}", cantidad=it.cantidad, proveedor=it.proveedor))
    return filas


# ---------------------------------------------------------------- corrientes

# Potencia aparente orientativa por toma (trifásica 400 V salvo 16A schuko a 230 V).
KVA_POR_TIPO = {"16": 3.7, "32": 22.2, "63": 43.6, "125": 86.6, "250": 173.2, "400": 277.1}


def kva_toma(tipo: str) -> float | None:
    t = tipo.upper()
    m = re.search(r"(\d{2,3})\s*A", t)
    if not m:
        return None
    amp = m.group(1)
    if amp == "16" and ("TRI" in t or "CEE" in t and "5P" in t):
        return 11.1
    return KVA_POR_TIPO.get(amp)


@dataclass
class LineaCorriente:
    ubicacion: str
    tipo: str
    cantidad: int
    uso: str
    quien: str  # proveedor del festival o artista
    kva: float | None


def _ubic(u: str | None) -> str:
    u = (u or "ESCENARIO").upper().strip()
    alias = {"STAGE LEFT": "SL", "STAGE RIGHT": "SR", "IZQUIERDA": "SL", "DERECHA": "SR",
             "CENTER": "CENTRO", "UPSTAGE": "TRASERA", "BACKSTAGE": "TRASERA"}
    return alias.get(u, u)


def cuadro_corrientes(evento: Evento, fichas: dict[str, FichaBanda], dia: dt.date) -> list[LineaCorriente]:
    """Todas las acometidas del día: proveedor técnico del festival + bandas que tocan ese día."""
    lineas = []
    for a in evento.corrientes_festival:
        if not a.dias or dia in a.dias:
            k = kva_toma(a.tipo)
            lineas.append(LineaCorriente(_ubic(a.ubicacion), a.tipo, a.cantidad, a.uso, a.proveedor,
                                         k * a.cantidad if k else None))
    # Sleeper bus / vehículos con shore power: los registrados mandan; si no, lo que dice el rider.
    con_registro = set()
    for v in evento.vehiculos:
        vdia = v.dia or next((s.dia for s in evento.shows if s.artista == v.artista), None)
        if vdia == dia and v.corriente_tipo:
            con_registro.add(v.artista)
            k = kva_toma(v.corriente_tipo)
            lineas.append(LineaCorriente(f"PARKING {v.zona or 'SIN ZONA'}", v.corriente_tipo, 1,
                                         f"{v.tipo} {v.matricula or ''}".strip(), v.artista, k))
    for s in evento.shows_del_dia(dia):
        f = fichas.get(s.artista)
        if f and s.artista not in con_registro:
            for vr in f.vehiculos:
                if vr.necesita_corriente:
                    tipo = vr.corriente_tipo or "SIN ESPECIFICAR"
                    k = kva_toma(tipo)
                    lineas.append(LineaCorriente("PARKING", tipo, vr.cantidad, f"{vr.tipo} (shore power)", s.artista,
                                                 k * vr.cantidad if k else None))
        for c in (f.corriente if f else []):
            k = kva_toma(c.tipo)
            lineas.append(LineaCorriente(_ubic(c.ubicacion), c.tipo, c.cantidad, c.uso, s.artista,
                                         k * c.cantidad if k else None))
    return sorted(lineas, key=lambda l: (l.ubicacion, l.quien))


def resumen_corrientes(lineas: list[LineaCorriente]) -> dict:
    por_tipo: dict[str, int] = defaultdict(int)
    for l in lineas:
        m = re.search(r"(POWERLOCK|\d{2,3}\s*A)", l.tipo.upper())
        por_tipo[m.group(1).replace(" ", "") if m else l.tipo] += l.cantidad
    kva = sum(l.kva for l in lineas if l.kva)
    sin_dato = [f"{l.quien}: {l.tipo}" for l in lineas if l.kva is None]
    return {"por_tipo": dict(sorted(por_tipo.items())), "kva_instalado": round(kva, 1), "sin_dato": sin_dato}


# ---------------------------------------------------------------- convivencia de bandas en un día

def _quien(item) -> str:
    if item is None:
        return "?"
    return {"FESTIVAL": "Festival", "ARTISTA": "PROPIA", "PENDIENTE": "?", "NO_APLICA": "-"}[item.proveedor]


def _si(v: bool | None) -> str:
    return "SÍ" if v else ("NO" if v is False else "?")


COLUMNAS_CONVIVENCIA = ["Consola FOH", "Consola MON", "Consola luces", "Media server", "Mangueras de señal",
                        "Téc. FOH", "Téc. MON", "Téc. luces", "Téc. video", "Téc. realización", "Téc. RF"]


def convivencia_dia(evento: Evento, fichas: dict[str, FichaBanda], dia: dt.date) -> dict:
    """Quién trae consolas y técnicos, y qué mangueras hacen falta, para todas las bandas del día."""
    filas, avisos = [], []
    for esc in sorted({s.escenario for s in evento.shows_del_dia(dia)}):
        shows = sorted((s for s in evento.shows_del_dia(dia) if s.escenario == esc),
                       key=lambda s: minutos(s.show_inicio) or 0)
        propias = {"FOH": [], "MON": [], "LUCES": []}
        for s in shows:
            f = fichas.get(s.artista)
            if not f:
                filas.append({"escenario": esc, "artista": s.artista, "valores": ["SIN RIDER"] + [""] * 10})
                continue
            so, il, tp = f.sonido, f.iluminacion, f.tecnicos_propios
            server = next((p for p in f.video.pantallas if "server" in p.descripcion.lower()
                           or "resolume" in p.descripcion.lower()), None)
            vals = [_quien(so.mesa_foh), _quien(so.mesa_monitores), _quien(il.mesa),
                    _quien(server) if server else "-", "\n".join(so.mangueras_y_cableado),
                    _si(tp.sonido_foh), _si(tp.monitores), _si(tp.luces), _si(tp.video),
                    _si(tp.realizacion), _si(tp.radiofrecuencia)]
            filas.append({"escenario": esc, "artista": s.artista, "valores": vals})
            for k, it in (("FOH", so.mesa_foh), ("MON", so.mesa_monitores), ("LUCES", il.mesa)):
                if it and it.proveedor == "ARTISTA":
                    propias[k].append(f"{s.artista} ({it.descripcion})")
            if tp.sonido_foh is False and so.mesa_foh and so.mesa_foh.proveedor == "ARTISTA":
                avisos.append(f"{esc}: {s.artista} trae consola FOH pero no técnico de FOH")
        for k, lista in propias.items():
            if len(lista) > 0 and len(shows) > 1:
                avisos.append(f"{esc}: {len(lista)} consola(s) {k} propias además de la del festival: "
                              + "; ".join(lista) + " → prever espacio, corriente y patch/split")
    return {"filas": filas, "avisos": avisos}


# ---------------------------------------------------------------- SFX y pirotecnia

PIRO = {"PIROTECNIA", "LLAMAS"}
DOC_PIRO = ["Empresa pirotécnica autorizada / carnet de experto (shooter)", "Plan de seguridad y prevención",
            "Fichas de seguridad (MSDS) e ignifugación", "Seguro de responsabilidad civil",
            "Comunicación / autorización a Ayuntamiento, bomberos y seguridad del recinto"]


def sfx_dia(evento: Evento, fichas: dict[str, FichaBanda], dia: dt.date) -> dict:
    filas, avisos = [], []
    for s in evento.shows_del_dia(dia):
        f = fichas.get(s.artista)
        for e in (f.sfx if f else []):
            filas.append({"artista": s.artista, "escenario": s.escenario, "efecto": e})
            if e.tipo in PIRO:
                faltan = [d for d in DOC_PIRO if not any(w in " ".join(e.documentacion).lower()
                                                         for w in d.lower().split()[:2])]
                avisos.append(f"{s.artista}: {e.descripcion} ({e.tipo.lower()}) → pedir/confirmar: "
                              + "; ".join(faltan or ["documentación aportada, revisar vigencia"]))
            if e.proveedor == "PENDIENTE":
                avisos.append(f"{s.artista}: no está claro quién aporta {e.descripcion}")
            if e.tipo == "CO2" and not e.control:
                avisos.append(f"{s.artista}: CO2 sin definir control (DMX/manual) ni botellas")
    return {"filas": filas, "avisos": avisos}


# ---------------------------------------------------------------- sugerencias de mejora

@dataclass
class Sugerencia:
    tipo: str        # AHORRO, RIESGO, CONFLICTO, PENDIENTE, MEJORA
    ambito: str      # día / banda
    texto: str


def _backline_comun(fichas: list[FichaBanda]) -> list[str]:
    vistos: dict[str, list[str]] = defaultdict(list)
    claves = {"bateria": ["bater", "drum kit", "drumkit"], "amp bajo": ["ampeg", "bass amp", "ampli bajo",
              "cabezal bajo"], "amp guitarra": ["jcm", "twin", "ac30", "guitar amp", "ampli guitarra"],
              "teclado/piano": ["nord", "piano", "teclado", "keyboard"], "dj": ["cdj", "djm"]}
    for f in fichas:
        for it in f.backline:
            if it.proveedor == "ARTISTA":
                continue
            d = it.descripcion.lower()
            for k, pal in claves.items():
                if any(p in d for p in pal):
                    vistos[k].append(f.artista)
    return [f"{k}: {', '.join(sorted(set(v)))}" for k, v in vistos.items() if len(set(v)) > 1]


def sugerencias(evento: Evento, fichas: dict[str, FichaBanda]) -> list[Sugerencia]:
    res: list[Sugerencia] = []
    add = lambda t, a, x: res.append(Sugerencia(t, a, x))
    planes = {(p.dia, p.escenario): p for p in plan_tarimas(evento, fichas)}
    for dia in evento.dias():
        shows = evento.shows_del_dia(dia)
        if not shows:
            continue
        etq = f"{dia:%d/%m}"
        fs = [fichas[s.artista] for s in shows if s.artista in fichas]
        # Backline compartible
        for linea in _backline_comun(fs):
            add("AHORRO", etq, f"Backline que piden varias bandas el mismo día ({linea}): proponer backline "
                               "compartido con cambio de parches/platos y pedir un solo alquiler")
        # Tarimas: premontar sobre ruedas si caben
        for (d, esc), p in planes.items():
            if d != dia or len(p.orden) < 2:
                continue
            if evento.tarimas_disponibles and p.total_si_todo_premontado <= evento.tarimas_disponibles:
                add("MEJORA", etq, f"{esc}: hay tarimas para premontar todos los sets sobre ruedas "
                                   f"({p.total_si_todo_premontado} de {evento.tarimas_disponibles}); acorta los cambios")
            alturas = [k for k in p.por_altura if k != "SIN ALTURA"]
            if len(alturas) > 2:
                add("MEJORA", etq, f"{esc}: se usan {len(alturas)} alturas distintas ({', '.join(alturas)}); "
                                   "unificarlas reduce juegos de patas y tiempo de cambio")
        # Frecuencias: varias bandas con inalámbricos el mismo día
        con_rf = [f for f in fs if f.sonido.inalambricos]
        n_canales = sum(w.cantidad for f in con_rf for w in f.sonido.inalambricos)
        if len(con_rf) > 1:
            add("RIESGO", etq, f"{len(con_rf)} bandas con inalámbricos/IEM ({n_canales} canales en total): "
                               "hacer coordinación RF conjunta antes del día y reservar rangos por banda")
        # Consolas propias en días con varias bandas
        propias = [f.artista for f in fs if any(it and it.proveedor == "ARTISTA" for it in
                                                (f.sonido.mesa_foh, f.sonido.mesa_monitores, f.iluminacion.mesa))]
        if propias and len(shows) > 1:
            add("RIESGO", etq, f"Consolas propias ({', '.join(propias)}) en día compartido: definir split o "
                               "patch, espacio en FOH/SL y que la banda con consola propia pruebe primero")
        # Cambios cortos con show propio
        pares = []
        for esc in sorted({s.escenario for s in shows}):
            orden = sorted((s for s in shows if s.escenario == esc), key=lambda s: minutos(s.show_inicio) or 0)
            pares += list(zip(orden, orden[1:]))
        for a, b in pares:
            if a.show_fin and b.show_inicio:
                gap = minutos(b.show_inicio) - minutos(a.show_fin)
                fb = fichas.get(b.artista)
                if fb and (fb.iluminacion.trae_show_propio or fb.sonido.mesa_foh and fb.sonido.mesa_foh.proveedor == "ARTISTA") and gap < 30:
                    add("CONFLICTO", etq, f"Solo {gap} min de cambio antes de {b.artista}, que trae show/consola "
                                          "propia: dejar line check hecho en la prueba o alargar el cambio")
    # Por banda
    for art, f in fichas.items():
        if any(t.proveedor != "ARTISTA" and not t.alto_cm for t in f.tarimas):
            add("PENDIENTE", art, "Pedir la altura de los sets de tarimas")
        if f.tecnicos_propios.radiofrecuencia is False and f.sonido.inalambricos:
            add("PENDIENTE", art, "Pide técnico de RF al festival: confirmarlo con el proveedor de sonido")
        if f.sonido.mesa_foh and f.sonido.mesa_foh.proveedor == "ARTISTA" and not f.sonido.mangueras_y_cableado:
            add("PENDIENTE", art, "Trae consola FOH y no dice qué manguera de señal necesita")
        if any(e.tipo in PIRO for e in f.sfx):
            add("RIESGO", art, "Lleva pirotecnia o llamas: pedir documentación con al menos 15 días y avisar al recinto")
        if f.version_rider and any(str(y) in f.version_rider for y in range(2015, evento.edicion - 1)):
            add("PENDIENTE", art, f"Rider antiguo ({f.version_rider}): pedir la versión actual")
    # Cargas y gastos
    for r in resumir_cargas(evento):
        if r.coste_real is not None and r.coste_real > r.coste * 1.1:
            add("AHORRO", f"{r.carga.dia:%d/%m}", f"Cargas de {r.carga.concepto}: {r.coste_real - r.coste:.0f} € por "
                                                   "encima de lo previsto; revisar tramos con la banda")
    extras = defaultdict(float)
    for g in evento.gastos:
        if g.categoria == "EXTRAS" and g.artista:
            extras[g.artista] += g.importe
    for art, imp in extras.items():
        if imp >= 2000:
            add("AHORRO", art, f"{imp:.0f} € en extras: negociar que parte entre en caché/rider o pedir la "
                               "dotación de esa banda en el presupuesto base del proveedor")
    # Coste de cargas: ¿agrupar turnos?
    dias_cortos = [r for r in resumir_cargas(evento) if r.horas_persona < 4]
    if len(dias_cortos) >= 2:
        add("AHORRO", "Evento", "Varios días con turnos de carga cortos: revisar si el convenio cobra mínimo de "
                                "horas y agrupar cargas de bandas del mismo día")
    for av in control_vehiculos(evento, fichas)["avisos"]:
        if "zona" in av.lower() and "plazas" in av.lower() or "no admite" in av:
            add("CONFLICTO", "Vehículos", av)
    orden_tipo = {"CONFLICTO": 0, "RIESGO": 1, "PENDIENTE": 2, "AHORRO": 3, "MEJORA": 4}
    return sorted(res, key=lambda x: (orden_tipo.get(x.tipo, 9), x.ambito))


# ---------------------------------------------------------------- vehículos

def control_vehiculos(evento: Evento, fichas: dict[str, FichaBanda]) -> dict:
    """Cruza lo que dicen los riders con los vehículos registrados (matrículas, zona, horarios)."""
    avisos: list[str] = []
    show_dia = {s.artista: s.dia for s in evento.shows}
    registrados = defaultdict(list)
    for v in evento.vehiculos:
        registrados[v.artista].append(v)
        nombre = f"{v.artista} {v.tipo}" + (f" {v.matricula}" if v.matricula else "")
        if not v.matricula:
            avisos.append(f"{nombre}: falta matrícula")
        if v.tipo.upper() in ("TRAILER", "CAMION") and not v.remolque_matricula and v.tipo.upper() == "TRAILER":
            avisos.append(f"{nombre}: falta matrícula del remolque")
        if not v.zona:
            avisos.append(f"{nombre}: sin zona de aparcamiento asignada")
        if not v.acreditado:
            avisos.append(f"{nombre}: pendiente de acreditar")
    # Lo que pide el rider vs lo registrado
    pendientes = []
    for art, f in fichas.items():
        pedidos = defaultdict(int)
        for vr in f.vehiculos:
            pedidos[vr.tipo] += vr.cantidad
            if vr.necesita_corriente:
                avisos.append(f"{art}: {vr.tipo.lower()} necesita corriente (shore power"
                              + (f" {vr.corriente_tipo}" if vr.corriente_tipo else ", falta saber amperaje y fases")
                              + ") → aparcarlo en zona con toma")
        reg = defaultdict(int)
        for v in registrados.get(art, []):
            reg[v.tipo.upper()] += 1
        for tipo, n in pedidos.items():
            if reg[tipo] < n:
                pendientes.append({"artista": art, "dia": show_dia.get(art), "tipo": tipo, "pedidos": n,
                                   "registrados": reg[tipo]})
                avisos.append(f"{art}: el rider dice {n} {tipo.lower()} y hay {reg[tipo]} registrados")
    # Ocupación de zonas por día
    ocupacion: dict[tuple, int] = defaultdict(int)
    for v in evento.vehiculos:
        if v.zona:
            ocupacion[(v.dia or show_dia.get(v.artista), v.zona)] += 1
    zonas = {z.nombre: z for z in evento.zonas_aparcamiento}
    for (dia, zona), n in sorted(ocupacion.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        z = zonas.get(zona)
        if z is None:
            avisos.append(f"Zona '{zona}' no definida en zonas_aparcamiento")
        elif z.plazas and n > z.plazas:
            avisos.append(f"{dia:%d/%m} zona {zona}: {n} vehículos para {z.plazas} plazas" if dia else
                          f"Zona {zona}: {n} vehículos para {z.plazas} plazas")
    for v in evento.vehiculos:
        z = zonas.get(v.zona or "")
        if z and z.admite and v.tipo.upper() not in [t.upper() for t in z.admite]:
            avisos.append(f"{v.artista} {v.tipo} {v.matricula or ''}: la zona {z.nombre} no admite {v.tipo.lower()}")
    return {"vehiculos": sorted(evento.vehiculos, key=lambda v: (str(v.dia or show_dia.get(v.artista)), v.artista)),
            "pendientes": pendientes, "ocupacion": dict(ocupacion), "avisos": avisos, "show_dia": show_dia}



def sleeper_buses(evento: Evento, fichas: dict[str, FichaBanda]) -> list[dict]:
    """Bandas con sleeper bus / nightliner, con su necesidad de corriente."""
    res = []
    show_dia = {s.artista: s.dia for s in evento.shows}
    for art, f in fichas.items():
        for vr in f.vehiculos:
            if vr.tipo == "NIGHTLINER":
                reg = [v for v in evento.vehiculos if v.artista == art and v.tipo.upper() in ("NIGHTLINER", "SLEEPER BUS")]
                res.append({"artista": art, "dia": show_dia.get(art), "cantidad": vr.cantidad,
                            "corriente": (reg[0].corriente_tipo if reg and reg[0].corriente_tipo else vr.corriente_tipo)
                            or ("SÍ, sin especificar" if vr.necesita_corriente else "NO / no lo indica"),
                            "matricula": ", ".join(v.matricula or "FALTA" for v in reg) or "SIN REGISTRAR",
                            "zona": ", ".join(v.zona or "SIN ZONA" for v in reg) or ""})
    return sorted(res, key=lambda x: (str(x["dia"]), x["artista"]))
