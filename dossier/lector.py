"""Convierte los archivos de rider (PDF, Word, Excel, imágenes) en bloques para Claude."""
from __future__ import annotations

import base64
import mimetypes
from dataclasses import dataclass
from pathlib import Path

MAX_PDF_BYTES = 30 * 1024 * 1024  # límite de petición de la API: 32 MB
EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
IGNORAR_PREFIJOS = ("~$", ".")


@dataclass
class Documento:
    ruta: Path
    bloque: dict | None
    aviso: str | None = None


def _texto(nombre: str, contenido: str) -> dict:
    return {"type": "text", "text": f"<archivo nombre=\"{nombre}\">\n{contenido}\n</archivo>"}


def _pdf_a_texto(ruta: Path) -> str:
    import pdfplumber

    partes = []
    with pdfplumber.open(ruta) as pdf:
        for i, pagina in enumerate(pdf.pages, 1):
            partes.append(f"--- página {i} ---\n{pagina.extract_text() or ''}")
    return "\n".join(partes)


def leer_archivo(ruta: Path) -> Documento:
    ext = ruta.suffix.lower()
    if ext == ".pdf":
        datos = ruta.read_bytes()
        if len(datos) > MAX_PDF_BYTES:
            return Documento(ruta, _texto(ruta.name, _pdf_a_texto(ruta)),
                             "PDF muy grande: se envía solo el texto (sin planos)")
        return Documento(ruta, {
            "type": "document",
            "source": {"type": "base64", "media_type": "application/pdf",
                       "data": base64.standard_b64encode(datos).decode()},
            "title": ruta.name,
        })
    if ext in EXTENSIONES_IMAGEN:
        media = mimetypes.guess_type(ruta.name)[0] or "image/jpeg"
        return Documento(ruta, {
            "type": "image",
            "source": {"type": "base64", "media_type": media,
                       "data": base64.standard_b64encode(ruta.read_bytes()).decode()},
        })
    if ext == ".docx":
        import docx

        d = docx.Document(ruta)
        lineas = [p.text for p in d.paragraphs if p.text.strip()]
        for tabla in d.tables:
            for fila in tabla.rows:
                lineas.append(" | ".join(c.text.strip() for c in fila.cells))
        return Documento(ruta, _texto(ruta.name, "\n".join(lineas)))
    if ext in {".xlsx", ".xlsm"}:
        import openpyxl

        wb = openpyxl.load_workbook(ruta, data_only=True, read_only=True)
        lineas = []
        for ws in wb.worksheets:
            lineas.append(f"## Hoja {ws.title}")
            for fila in ws.iter_rows(values_only=True):
                celdas = [str(c) for c in fila if c not in (None, "")]
                if celdas:
                    lineas.append(" | ".join(celdas))
        return Documento(ruta, _texto(ruta.name, "\n".join(lineas)))
    if ext in {".txt", ".csv", ".md"}:
        return Documento(ruta, _texto(ruta.name, ruta.read_text(errors="replace")))
    if ext in {".gsheet", ".gdoc"}:
        return Documento(ruta, None, "Acceso directo de Google: expórtalo a Excel/PDF para leerlo")
    return Documento(ruta, None, f"Formato no soportado: {ext}")


def leer_carpeta(carpeta: Path, excluir: tuple[str, ...] = ("hospitality", "hospitalidad")) -> list[Documento]:
    """Lee todos los archivos de rider de una carpeta de banda.

    Los riders solo de hospitalidad se incluyen igualmente (pueden traer contactos y
    logística); `excluir` solo se usa para ordenarlos al final.
    """
    archivos = sorted(
        (p for p in carpeta.rglob("*") if p.is_file() and not p.name.startswith(IGNORAR_PREFIJOS)),
        key=lambda p: (any(x in p.name.lower() for x in excluir), p.name.lower()),
    )
    return [leer_archivo(p) for p in archivos]
