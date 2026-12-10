"""Configuración de un evento (festival + edición) en un archivo YAML."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field


class Tema(BaseModel):
    """Estética de la edición (sale de la carpeta ARTE / redes del festival)."""
    color_primario: str = "#1d1d1b"
    color_secundario: str = "#e30613"
    color_fondo: str = "#ffffff"
    color_texto: str = "#1d1d1b"
    tipografia: str = "Helvetica, Arial, sans-serif"
    logo: Optional[str] = Field(None, description="Ruta al logo de la edición")


class Show(BaseModel):
    artista: str
    dia: dt.date
    escenario: str = "PRINCIPAL"
    llegada: Optional[dt.time] = None
    prueba_inicio: Optional[dt.time] = None
    prueba_fin: Optional[dt.time] = None
    show_inicio: Optional[dt.time] = None
    show_fin: Optional[dt.time] = None
    carpeta_riders: Optional[str] = None
    notas: Optional[str] = None


class TramoCarga(BaseModel):
    entrada: dt.time
    salida: dt.time


class Cargas(BaseModel):
    """Cargadores de un día: previsión y real, como la hoja CARGAS."""
    dia: dt.date
    concepto: str
    personas: int
    tramos: list[TramoCarga]
    personas_real: Optional[int] = None
    tramos_real: list[TramoCarga] = []


class Gasto(BaseModel):
    dia: Optional[dt.date] = Field(None, description="Vacío = gasto de todo el evento")
    proveedor: str
    concepto: str
    categoria: str = Field("EQUIPOS", description="EQUIPOS, CARGAS, ALQUILERES, EXTRAS, ESTRUCTURA...")
    importe: float
    artista: Optional[str] = None


class Acometida(BaseModel):
    """Toma eléctrica que necesita el proveedor técnico del festival (sonido, luces, video)."""
    proveedor: str = Field(description="Empresa: p.ej. la empresa de sonido del festival")
    uso: str = Field(description="SONIDO, MONITORES, LUCES, VIDEO, MOTORES, FOH...")
    tipo: str = Field(description="16A, 32A, 63A, 125A, POWERLOCK 400A...")
    cantidad: int = 1
    ubicacion: str = Field("ESCENARIO", description="SL, SR, CENTRO, TRASERA, FOH...")
    dias: list[dt.date] = Field([], description="Vacío = todos los días")


class ZonaAparcamiento(BaseModel):
    nombre: str
    plazas: int
    admite: list[str] = Field([], description="Tipos admitidos (TRAILER, NIGHTLINER...). Vacío = todos")
    notas: Optional[str] = None


class Vehiculo(BaseModel):
    """Control real de vehículos: lo que llega al recinto."""
    artista: str = Field(description="Artista, empresa local o proveedor")
    categoria: str = Field("ARTISTA", description="ARTISTA, TECNICO_LOCAL, PROVEEDOR, PRODUCCION")
    tipo: str = Field(description="TURISMO, FURGONETA, CAMION, TRAILER, NIGHTLINER, SPLITTER...")
    matricula: Optional[str] = None
    remolque_matricula: Optional[str] = None
    largo_m: Optional[float] = None
    conductor: Optional[str] = None
    telefono: Optional[str] = None
    dia: Optional[dt.date] = None
    llegada: Optional[dt.time] = None
    salida: Optional[dt.time] = None
    zona: Optional[str] = Field(None, description="Zona de aparcamiento asignada")
    corriente_tipo: Optional[str] = Field(None, description="Shore power del sleeper bus: '32A trifásica'...")
    acreditado: bool = False
    notas: Optional[str] = None


class ItemDotacion(BaseModel):
    categoria: str
    descripcion: str
    cantidad: int = 1


class Evento(BaseModel):
    festival: str
    edicion: int
    ciudad: Optional[str] = None
    recinto: Optional[str] = None
    coordinador: Optional[str] = None
    tema: Tema = Tema()
    tarima_modulo: tuple[float, float] = Field((2.0, 1.0), description="Tarima estándar ancho x fondo (m)")
    tarimas_disponibles: Optional[int] = Field(None, description="Tarimas sueltas en stock")
    tarifa_carga_hora: float = Field(13.5, description="€/hora por cargador")
    shows: list[Show] = []
    dotacion: list[ItemDotacion] = []
    corrientes_festival: list[Acometida] = []
    zonas_aparcamiento: list[ZonaAparcamiento] = []
    vehiculos: list[Vehiculo] = []
    cargas: list[Cargas] = []
    gastos: list[Gasto] = []
    carpeta_base: Optional[str] = Field(None, description="Carpeta del evento (riders, ARTE...)")

    def dias(self) -> list[dt.date]:
        return sorted({s.dia for s in self.shows} | {c.dia for c in self.cargas}
                      | {g.dia for g in self.gastos if g.dia})

    def shows_del_dia(self, dia: dt.date) -> list[Show]:
        return sorted((s for s in self.shows if s.dia == dia),
                      key=lambda s: (s.escenario, s.show_inicio or dt.time(0)))


def cargar_evento(ruta: Path) -> Evento:
    return Evento.model_validate(yaml.safe_load(ruta.read_text(encoding="utf-8")))


DIAS_SEMANA = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]


def evento_del_dia(ev: Evento, dia: dt.date) -> Evento:
    """Cada día es un evento distinto: copia del evento solo con los shows, vehículos, cargas y gastos de ese día
    (los gastos sin día, la dotación, las acometidas y los aparcamientos se mantienen)."""
    return ev.model_copy(update={
        "shows": [s for s in ev.shows if s.dia == dia],
        "vehiculos": [v for v in ev.vehiculos if v.dia in (None, dia)],
        "cargas": [c for c in ev.cargas if c.dia == dia],
        "gastos": [g for g in ev.gastos if g.dia == dia],
    })


def nombre_dia(ev: Evento, dia: dt.date) -> str:
    """'2027-08-14 SÁBADO VETUSTA MORLA' (para carpetas y títulos)."""
    artistas = [s.artista for s in ev.shows_del_dia(dia) if s.escenario == "PRINCIPAL"] or \
               [s.artista for s in ev.shows_del_dia(dia)]
    texto = f"{dia:%Y-%m-%d} {DIAS_SEMANA[dia.weekday()]} " + " + ".join(artistas)
    return texto.strip().replace("/", "-")[:120]
