"""Modelos de datos: ficha técnica de banda (extraída del rider) y evento."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Proveedor = Literal["FESTIVAL", "ARTISTA", "PENDIENTE", "NO_APLICA"]


class Contacto(BaseModel):
    rol: str = Field(description="Ej: tour manager, técnico de sonido FOH, monitores, luces, producción")
    nombre: Optional[str] = None
    telefono: Optional[str] = None
    email: Optional[str] = None


class Tarima(BaseModel):
    """Un set de tarimas: una plataforma (riser) formada por una o varias tarimas a la misma altura."""
    uso: str = Field(description="Para qué es: batería, teclados, percusión, coros, DJ, vientos...")
    ancho_m: float
    fondo_m: float
    alto_cm: Optional[float] = Field(None, description="Altura en cm. Null si el rider no la da")
    cantidad: int = 1
    con_ruedas: bool = False
    proveedor: Proveedor = "FESTIVAL"
    notas: Optional[str] = None


class Canal(BaseModel):
    numero: int
    fuente: str = Field(description="Instrumento o fuente: Kick In, Snare Top, Vox Lead...")
    micro_di: Optional[str] = Field(None, description="Micro o DI pedido")
    pie: Optional[str] = Field(None, description="Tipo de pie: corto, largo, pinza...")
    phantom: Optional[bool] = None
    notas: Optional[str] = None


class Inalambrico(BaseModel):
    tipo: Literal["MICRO_MANO", "PETACA", "IEM", "OTRO"]
    cantidad: int
    modelo: Optional[str] = None
    rango_frecuencias: Optional[str] = Field(None, description="Banda o rango, ej. 'G51 470-534 MHz'")
    proveedor: Proveedor = "PENDIENTE"


class Monitor(BaseModel):
    tipo: str = Field(description="Cuña, sidefill, drumfill, IEM cableado, headphone amp...")
    cantidad: int
    mezclas: Optional[int] = None
    notas: Optional[str] = None


class ItemEquipo(BaseModel):
    descripcion: str
    cantidad: int = 1
    proveedor: Proveedor = "PENDIENTE"
    notas: Optional[str] = None


class EfectoSFX(BaseModel):
    """Efecto especial o pirotecnia que usa la banda."""
    tipo: Literal["CO2", "CONFETI", "SERPENTINA", "CHISPAS_FRIAS", "LLAMAS", "PIROTECNIA", "HUMO_BAJO",
                  "HAZER_HUMO", "BURBUJAS_NIEVE", "GLOBOS_INFLABLES", "OTRO"]
    descripcion: str = Field(description="Máquina o efecto tal como viene: 'Sparkular', 'Jet CO2 Megatron'...")
    cantidad: int = 1
    proveedor: Proveedor = "PENDIENTE"
    posicion: Optional[str] = Field(None, description="Frontal, laterales, LX1, tarima batería...")
    control: Optional[str] = Field(None, description="DMX desde luces, operador propio, empresa pirotécnica")
    operador: Optional[str] = Field(None, description="Empresa o técnico que lo opera (pirotécnico/shooter)")
    documentacion: list[str] = Field([], description="Certificados, fichas de seguridad (MSDS), plan de "
                                     "prevención, carnet de experto/shooter, seguro, permisos que aportan o piden")
    distancia_seguridad: Optional[str] = None
    notas: Optional[str] = None


class Corriente(BaseModel):
    uso: str = Field(description="Sonido, luces, video, backline, motores...")
    tipo: str = Field(description="Ej: 32A trifásica CEE, 63A, 16A schuko, powerlock 400A")
    cantidad: int = 1
    ubicacion: Optional[str] = Field(None, description="SL, SR, FOH, centro, trasera...")


class Sonido(BaseModel):
    mesa_foh: Optional[ItemEquipo] = None
    mesa_monitores: Optional[ItemEquipo] = None
    sistema_pa: Optional[str] = Field(None, description="Requisitos de PA si los pide")
    input_list: list[Canal] = []
    monitores: list[Monitor] = []
    inalambricos: list[Inalambrico] = []
    mangueras_y_cableado: list[str] = Field([], description="Mangueras de señal escenario-FOH que necesitan: MADI, "
                                            "CAT6/CAT7, fibra, splitter, multipar, DMX... con cantidad")
    infra_escenario: Optional[str] = Field(None, description="Rack/stage box del artista en escenario, etc.")
    otros: list[ItemEquipo] = []


class Iluminacion(BaseModel):
    trae_show_propio: bool = False
    mesa: Optional[ItemEquipo] = None
    equipos: list[ItemEquipo] = []
    floor_pack: list[ItemEquipo] = []
    rigging_puntos: list[str] = Field([], description="Puntos/motores/pesos que pidan colgar")
    humo: list[ItemEquipo] = []
    seguimiento: Optional[str] = Field(None, description="Cañones de seguimiento")
    notas: Optional[str] = None


class Video(BaseModel):
    pantallas: list[ItemEquipo] = []
    senal: list[str] = Field([], description="HDMI, SDI, desde FOH, etc.")
    contenido: Optional[str] = Field(None, description="Visuales propios, solo logo, realización...")
    realizacion_camaras: list[ItemEquipo] = []
    notas: Optional[str] = None


class TecnicosPropios(BaseModel):
    """Qué técnicos trae la banda. Null si el rider no lo deja claro."""
    sonido_foh: Optional[bool] = None
    monitores: Optional[bool] = None
    luces: Optional[bool] = None
    video: Optional[bool] = None
    realizacion: Optional[bool] = None
    backline: Optional[bool] = None
    radiofrecuencia: Optional[bool] = None
    stage_manager: Optional[bool] = None
    notas: Optional[str] = Field(None, description="Técnicos que piden al festival (asistentes, RF, etc.)")


class VehiculoRider(BaseModel):
    """Vehículo que el rider dice que trae la banda."""
    tipo: Literal["TURISMO", "FURGONETA", "CAMION", "TRAILER", "NIGHTLINER", "SPLITTER", "OTRO"] = Field(
        description="NIGHTLINER = sleeper bus / autobús cama")
    cantidad: int = 1
    descripcion: Optional[str] = Field(None, description="Ej. 'tráiler 13,6 m', 'furgoneta 9 plazas'")
    necesita_corriente: bool = Field(False, description="Shore power para nightliner/sleeper bus, etc.")
    corriente_tipo: Optional[str] = Field(None, description="Toma que pide: '32A trifásica CEE', '16A monofásica'...")
    largo_m: Optional[float] = None


class Peticion(BaseModel):
    descripcion: str
    categoria: Literal["SONIDO", "LUCES", "VIDEO", "BACKLINE", "ESCENARIO", "SFX", "CORRIENTE",
                       "LOGISTICA", "HOSPITALIDAD", "OTRO"]
    critica: bool = Field(False, description="True si el rider la marca como imprescindible")


class FichaBanda(BaseModel):
    """Contra-rider de una banda: todo lo que la producción local necesita saber."""
    artista: str
    version_rider: Optional[str] = None
    formacion: list[str] = Field([], description="Músicos y su instrumento")
    num_personas_gira: Optional[int] = None
    contactos: list[Contacto] = []
    tecnicos_propios: TecnicosPropios = TecnicosPropios()
    escenario_minimo: Optional[str] = Field(None, description="Medidas mínimas de escenario pedidas")
    tarimas: list[Tarima] = []
    sonido: Sonido = Sonido()
    iluminacion: Iluminacion = Iluminacion()
    video: Video = Video()
    backline: list[ItemEquipo] = []
    sfx: list[EfectoSFX] = Field([], description="CO2, confeti, chispas frías, llamas, pirotecnia...")
    corriente: list[Corriente] = []
    vehiculos: list[VehiculoRider] = []
    tiempos: Optional[str] = Field(None, description="Montaje, prueba, cambio y desmontaje que pide")
    logistica: Optional[str] = Field(None, description="Vehículos, carga/descarga, cargadores pedidos")
    hospitalidad_resumen: Optional[str] = None
    peticiones_especiales: list[Peticion] = []
    dudas_y_pendientes: list[str] = Field([], description="Lo que falta o es contradictorio en el rider")
    archivos_fuente: list[str] = []
