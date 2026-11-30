import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
import unicodedata

import config  # noqa: F401

# ============================================================
# CONFIGURACIÓN
# ============================================================

INPUT_FILE = "nuevos.txt"
OUTPUT_DIR = "nuevo_c"

WIKIPEDIA_API = "https://es.wikipedia.org/w/api.php"

MAX_WORDS = 1000
DEFAULT_DELAY = 1.0
REQUEST_TIMEOUT = 30

# IMPORTANTE:
# Sustituye el correo por uno de contacto válido.
USER_AGENT = "BUAPCorpusResearch/1.0 " "(academic information retrieval project; " "contact: aldoperezm30@outlook.com)"


# ============================================================
# ESTADÍSTICAS
# ============================================================

stats = {"processed": 0, "saved": 0, "short": [], "errors": [], "skipped": 0, "renamed": []}


# ============================================================
# FORMATO DE NOMBRES (CARPETAS Y ARCHIVOS)
# ============================================================


def sanitize_name(name: str, fallback: str = "sin_nombre") -> str:
    """
    Convierte a minúsculas, elimina acentos y caracteres especiales,
    y reemplaza espacios por guiones bajos.
    """
    normalized = unicodedata.normalize("NFKD", name.lower())
    without_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9]+", "_", without_accents).strip("_")
    return cleaned if cleaned else fallback


# ============================================================
# COMUNICACIÓN CON WIKIPEDIA
# ============================================================


def wikipedia_request(params: dict, delay: float) -> dict:
    """
    Realiza una petición a la API de Wikipedia.
    """
    time.sleep(delay)

    params["format"] = "json"
    params["formatversion"] = 2

    url = WIKIPEDIA_API + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})

    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        data = response.read().decode("utf-8")

    result = json.loads(data)

    if "error" in result:
        raise RuntimeError(result["error"].get("info", "Error desconocido de Wikipedia"))

    return result


# ============================================================
# GENERAR ID
# ============================================================


def generate_document_id(faculty: str, title: str) -> int:
    """Genera un ID entero único y determinista a partir de la facultad y el documento."""
    identifier = f"{faculty}:{title}"
    return int(zlib.crc32(identifier.encode("utf-8")))


# ============================================================
# BÚSQUEDA DE ARTÍCULOS
# ============================================================


def search_article(title: str, delay: float) -> str | None:
    """
    Busca un artículo en Wikipedia cuando el título exacto
    no existe.

    Devuelve el título del primer resultado encontrado.
    """
    params = {"action": "query", "list": "search", "srsearch": title, "srnamespace": 0, "srlimit": 1}

    result = wikipedia_request(params, delay)

    search_results = result.get("query", {}).get("search", [])

    if not search_results:
        return None

    return search_results[0]["title"]


# ============================================================
# EXTRACCIÓN DEL CONTENIDO
# ============================================================


def get_article_content(title: str, delay: float) -> tuple[str | None, str | None]:
    """
    Obtiene el contenido de un artículo de Wikipedia.

    Primero intenta encontrar el título exacto.
    Si no existe, realiza una búsqueda alternativa.

    Devuelve:
        (contenido, título_encontrado)
    """

    def fetch(title_to_fetch: str) -> tuple[str | None, str | None]:
        params = {
            "action": "query",
            "prop": "extracts",
            "explaintext": 1,
            "exsectionformat": "plain",
            "redirects": 1,
            "titles": title_to_fetch,
        }

        result = wikipedia_request(params, delay)

        pages = result.get("query", {}).get("pages", [])

        if not pages:
            return None, None

        page = pages[0]

        if page.get("missing") or page.get("invalid"):
            return None, None

        extract = page.get("extract", "")

        if not extract.strip():
            return None, None

        return extract, page.get("title", title_to_fetch)

    # 1. Intentar con el título original
    content, found_title = fetch(title)

    if content:
        return content, found_title

    # 2. Buscar una coincidencia alternativa
    alternative_title = search_article(title, delay)

    if not alternative_title:
        return None, None

    # 3. Recuperar el artículo encontrado
    return fetch(alternative_title)


# ============================================================
# LIMPIEZA DEL TEXTO
# ============================================================


