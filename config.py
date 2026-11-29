"""
Configuración compartida por el indexador (`indexer.py`) y el servidor (`main.py`).

Las rutas pueden sobrescribirse con variables de entorno:
    BUSQUEDA_INDEX_PATH         -> archivo JSON del índice
    BUSQUEDA_TEST_QUERIES_PATH  -> catálogo JSON de consultas de prueba
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Archivos locales
BUSQUEDA_DICT_PATH = Path(os.environ.get("BUSQUEDA_DICT_PATH", BASE_DIR / "data" / "corpus_dict_formatted.json"))
CORPUS_PATH = Path(os.environ.get("CORPUS_PATH", BASE_DIR / "corpus_test"))
INDEX_PATH = Path(os.environ.get("BUSQUEDA_INDEX_PATH", BASE_DIR / "data" / "index.json"))
TEST_QUERIES_PATH = Path(os.environ.get("BUSQUEDA_TEST_QUERIES_PATH", BASE_DIR / "data" / "test_queries.json"))

# Indexación
EXPECTED_FACULTIES = 25  # solo para avisar si la carpeta raíz trae otra cantidad
DEFAULT_EXTENSIONS = (".txt",)  # extensiones que recorre el indexador ("*" = todas)
INDEX_FORMAT_VERSION = 1

# Métricas
DEFAULT_BETA = 1.0  # β de la medida F_β
P_AT_K_CUTOFFS = (1, 3, 5, 10)  # cortes de la gráfica de barras P@k (se ajustan a N)

# Resultados
SNIPPET_LENGTH = 300  # caracteres de la vista previa (el CSS la recorta a 2 renglones)

# Consultas libres: True = se usa la heurística `free_query_relevant_docs` para
# calcular métricas; False = las consultas libres devuelven has_metrics = false.
ENABLE_FREE_QUERY_HEURISTIC = True
