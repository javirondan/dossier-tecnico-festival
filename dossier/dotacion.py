"""Importa la dotación del festival (rider del proveedor técnico) desde PDF o texto con viñetas."""
from __future__ import annotations

import re
from pathlib import Path

from .evento import ItemDotacion

LINEA_ITEM = re.compile(r"^\s*[•\-\*·]?\s*(\d+)\s*(?:ud|uds|u|x)?\.?\s+(.+?)\s*$", re.IGNORECASE)


def leer_texto(ruta: Path) -> str:
    if ruta.suffix.lower() == ".pdf":
        import pdfplumber

        with pdfplumber.open(ruta) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages)
    return ruta.read_text(encoding="utf-8", errors="replace")


def parsear_dotacion(texto: str) -> list[ItemDotacion]:
    """Líneas tipo '• 16ud Cajas d&b GSL' bajo títulos en mayúsculas (SISTEMA DE P.A., ILUMINACION...)."""
    items, categoria = [], "GENERAL"
    for linea in texto.splitlines():
        limpia = linea.strip()
        if not limpia:
            continue
        m = LINEA_ITEM.match(limpia)
        if m and (limpia[0] in "•-*·" or re.match(r"^\d+\s*ud", limpia, re.I)):
            items.append(ItemDotacion(categoria=categoria, cantidad=int(m.group(1)), descripcion=m.group(2)))
        elif limpia.isupper() and len(limpia) < 60 and not limpia.startswith("•"):
            categoria = limpia.rstrip(":")
    return items


def corrientes_desde_dotacion(items: list[ItemDotacion], proveedor: str):
    """Las tomas eléctricas que pide el proveedor técnico en su rider (p.ej. '4ud TOMAS TRIFASICA DE 63A')."""
    from .evento import Acometida

    res = []
    for it in items:
        d = it.descripcion.upper()
        m = re.search(r"(\d{2,3})\s*A\b", d)
        if ("TOMA" in d or "POWERLOCK" in d or "CUADRO" in d) and m and "CABLE" not in d:
            tipo = ("POWERLOCK " if "POWERLOCK" in d else "") + f"{m.group(1)}A" + (" TRIFÁSICA" if "TRIF" in d else "")
            res.append(Acometida(proveedor=proveedor, uso=it.categoria, tipo=tipo, cantidad=it.cantidad,
                                 ubicacion="POR DEFINIR"))
    return res
