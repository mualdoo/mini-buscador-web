"""
Extracción de texto de los archivos del corpus.

Este es el ÚNICO lugar que sabe cómo leer un archivo. Hoy lee texto plano; si en el
futuro el corpus incluye PDF, DOCX, etc., basta con cambiar `extract_text` (por
ejemplo, eligiendo el lector según la extensión) sin tocar el indexador.

Contrato: recibe una ruta y devuelve el texto completo del documento como `str`.
Puede lanzar una excepción si el archivo no se puede leer; el indexador la captura,
avisa y omite ese archivo.
"""
from pathlib import Path
from typing import Union


def extract_text(file_path: Union[str, Path]) -> str:
    with open(file_path, "r", encoding="utf-8-sig", errors="replace") as handle:
        text = handle.read()
    # Saltos de línea uniformes en cualquier sistema operativo.
    return text.replace("\r\n", "\n").replace("\r", "\n")
