"""Saca la paleta de la imagen de la edición (cartel, post de redes) para tematizar el dossier."""
from __future__ import annotations

import colorsys
from pathlib import Path

from .evento import Tema


def _hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _luminancia(rgb) -> float:
    r, g, b = (c / 255 for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def paleta(imagen: Path, n: int = 8) -> list[tuple[tuple[int, int, int], int]]:
    from PIL import Image

    im = Image.open(imagen).convert("RGB")
    im.thumbnail((300, 300))
    q = im.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: n * 3]
    cuentas = sorted(q.getcolors(), reverse=True)
    return [(tuple(pal[i * 3:i * 3 + 3]), c) for c, i in cuentas]


def tema_desde_imagen(imagen: Path, logo: Path | None = None, tipografia: str | None = None) -> Tema:
    colores = paleta(imagen)
    total = sum(c for _, c in colores)

    def saturacion(rgb):
        return colorsys.rgb_to_hsv(*(x / 255 for x in rgb))[1]

    # Primario: el color con más presencia que tenga carácter (saturado o muy oscuro).
    candidatos = sorted(colores, key=lambda x: (saturacion(x[0]) * 0.6 + x[1] / total * 0.4), reverse=True)
    primario = candidatos[0][0]
    secundario = next((rgb for rgb, _ in candidatos[1:]
                       if abs(_luminancia(rgb) - _luminancia(primario)) > 0.15), candidatos[1][0])
    claro = max(colores, key=lambda x: _luminancia(x[0]))[0]
    fondo = claro if _luminancia(claro) > 0.85 else (255, 255, 255)
    texto = (29, 29, 27)
    return Tema(color_primario=_hex(primario), color_secundario=_hex(secundario), color_fondo=_hex(fondo),
                color_texto=_hex(texto), tipografia=tipografia or Tema().tipografia,
                logo=str(logo) if logo else None)


def texto_sobre(color_hex: str) -> str:
    """Blanco o negro, lo que se lea mejor sobre ese color."""
    rgb = tuple(int(color_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return "#ffffff" if _luminancia(rgb) < 0.55 else "#1d1d1b"
