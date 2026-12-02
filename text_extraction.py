import json
from pathlib import Path
from typing import Tuple, Union


def _require_int(data: dict, key: str) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"falta el campo '{key}' o no es un entero")
    return value


def _require_int_to_str_dict(data: dict, key: str) -> dict[int, str]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ValueError(f"falta el campo '{key}' o no es un objeto/diccionario")

    parsed_links: dict[int, str] = {}
    for raw_id, name in value.items():
        if not isinstance(raw_id, str):
            raise ValueError(f"una clave de '{key}' no es válida: {raw_id!r}")
        try:
            link_id = int(raw_id.strip())
        except ValueError as exc:
            raise ValueError(f"una clave de '{key}' no es un ID entero: {raw_id!r}") from exc

        if not isinstance(name, str):
            raise ValueError(f"el nombre asociado al enlace {link_id} en '{key}' no es texto")

        parsed_links[link_id] = name

    return parsed_links


def extract_text_from_json(file_path: Union[str, Path]) -> Tuple[str, str, str, int, int, dict[int, str]]:
    """Lee un documento JSON y devuelve (title, faculty, content, id, word_count, links)."""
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
    links = _require_int_to_str_dict(data, "links")

    title, faculty, content = values
    # Saltos de línea uniformes en cualquier sistema operativo.
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    return title, faculty, content, doc_id, word_count, links
