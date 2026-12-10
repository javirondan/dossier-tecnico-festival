"""Extrae la ficha técnica de una banda a partir de sus riders usando Claude."""
from __future__ import annotations

from pathlib import Path

import anthropic

from .lector import Documento, leer_carpeta
from .modelos import FichaBanda

MODELO = "claude-opus-5-5"

INSTRUCCIONES = """Eres coordinador de producción técnica de festivales en España. Lees riders técnicos \
de bandas (sonido, luces, video, backline, hospitalidad) y preparas el contra-rider para la producción \
local del festival.

Rellena la ficha con lo que piden los documentos adjuntos:
- Copia cantidades, modelos y medidas tal como vienen. No inventes nada: si un dato no aparece, déjalo vacío.
- Tarimas: expresa cada una en metros (ancho x fondo) y altura en cm. Un riser 8'x8'x2' son 2,44 x 2,44 m a 61 cm.
- Proveedor: FESTIVAL si el rider lo pide al promotor, ARTISTA si lo trae la banda, PENDIENTE si no está claro.
- Input list completa, canal a canal, si viene en el rider.
- Inalámbricos e IEM: anota modelos y rangos de frecuencia.
- Consolas: indica si la mesa de FOH, la de monitores y la de luces las trae el artista (ARTISTA) o las \
  pide al festival (FESTIVAL). Lo mismo con media server de video.
- Mangueras de señal entre escenario y FOH (MADI, CAT6, fibra, multipar, DMX, video): tipo y cantidad.
- Técnicos propios: marca qué técnicos viajan con la banda (FOH, monitores, luces, video, realización, \
  backline, RF, stage manager) a partir de la lista de contactos y del texto. Si no está claro, déjalo vacío.
- SFX y pirotecnia: cada efecto con tipo, cantidad, posición, quién lo aporta y opera, cómo se controla \
  y qué documentación aportan (certificados, MSDS, plan de prevención, carnet de experto, seguro).
- Vehículos: cuántos y de qué tipo trae la banda (furgonetas, camión, tráiler, sleeper bus/nightliner...). \
  Para sleeper bus o nightliner anota si piden corriente (shore power), con amperaje y si es mono o trifásica. Si el rider da matrículas, ponlas en la descripción.
- Corriente: cada acometida que pidan, con amperaje y posición.
- En dudas_y_pendientes anota contradicciones entre documentos, datos que faltan para producir el show \
  (alturas de tarima, número de mezclas, etc.) y versiones antiguas del rider.
- Escribe en español."""


def _cliente() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def extraer_ficha(artista: str, documentos: list[Documento], contexto: str = "",
                  cliente: anthropic.Anthropic | None = None) -> FichaBanda:
    cliente = cliente or _cliente()
    bloques = [d.bloque for d in documentos if d.bloque]
    if not bloques:
        raise ValueError(f"No hay documentos legibles para {artista}")
    texto = f"Artista: {artista}\n"
    if contexto:
        texto += f"Contexto del festival:\n{contexto}\n"
    texto += "Prepara la ficha técnica a partir de los documentos anteriores."

    respuesta = cliente.messages.parse(
        model=MODELO,
        max_tokens=16000,
        system=INSTRUCCIONES,
        output_config={"effort": "high"},
        messages=[{"role": "user", "content": [*bloques, {"type": "text", "text": texto}]}],
        output_format=FichaBanda,
    )
    if respuesta.stop_reason == "refusal":
        raise RuntimeError(f"Claude no pudo procesar el rider de {artista}")
    if respuesta.stop_reason == "max_tokens":
        raise RuntimeError(f"La ficha de {artista} salió cortada; divide los documentos")
    ficha = respuesta.parsed_output
    ficha.archivos_fuente = [d.ruta.name for d in documentos if d.bloque]
    return ficha


def extraer_desde_carpeta(carpeta: Path, artista: str | None = None, contexto: str = "",
                          cliente: anthropic.Anthropic | None = None) -> tuple[FichaBanda, list[str]]:
    documentos = leer_carpeta(carpeta)
    avisos = [f"{d.ruta.name}: {d.aviso}" for d in documentos if d.aviso]
    ficha = extraer_ficha(artista or carpeta.name, documentos, contexto, cliente)
    return ficha, avisos
