import json
import re
import unicodedata
import zlib


def format_name(name: str) -> str:
    """Convierte un nombre en un formato seguro para carpetas y archivos."""

    # Eliminar acentos
    name = unicodedata.normalize("NFKD", name)
    name = "".join(char for char in name if not unicodedata.combining(char))

    # Convertir a minúsculas
    name = name.lower()

    # Reemplazar caracteres no permitidos por guiones bajos
    name = re.sub(r"[^a-z0-9]+", "_", name)

    return name.strip("_")


def generate_document_id(faculty_format: str, document_format: str) -> str:
    """Genera un ID único y determinista a partir de la facultad y el documento."""

    identifier = f"{faculty_format}:{document_format}"

    return zlib.crc32(identifier.encode("utf-8"))


def transform_corpus(input_file: str, output_file: str):
    """Transforma el corpus original al nuevo formato."""

    with open(input_file, "r", encoding="utf-8") as file:
        corpus = json.load(file)

    formatted_corpus = {}

    for faculty, documents in corpus.items():

        faculty_format = format_name(faculty)

        formatted_documents = []

        for document in documents:

            document_format = format_name(document)

            document_id = generate_document_id(faculty_format, document_format)

            formatted_documents.append({document_id: {"title": document, "file_name": document_format}})

        formatted_corpus[faculty_format] = {"faculty": faculty, "documents": formatted_documents}

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(formatted_corpus, file, ensure_ascii=False, indent=2)

    print(f"Corpus generado correctamente: {output_file}")


if __name__ == "__main__":
    transform_corpus("corpus_dict.json", "corpus_dict_formatted.json")