def clean_text(text: str) -> str:
    """
    Elimina espacios redundantes y saltos de línea excesivos.
    """
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Eliminar caracteres de control no deseados
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)

    # Normalizar espacios y saltos de línea
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# ============================================================
# EXTRACCIÓN DE PALABRAS
# ============================================================


def extract_first_words(text: str, max_words: int = MAX_WORDS) -> tuple[str, int, int]:
    """
    Extrae las primeras N palabras del contenido.

    Devuelve:
        (texto_extraído, cantidad_palabras_extraídas, cantidad_total_palabras)
    """
    words = text.split()
    selected_words = words[:max_words]
    return " ".join(selected_words), len(selected_words), len(words)


# ============================================================
# LECTURA DE ENTRADA EN TEXTO PLANO
# ============================================================


def load_entries_from_txt(input_path: Path) -> tuple[dict[str, list[str]], int]:
    """
    Lee un archivo de texto plano con formato 'Facultad | Nombre artículo'.

    Devuelve:
        (diccionario_facultad_a_titulos, total_documentos)
    """
    grouped: dict[str, list[str]] = {}
    total = 0

    with input_path.open("r", encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()

            if not line or line.startswith("#"):
                continue

            if "|" not in line:
                raise ValueError(f"Línea {line_number} sin separador '|': {raw_line.rstrip()}")

            faculty, title = [part.strip() for part in line.split("|", maxsplit=1)]

            if not faculty or not title:
                raise ValueError(f"Línea {line_number} con facultad o título vacío: {raw_line.rstrip()}")

            grouped.setdefault(faculty, []).append(title)
            total += 1

    return grouped, total


# ============================================================
# GUARDADO DE DOCUMENTOS
# ============================================================


def save_document(
    output_path: Path, doc_id: int, title: str, faculty: str, word_count: int, content: str, overwrite: bool = False
) -> bool:
    if output_path.exists() and not overwrite:
        stats["skipped"] += 1
        return False

    output_path.parent.mkdir(parents=True, exist_ok=True)

    document = {"id": doc_id, "title": title, "faculty": faculty, "word_count": word_count, "content": content}

    output_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")

    stats["saved"] += 1
    return True


# ============================================================
# PROCESAMIENTO DEL CORPUS
# ============================================================


def populate_corpus(input_file: str, output_dir: str, delay: float = DEFAULT_DELAY, overwrite: bool = False):
    """
    Lee el archivo de texto plano y descarga todos los documentos de Wikipedia.
    """
    start_time = time.time()

    input_path = Path(input_file)
    output_path = Path(output_dir)

    grouped_articles, total_documents = load_entries_from_txt(input_path)

    print("=" * 65)
    print("       GENERADOR DE CORPUS BUAP - WIKIPEDIA")
    print("=" * 65)
    print(f"Archivo de entrada:           {input_path}")
    print(f"Facultades:                   {len(grouped_articles)}")
    print(f"Documentos:                   {total_documents}")
    print(f"Palabras por documento:       {MAX_WORDS}")
    print(f"Directorio de salida:         {output_path.resolve()}")
    print(f"Modo:                         {'Sobrescribir' if overwrite else 'Saltar existentes'}")
    print("=" * 65)

    for faculty_name, titles in grouped_articles.items():
        faculty_folder = output_path / sanitize_name(faculty_name, fallback="facultad_sin_nombre")
        print(f"\n[{faculty_name}] -> {faculty_folder}")

        for original_title in titles:
            stats["processed"] += 1
            document_id = generate_document_id(faculty_name, original_title)

            print(f"  [{stats['processed']}/{total_documents}] {original_title}", end=" ")

            try:
                content, found_title = get_article_content(original_title, delay)

                if not content:
                    raise ValueError("Artículo no encontrado en Wikipedia")

                resolved_title = found_title if found_title else original_title

                if resolved_title != original_title:
                    stats["renamed"].append(
                        {
                            "id": document_id,
                            "faculty": faculty_name,
                            "original_title": original_title,
                            "found_title": resolved_title,
                        }
                    )

                file_stem = sanitize_name(resolved_title, fallback=str(document_id))
                destination = faculty_folder / f"{file_stem}.json"

                if destination.exists() and not overwrite:
                    stats["skipped"] += 1
                    print("-> OMITIDO (ya existe)")
                    continue

                content = clean_text(content)
                extracted_text, saved_word_count, total_words = extract_first_words(content)

                if total_words < MAX_WORDS:
                    stats["short"].append(
                        {
                            "id": document_id,
                            "faculty": faculty_name,
                            "title": resolved_title,
                            "original_title": original_title,
                            "words": total_words,
                        }
                    )

                saved = save_document(
                    output_path=destination,
                    doc_id=document_id,
                    title=resolved_title,
                    faculty=faculty_name,
                    word_count=saved_word_count,
                    content=extracted_text,
                    overwrite=overwrite,
                )

                if saved:
                    print(f"-> GUARDADO ({saved_word_count} palabras)")
                    if resolved_title != original_title:
                        print(f"       Título actualizado a: {resolved_title}")

            except Exception as error:
                stats["errors"].append(
                    {"id": document_id, "faculty": faculty_name, "title": original_title, "error": str(error)}
                )
                print(f"-> ERROR: {error}")

    # ========================================================
    # RESUMEN FINAL
    # ========================================================

    elapsed_time = time.time() - start_time

    print("\n")
    print("=" * 65)
    print("                    RESUMEN FINAL")
    print("=" * 65)
    print(f"Total de documentos:          {total_documents}")
    print(f"Documentos procesados:        {stats['processed']}")
    print(f"Guardados exitosamente:       {stats['saved']}")
    print(f"Documentos omitidos:          {stats['skipped']}")
    print(f"Cambio de nombre / búsqueda:  {len(stats['renamed'])}")
    print(f"Menos de 1000 palabras:       {len(stats['short'])}")
    print(f"Errores / No encontrados:     {len(stats['errors'])}")
    print(f"Tiempo total:                 {elapsed_time:.2f} segundos")
    print(f"Tiempo en minutos:            {elapsed_time / 60:.2f} minutos")
    print("=" * 65)

    if stats["renamed"]:
        print("\nARTÍCULOS CON CAMBIO DE TÍTULO (NO COINCIDENCIA EXACTA):")
        print("-" * 65)
        for item in stats["renamed"]:
            print(f"- {item['faculty']} | " f"'{item['original_title']}' -> '{item['found_title']}' (ID: {item['id']})")

    if stats["short"]:
        print("\nDOCUMENTOS CON MENOS DE 1000 PALABRAS:")
        print("-" * 65)
        for document in stats["short"]:
            print(f"- {document['faculty']} | " f"{document['title']} | " f"{document['words']} palabras")

    if stats["errors"]:
        print("\nDOCUMENTOS CON ERRORES:")
        print("-" * 65)
        for document in stats["errors"]:
            print(f"- {document['faculty']} | " f"{document['title']} | " f"{document['error']}")

    print("\nProceso finalizado.")


# ============================================================
# PUNTO DE ENTRADA
# ============================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generador automático del corpus BUAP desde Wikipedia.")

    parser.add_argument(
        "--input", default=INPUT_FILE, help="Ruta del archivo de texto plano de entrada (Facultad | Nombre artículo)."
    )

    parser.add_argument("--output", default=OUTPUT_DIR, help="Directorio donde se guardarán los documentos.")

    parser.add_argument(
        "--delay", type=float, default=DEFAULT_DELAY, help="Pausa en segundos entre peticiones a Wikipedia."
    )

    parser.add_argument("--overwrite", action="store_true", help="Sobrescribir documentos que ya existen.")

    args = parser.parse_args()

    if args.delay < 0:
        parser.error("--delay no puede ser negativo.")

    try:
        populate_corpus(input_file=args.input, output_dir=args.output, delay=args.delay, overwrite=args.overwrite)

    except FileNotFoundError as error:
        print(f"\nERROR: No se encontró el archivo: {error.filename}")

    except ValueError as error:
        print(f"\nERROR: Formato inválido en el archivo de entrada: {error}")

    except KeyboardInterrupt:
        print("\n\nProceso interrumpido por el usuario.")
