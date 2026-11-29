import json
import zlib


def generate_document_id(faculty_format: str, document_format: str) -> str:
    """Genera un ID único y determinista a partir de la facultad y el documento."""

    identifier = f"{faculty_format}:{document_format}"

    return zlib.crc32(identifier.encode("utf-8"))


def transform_queries(input_file: str, output_file: str):
    """Transforma las consultas al formato requerido."""

    with open(input_file, "r", encoding="utf-8") as file:
        queries = json.load(file)

    formatted_queries = []

    for index, (query, relevant_documents) in enumerate(queries.items(), start=1):

        relevant_ids = []

        for document in relevant_documents:
            faculty_format, document_format = document.split(":", 1)

            document_id = generate_document_id(faculty_format, document_format)

            relevant_ids.append(document_id)

        formatted_queries.append({"id": index, "text": query, "relevant": relevant_ids})

    result = {"queries": formatted_queries}

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)

    print(f"Consultas generadas correctamente: {output_file}")
    print(f"Total de consultas: {len(formatted_queries)}")


if __name__ == "__main__":
    transform_queries("consultas_buap.json", "test_queries.json")
