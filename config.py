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
CORPUS_PATH = Path(os.environ.get("CORPUS_PATH", BASE_DIR / "corpus"))
# INDEX_PATH = Path(os.environ.get("BUSQUEDA_INDEX_PATH", BASE_DIR / "data" / "index.json"))
INDEX_PATH = Path(os.environ.get("BUSQUEDA_INDEX_PATH", BASE_DIR / "data" / "opt_index.json"))
TEST_QUERIES_PATH = Path(os.environ.get("BUSQUEDA_TEST_QUERIES_PATH", BASE_DIR / "data" / "test_queries.json"))

# Indexación
EXPECTED_FACULTIES = 25  # solo para avisar si la carpeta raíz trae otra cantidad
DEFAULT_EXTENSIONS = (".json",)  # extensiones que recorre el indexador ("*" = todas)
INDEX_FORMAT_VERSION = 1

# Métricas
DEFAULT_BETA = 1.0  # β de la medida F_β
P_AT_K_CUTOFFS = (1, 3, 5, 10)  # cortes de la gráfica de barras P@k (se ajustan a N)

# Resultados
SNIPPET_LENGTH = 300  # caracteres de la vista previa (el CSS la recorta a 2 renglones)

# Consultas libres: True = se usa la heurística `free_query_relevant_docs` para
# calcular métricas; False = las consultas libres devuelven has_metrics = false.
ENABLE_FREE_QUERY_HEURISTIC = False

# Grafo de enlaces y PageRank
GRAPH_PATH = Path(os.environ.get("BUSQUEDA_GRAPH_PATH", BASE_DIR / "data" / "graph.json"))
PAGERANK_LAMBDA = 0.5  # score = base · (1 + λ · PR_norm)
PAGERANK_ALPHA = 0.85  # factor de amortiguamiento
PAGERANK_MAX_ITER = 100
PAGERANK_TOL = 1e-6
