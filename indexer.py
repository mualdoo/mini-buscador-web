"""
Script independiente de indexación. NO se ejecuta desde la aplicación web.

Recorre una carpeta raíz con una subcarpeta por facultad, extrae el texto de cada
archivo, construye un índice invertido y guarda índice + documentos en un JSON local.

Uso:
    python indexer.py corpus
    python indexer.py corpus --output data/index.json --ext .txt
    python indexer.py corpus --list-ids

Estructura esperada:
    corpus/
    ├── Facultad_A/
    │   ├── documento1.txt
    │   └── documento2.txt
    └── Facultad_B/
        └── ...

Notas:
- La facultad (nombre de la subcarpeta) se guarda solo como metadato; no interviene
  en la búsqueda ni en la relevancia.
- Los IDs son enteros asignados en orden alfabético de ruta relativa. Si agregas,
  quitas o renombras archivos y reindexas, los IDs pueden cambiar: revisa entonces
  los IDs de `test_queries.json` (usa --list-ids para ver la correspondencia).
- El título de cada documento es el nombre del archivo (sin extensión), con guiones y
  guiones bajos convertidos en espacios. Se define en `build_title`.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import zlib

import config
from text_extraction import extract_text
from text_processing import crear_indice_invertido, processing_fingerprint


def generate_document_id(faculty_format: str, document_format: str) -> str:
    """Genera un ID único y determinista a partir de la facultad y el documento."""

    identifier = f"{faculty_format}:{document_format}"

    return zlib.crc32(identifier.encode("utf-8"))


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def build_title(file_path: Path) -> str:
    """Título del documento a partir del nombre del archivo."""
    return file_path.stem.replace("_", " ").replace("-", " ").strip() or file_path.stem


def load_search_dict() -> Optional[dict]:
    """Carga el diccionario de metadatos desde BUSQUEDA_DICT_PATH si existe."""
    dict_path = getattr(config, "BUSQUEDA_DICT_PATH", None)
    if not dict_path:
        return None

    path = Path(dict_path).expanduser().resolve()
    if not path.is_file():
        print(
            f"Aviso: no se encontró el archivo de metadatos en {path}; se usará el fallback de carpeta/archivo.",
            file=sys.stderr,
        )
        return None

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return data
        print(f"Aviso: el contenido de {path} no es un objeto JSON válido; se usará el fallback.", file=sys.stderr)
    except Exception as error:  # noqa: BLE001 - cualquier fallo de lectura del diccionario cae al fallback
        print(f"Aviso: no se pudo leer {path} ({error}); se usará el fallback.", file=sys.stderr)

    return None


def resolve_metadata(faculty_folder: str, file_path: Path, search_dict: Optional[dict]) -> Tuple[str, str, str]:
    """Devuelve (doc_id, faculty_name, title) usando el JSON de metadatos o el fallback de ruta."""
    doc_stem = file_path.stem
    fallback_id = generate_document_id(faculty_folder, doc_stem)
    default_title = build_title(file_path)

    if not search_dict:
        return fallback_id, faculty_folder, default_title

    faculty_entry = search_dict.get(faculty_folder)
    if not isinstance(faculty_entry, dict):
        return fallback_id, faculty_folder, default_title

    faculty_name = faculty_entry.get("faculty")
    resolved_faculty = faculty_name if isinstance(faculty_name, str) and faculty_name.strip() else faculty_folder

    documents_list = faculty_entry.get("documents")
    if isinstance(documents_list, list):
        for item in documents_list:
            if not isinstance(item, dict):
                continue
            for entry_id, entry_data in item.items():
                if not isinstance(entry_data, dict):
                    continue
                if entry_data.get("file_name") == doc_stem:
                    resolved_id = entry_id if isinstance(entry_id, str) and entry_id.strip() else fallback_id
                    entry_title = entry_data.get("title")
                    resolved_title = (
                        entry_title if isinstance(entry_title, str) and entry_title.strip() else default_title
                    )
                    return resolved_id, resolved_faculty, resolved_title

    return fallback_id, resolved_faculty, default_title


def build_snippet(text: str) -> str:
    """Genera el snippet truncado según SNIPPET_LENGTH de config."""
    snippet_length = int(getattr(config, "SNIPPET_LENGTH", 200))
    if snippet_length <= 0:
        return ""
    if len(text) <= snippet_length:
        return text
    return text[:snippet_length]


def discover_files(root: Path, extensions: Tuple[str, ...]) -> Tuple[List[Tuple[str, Path]], List[str]]:
    """
    Devuelve ([(facultad, ruta), ...] ordenado, [facultades]).
    Cada subcarpeta de primer nivel es una facultad; se recorre recursivamente.
    """
    faculty_dirs = sorted(
        (p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")), key=lambda p: p.name.casefold()
    )

    def wanted(path: Path) -> bool:
        if path.name.startswith("."):
            return False
        return "*" in extensions or path.suffix.lower() in extensions

    found: List[Tuple[str, Path]] = []
    for faculty_dir in faculty_dirs:
        for path in faculty_dir.rglob("*"):
            if path.is_file() and wanted(path):
                found.append((faculty_dir.name, path))

    def sort_key(item: Tuple[str, Path]):
        relative = item[1].relative_to(root).as_posix()
        return (relative.casefold(), relative)

    found.sort(key=sort_key)
    return found, [d.name for d in faculty_dirs]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Indexa una carpeta de documentos (una subcarpeta por facultad).")
    parser.add_argument("root", type=Path, help="Carpeta raíz con las subcarpetas de facultades.")
    parser.add_argument(
        "--output",
        type=Path,
        default=config.INDEX_PATH,
        help=f"Archivo JSON de salida (por defecto: {config.INDEX_PATH}).",
    )
    parser.add_argument(
        "--ext",
        default=",".join(config.DEFAULT_EXTENSIONS),
        help='Extensiones a indexar separadas por coma, p. ej. ".txt,.md". Usa "*" para todas.',
    )
    parser.add_argument(
        "--list-ids", action="store_true", help="Al terminar, imprime la correspondencia ID -> archivo."
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root: Path = args.root.expanduser().resolve()

    if not root.is_dir():
        print(f"Error: la carpeta raíz no existe o no es una carpeta: {root}", file=sys.stderr)
        return 1

    extensions = tuple(
        (e if e == "*" or e.startswith(".") else f".{e}").lower()
        for e in (part.strip() for part in args.ext.split(","))
        if e
    )

    started = time.perf_counter()
    print(f"Carpeta raíz: {root}")
    print("Buscando archivos...")

    files, faculties = discover_files(root, extensions)
    if not files:
        print(f"Error: no se encontraron archivos con extensión {', '.join(extensions)}.", file=sys.stderr)
        return 1
    if len(faculties) != config.EXPECTED_FACULTIES:
        print(
            f"Aviso: se encontraron {len(faculties)} carpetas de facultad "
            f"(se esperaban {config.EXPECTED_FACULTIES})."
        )
    print(f"Archivos encontrados: {len(files)}. Extrayendo texto e indexando...")

    search_dict = load_search_dict()

    # --- Extracción ------------------------------------------------------- #
    # El ID sale de la posición en la lista ordenada, de modo que un archivo ilegible
    # no desplaza los IDs de los demás.
    documents: Dict[str, dict] = {}
    extracted_texts: Dict[str, str] = {}
    skipped: List[str] = []
    for _, (faculty, path) in enumerate(files, start=1):
        relative = path.relative_to(root).as_posix()
        try:
            text = extract_text(path)
        except Exception as error:  # noqa: BLE001 - cualquier fallo de lectura omite el archivo
            skipped.append(relative)
            print(f"  Aviso: se omitió {relative} ({error})", file=sys.stderr)
            continue
        doc_id, faculty_name, doc_title = resolve_metadata(faculty, path, search_dict)
        extracted_texts[doc_id] = text
        documents[doc_id] = {
            "title": doc_title,
            "faculty": faculty_name,
            "path": relative,
            "snippet": build_snippet(text),
        }

    if not documents:
        print("Error: no se pudo leer ningún documento.", file=sys.stderr)
        return 1

    # --- Índice invertido (normalización + stopwords + stemming) ---------- #
    inverted = crear_indice_invertido(extracted_texts)

    payload = {
        "version": config.INDEX_FORMAT_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "root": str(root),
        "text_processing": processing_fingerprint(),
        "documents": documents,
        "inverted_index": {term: sorted(ids) for term, ids in sorted(inverted.items())},
    }

    # --- Escritura atómica: el servidor nunca lee un archivo a medias ------ #
    output: Path = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output.with_name(output.name + ".tmp")
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(temp_path, output)

    elapsed = time.perf_counter() - started
    index_size = output.stat().st_size

    # --- Resumen ----------------------------------------------------------- #
    line = "=" * 56
    print()
    print(line)
    print(" RESUMEN DE INDEXACIÓN")
    print(line)
    print(f" Documentos indexados     : {len(documents):,}")
    print(f" Facultades detectadas    : {len(faculties):,}")
    if skipped:
        print(f" Archivos omitidos        : {len(skipped):,}")
    print(f" Tamaño del vocabulario   : {len(inverted):,} términos")
    print(f" Archivo de índice        : {output}")
    print(f" Tamaño del índice (disco): {format_size(index_size)}")
    print(f" Tiempo total             : {elapsed:.2f} s")
    print(line)

    if args.list_ids:
        print("\nCorrespondencia ID -> archivo:")
        for doc_id, doc in documents.items():
            print(f"  {doc_id}  {doc['path']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
