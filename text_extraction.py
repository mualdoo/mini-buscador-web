"""
Extracción de texto de los archivos del corpus.

Este es el ÚNICO lugar que sabe cómo leer un archivo. Hoy lee texto plano; si en el
futuro el corpus incluye PDF, DOCX, etc., basta con cambiar `extract_text` (por
ejemplo, eligiendo el lector según la extensión) sin tocar el indexador.

Contrato: recibe una ruta y devuelve el texto completo del documento como `str`.
Puede lanzar una excepción si el archivo no se puede leer; el indexador la captura,
avisa y omite ese archivo.
"""

import json
from pathlib import Path
from typing import Tuple, Union


import json
from pathlib import Path
from typing import Tuple, Union


def _require_int(data: dict, key: str) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"falta el campo '{key}' o no es un entero")
    return value


def extract_text_from_json(file_path: Union[str, Path]) -> Tuple[str, str, str, int, int]:
    """Lee un documento JSON y devuelve (title, faculty, content, id, word_count)."""
    with open(file_path, "r", encoding="utf-8-sig", errors="replace") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError("el JSON no es un objeto")

    values = []
    for key in ("title", "faculty", "content"):
        value = data.get(key)
        if not isinstance(value, str):
            raise ValueError(f"falta el campo '{key}' o no es texto")
        values.append(value)

    doc_id = _require_int(data, "id")
    word_count = _require_int(data, "word_count")

    title, faculty, content = values
    # Saltos de línea uniformes en cualquier sistema operativo.
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    return title, faculty, content, doc_id, word_count
