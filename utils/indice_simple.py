import json
from pathlib import Path

CARPETA_BASE = Path("/home/aldo/Proyectos/Python/Proyecto_Recuperacion/corpus")  # Cambia esta ruta por la de tu carpeta


def procesar_carpeta(carpeta: Path) -> None:
    if not carpeta.exists() or not carpeta.is_dir():
        print(f"La carpeta no existe o no es válida: {carpeta}")
        return

    for archivo in sorted(carpeta.rglob("*.json")):
        if not archivo.is_file():
            continue

        try:
            with archivo.open("r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Error al leer {archivo}: {exc}")
            continue

        if not isinstance(data, dict):
            print(f"Formato inesperado en {archivo}: se esperaba un objeto JSON")
            continue

        id = str(data.get("id", "-")).strip()
        faculty = str(data.get("faculty", "N/A")).strip()
        title = str(data.get("title", "Sin título")).strip()
        word_count = str(data.get("word_count", "-")).strip()
        # if int(word_count) >= 300:
        #     continue

        print(f"{id} : {title}")
        # print(f"{id} | {faculty} | {title}")


if __name__ == "__main__":
    procesar_carpeta(CARPETA_BASE)
