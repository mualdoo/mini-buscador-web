"""
Script independiente de indexación. NO se ejecuta desde la aplicación web.

Recorre recursivamente una carpeta raíz con archivos JSON (id, title, faculty,
content, word_count), construye un índice invertido y guarda índice +
documentos en un JSON local.

Uso:
    python indexer.py corpus
    python indexer.py corpus --output data/index.json --ext .json
    python indexer.py corpus --list-ids

Estructura esperada:
    corpus/
    ├── subcarpeta_a/
    │   └── doc1.json
    ├── subcarpeta_b/
    │   └── doc2.json
    └── ...

Cada archivo tiene la forma:
    {"id": 1234567890, "title": "...", "faculty": "...", "content": "...", "word_count": 150}

Notas:
- El ID del documento proviene del campo entero "id" dentro de cada JSON.
- La facultad se guarda solo como metadato; no interviene en la búsqueda ni en la
  relevancia.
- "word_count" se lee y valida en la extracción, pero no se guarda en el índice.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple
from collections import Counter
import networkx as nx


import config
from text_extraction import extract_text_from_json
from factory import procesador


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def build_snippet(text: str) -> str:
    """Genera el snippet truncado según SNIPPET_LENGTH de config."""
    snippet_length = int(getattr(config, "SNIPPET_LENGTH", 200))
    if snippet_length <= 0:
        return ""
    if len(text) <= snippet_length:
        return text
    return text[:snippet_length]


def discover_files(root: Path, extensions: Tuple[str, ...]) -> List[Path]:
    """Devuelve la lista ordenada de archivos en la carpeta raíz y sus subcarpetas."""

    def wanted(path: Path) -> bool:
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            return False
        return "*" in extensions or path.suffix.lower() in extensions

    found = [p for p in root.rglob("*") if p.is_file() and wanted(p)]
    found.sort(key=lambda p: (p.relative_to(root).as_posix().casefold(), p.name))
    return found


def compute_pagerank(graph_path: Path, doc_ids: List[int]) -> dict:
    """PageRank sobre data/graphs.json, restringido a los documentos del corpus."""
    if not graph_path.is_file():
        raise FileNotFoundError(f"No existe el grafo: {graph_path}")
    with open(graph_path, "r", encoding="utf-8-sig") as handle:
        raw_graph = json.load(handle)

    corpus = set(doc_ids)
    graph = nx.DiGraph()
    discarded = 0
    for src, targets in raw_graph.items():
        src = int(src)
        if src not in corpus:
            discarded += len(targets)
            continue
        for dst in targets:
            if int(dst) in corpus:
                graph.add_edge(src, int(dst))
            else:
                discarded += 1
    if discarded:
        print(f"  Aviso: {discarded} enlaces descartados por apuntar a IDs fuera del corpus.", file=sys.stderr)

    raw = (
        nx.pagerank(graph, alpha=config.PAGERANK_ALPHA, max_iter=config.PAGERANK_MAX_ITER, tol=config.PAGERANK_TOL)
        if graph.number_of_nodes()
        else {}
    )

    # Documentos del corpus sin presencia en el grafo: reciben el mínimo.
    fallback = min(raw.values()) if raw else 1.0 / len(doc_ids)
    missing = [d for d in doc_ids if d not in raw]
    if missing:
        print(
            f"  Aviso: {len(missing)} documentos sin enlaces en el grafo; se les asigna el PageRank mínimo.",
            file=sys.stderr,
        )
    scores = {d: raw.get(d, fallback) for d in doc_ids}

    lo, hi = min(scores.values()), max(scores.values())
    span = hi - lo
    normalized = {d: ((v - lo) / span if span > 0 else 0.0) for d, v in scores.items()}

    return {
        "alpha": config.PAGERANK_ALPHA,
        "max_iter": config.PAGERANK_MAX_ITER,
        "tol": config.PAGERANK_TOL,
        "raw": {str(d): v for d, v in scores.items()},
        "normalized": {str(d): v for d, v in normalized.items()},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Indexa recursivamente una carpeta de documentos JSON.")
    parser.add_argument("root", type=Path, help="Carpeta raíz con los archivos JSON.")
    parser.add_argument(
        "--output",
        type=Path,
        default=config.INDEX_PATH,
        help=f"Archivo JSON de salida (por defecto: {config.INDEX_PATH}).",
    )
    parser.add_argument(
        "--ext",
        default=",".join(config.DEFAULT_EXTENSIONS),
        help='Extensiones a indexar separadas por coma, p. ej. ".json". Usa "*" para todas.',
    )
    parser.add_argument(
        "--list-ids", action="store_true", help="Al terminar, imprime la correspondencia ID -> archivo."
    )
    parser.add_argument(
        "--graph",
        type=Path,
        default=config.GRAPH_PATH,
        help=f"JSON del grafo de enlaces (por defecto: {config.GRAPH_PATH}).",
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
    print("Buscando archivos recursivamente...")

    files = discover_files(root, extensions)
    if not files:
        print(f"Error: no se encontraron archivos con extensión {', '.join(extensions)}.", file=sys.stderr)
        return 1
    print(f"Archivos encontrados: {len(files)}. Extrayendo texto e indexando...")

    # --- Extracción ------------------------------------------------------- #
    # El ID proviene del campo entero "id" dentro de cada JSON.
    documents: Dict[str, dict] = {}
    extracted_texts: Dict[int, str] = {}
    skipped: List[str] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        try:
            doc_title, faculty_name, text, raw_id, _word_count, _links = extract_text_from_json(path)
        except Exception as error:  # noqa: BLE001 - cualquier fallo de lectura omite el archivo
            skipped.append(relative)
            print(f"  Aviso: se omitió {relative} ({error})", file=sys.stderr)
            continue

        doc_id_int = int(raw_id)
        doc_id = str(doc_id_int)
        if doc_id in documents:
            print(
                f"  Aviso: ID duplicado {doc_id} en {relative} (ya registrado desde {documents[doc_id]['path']}); se sobrescribe.",
                file=sys.stderr,
            )

        extracted_texts[doc_id_int] = text
        documents[doc_id] = {
            "title": doc_title,
            "faculty": faculty_name,
            "path": relative,
            "snippet": build_snippet(text),
        }

    if not documents:
        print("Error: no se pudo leer ningún documento.", file=sys.stderr)
        return 1

    faculties = {doc["faculty"] for doc in documents.values()}
    if len(faculties) != config.EXPECTED_FACULTIES:
        print(f"Aviso: se encontraron {len(faculties)} facultades (se esperaban {config.EXPECTED_FACULTIES}).")

    # --- Índice invertido + datos para BM25 ------------------------------- #
    inverted = procesador.crear_indice_invertido(extracted_texts)

    ordered_doc_ids = sorted(extracted_texts.keys())
    doc_tokens: Dict[str, List[str]] = {}
    doc_lengths: Dict[str, int] = {}
    doc_freqs: Counter = Counter()

    for d_id in ordered_doc_ids:
        tokens = procesador.procesar(extracted_texts[d_id])
        doc_tokens[str(d_id)] = tokens
        doc_lengths[str(d_id)] = len(tokens)
        doc_freqs.update(set(tokens))

    avgdl = (sum(doc_lengths.values()) / len(doc_lengths)) if doc_lengths else 0.0

    try:
        pagerank = compute_pagerank(args.graph.expanduser().resolve(), ordered_doc_ids)
    except Exception as error:  # noqa: BLE001
        print(f"Error al calcular PageRank: {error}", file=sys.stderr)
        return 1

    payload = {
        "version": config.INDEX_FORMAT_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "root": str(root),
        "text_processing": procesador.processing_fingerprint(),
        "bm25": {
            "k1": 1.5,
            "b": 0.75,
            "doc_ids": ordered_doc_ids,
            "doc_tokens": doc_tokens,
            "doc_lengths": doc_lengths,
            "doc_freqs": dict(doc_freqs),
            "avgdl": avgdl,
        },
        "pagerank": pagerank,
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
    print(f" Nodos con PageRank      : {len(pagerank['raw']):,}")
    print(line)

    if args.list_ids:
        print("\nCorrespondencia ID -> archivo:")
        for doc_id, doc in documents.items():
            print(f"  {doc_id}  {doc['path']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
