"""
Motor de búsqueda por coincidencia exacta de términos, carga del índice JSON y
cálculo de métricas.

Las funciones `buscar` y `metricas` conservan la lógica de la práctica anterior.
Solo se adaptaron para: IDs enteros leídos del índice JSON, el parámetro `top_k`
y la estructura de este proyecto.
"""

import json
import logging
import threading
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Set

import config
from text_extraction import extract_text_from_json
from factory import procesador, buscador, crear_buscador
from buscador_base import BuscadorStrategy

logger = logging.getLogger(__name__)


# =========================================================================== #
# Lógica de la práctica anterior
# =========================================================================== #
def buscar(consulta, indice, documentos=None, top_k=None):
    """
    Cada término de la consulta suma 1 punto a los documentos que lo contienen.
    Orden: mayor puntuación primero; en empate, menor ID primero.

    Devuelve (ranking, terminos, puntuaciones). Si se indica `top_k`, el ranking
    se limita a esa cantidad.

    `documentos` no se usa (igual que en la práctica); se conserva en la firma.
    """
    terminos = procesador.procesar(consulta)
    puntuaciones = Counter()
    for termino in terminos:
        for doc_id in indice.get(termino, set()):
            puntuaciones[doc_id] += 1
    ranking = [doc for doc, _ in sorted(puntuaciones.items(), key=lambda x: (-x[1], x[0]))]
    if top_k is not None:
        ranking = ranking[:top_k]
    return ranking, terminos, puntuaciones


def metricas(recuperados, relevantes, k=None):
    if k is not None:
        if k <= 0:
            return 0.0, 0.0, 0
        recuperados = recuperados[:k]

    recuperados_ids = {int(doc_id) for doc_id in recuperados}
    relevantes_ids = {int(doc_id) for doc_id in relevantes}

    verdaderos_positivos = len(recuperados_ids & relevantes_ids)
    precision = verdaderos_positivos / len(recuperados_ids) if recuperados_ids else 0.0
    exhaustividad = verdaderos_positivos / len(relevantes_ids) if relevantes_ids else 0.0

    return precision, exhaustividad, verdaderos_positivos


# =========================================================================== #
# Medida F y paquete de métricas para la respuesta JSON
# =========================================================================== #
def f_beta(precision: float, exhaustividad: float, beta: float = config.DEFAULT_BETA) -> float:
    """F_β = (1 + β²) · P · R / (β² · P + R)."""
    b2 = beta * beta
    denominador = b2 * precision + exhaustividad
    if denominador == 0:
        return 0.0
    return (1 + b2) * precision * exhaustividad / denominador


def build_metrics(recuperados: List[int], relevantes: Set[int], beta: float = config.DEFAULT_BETA) -> Dict:
    """
    Métricas de una búsqueda. `recuperados` son los N resultados devueltos (en orden).

    - Precisión, exhaustividad y F_β globales (con los N resultados).
    - Series acumuladas para k = 1..N.
    - Valores de P@k para los cortes de config.P_AT_K_CUTOFFS ajustados a N.
    """
    n = len(recuperados)

    acumulada_p: List[float] = []
    acumulada_r: List[float] = []
    acumulada_f: List[float] = []
    for k in range(1, n + 1):
        p, r, _ = metricas(recuperados, relevantes, k)
        acumulada_p.append(round(p, 4))
        acumulada_r.append(round(r, 4))
        acumulada_f.append(round(f_beta(p, r, beta), 4))

    precision, exhaustividad, verdaderos_positivos = metricas(recuperados, relevantes)

    # Cortes de P@k: los configurados que no superen N, más N mismo.
    cortes = sorted({c for c in config.P_AT_K_CUTOFFS if c <= n} | ({n} if n else set()))

    return {
        "k": n,
        "total_relevant": len(relevantes),
        "relevant_retrieved": verdaderos_positivos,
        "precision": round(precision, 4),
        "recall": round(exhaustividad, 4),
        "beta": beta,
        "f_beta": round(f_beta(precision, exhaustividad, beta), 4),
        "cumulative": {
            "k": list(range(1, n + 1)),
            "precision": acumulada_p,
            "recall": acumulada_r,
            "f_beta": acumulada_f,
        },
        "p_at_k": {"k": cortes, "values": [acumulada_p[c - 1] for c in cortes]},
        "relevance": [doc_id in relevantes for doc_id in recuperados],
    }


# =========================================================================== #
# HEURÍSTICA PARA CONSULTAS LIBRES (aislada a propósito)
# =========================================================================== #
def free_query_relevant_docs(terminos: List[str], indice: Dict[str, Set[int]]) -> Set[int]:
    """
    Heurística TEMPORAL para consultas libres (las que no están en el catálogo de
    consultas de prueba y, por tanto, no tienen una lista de relevantes).

    Considera relevantes los documentos que contienen TODOS los términos de la
    consulta (coincidencia exacta de cada término, ya procesado).

    Si ningún documento los contiene todos, devuelve un conjunto vacío y la consulta
    se responde sin métricas.

    CÓMO ELIMINARLA: borra esta función (o pon ENABLE_FREE_QUERY_HEURISTIC = False en
    config.py). `SearchEngine.relevant_docs_for` ya contempla ambos casos: las
    consultas libres pasan a devolver `has_metrics: false` sin romper el endpoint.
    """
    unicos = set(terminos)
    if not unicos:
        return set()
    return set.intersection(*(indice.get(t, set()) for t in unicos))


# =========================================================================== #
# Motor: índice en memoria + consultas de prueba
# =========================================================================== #
class SearchEngine:
    """
    Mantiene el índice JSON en memoria. Si `indexer.py` genera un índice nuevo, se
    recarga automáticamente en la siguiente petición (sin reiniciar el servidor).
    """

    def __init__(
        self,
        index_path: Path,
        test_queries_path: Path,
        procesador_inst,
        buscador_inst: Optional[BuscadorStrategy] = None,
    ) -> None:
        self.index_path = Path(index_path)
        self.test_queries_path = Path(test_queries_path)
        self.procesador = procesador_inst
        self.buscador: BuscadorStrategy = buscador_inst or crear_buscador()
        self.documents: Dict[int, dict] = {}
        self.index: Dict[str, Set[int]] = {}
        self._mtime: Optional[int] = None
        self._ready = False
        self._lock = threading.Lock()

    # ---- Carga del índice ------------------------------------------------ #
    def refresh(self) -> bool:
        """Carga o recarga el índice si hace falta. Devuelve True si hay un índice usable."""
        try:
            mtime = self.index_path.stat().st_mtime_ns
        except FileNotFoundError:
            self._ready = False
            return False

        if mtime != self._mtime:
            with self._lock:
                if mtime != self._mtime:  # otro hilo pudo haberlo cargado ya
                    self._load(mtime)
        return self._ready

    def _load(self, mtime: int) -> None:
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)

            documents = {int(doc_id): doc for doc_id, doc in data["documents"].items()}
            index = {term: {int(doc_id) for doc_id in ids} for term, ids in data["inverted_index"].items()}

            if data.get("text_processing") != self.procesador.processing_fingerprint():
                logger.warning(
                    "El índice se creó con otra configuración de stopwords/sufijos. "
                    "Vuelve a ejecutar indexer.py para evitar resultados inconsistentes."
                )

            if hasattr(self.buscador, "cargar_desde_indice"):
                self.buscador.cargar_desde_indice(data)

            self.documents, self.index = documents, index
            self._ready = True
            logger.info("Índice cargado: %d documentos, %d términos.", len(documents), len(index))
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo leer el índice %s", self.index_path)
            self.documents, self.index = {}, {}
            if hasattr(self.buscador, "limpiar"):
                self.buscador.limpiar()
            self._ready = False
        finally:
            self._mtime = mtime

    # ---- Documentos ------------------------------------------------------ #
    def get_document(self, doc_id: int) -> Optional[dict]:
        doc = self.documents.get(doc_id)
        if doc is None:
            return None
        file_path = Path(doc["path"])
        if not file_path.is_absolute():
            file_path = (Path(config.CORPUS_PATH) / file_path).resolve()
        _title, _faculty, text, _raw_id, word_count, links = extract_text_from_json(file_path)

        # Solo enlaces a documentos indexados (los demás darían 404 al hacer clic).
        link_items = [
            {"id": int(link_id), "title": link_title}
            for link_id, link_title in links.items()
            if int(link_id) in self.documents
        ]
        return {
            "id": doc_id,
            "title": doc["title"],
            "faculty": doc["faculty"],
            "content": text,
            "word_count": word_count,
            "links": link_items,
        }

    # ---- Consultas de prueba -------------------------------------------- #
    def test_queries(self) -> List[dict]:
        """
        Lee el catálogo en cada llamada (es pequeño), así que puedes editar
        test_queries.json sin reiniciar. Cada consulta: {id, text, relevant:set}.
        """
        try:
            with open(self.test_queries_path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            logger.warning("No existe el catálogo de consultas de prueba: %s", self.test_queries_path)
            return []
        except json.JSONDecodeError:
            logger.exception("El catálogo de consultas de prueba no es un JSON válido.")
            return []

        queries = []
        for position, item in enumerate(raw.get("queries", []), start=1):
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            queries.append(
                {
                    "id": int(item.get("id", position)),
                    "text": text,
                    "relevant": {int(doc_id) for doc_id in item.get("relevant", [])},
                }
            )
        return queries

    def find_test_query(self, query: str) -> Optional[dict]:
        """Busca la consulta en el catálogo (sin distinguir mayúsculas, acentos ni espacios extra)."""
        key = self.procesador.normalizar(query)
        for candidate in self.test_queries():
            if self.procesador.normalizar(candidate["text"]) == key:
                return candidate
        return None

    def relevant_docs_for(self, query: str, terminos: List[str]) -> Optional[Set[int]]:
        """
        Conjunto de documentos relevantes de la consulta, o None si no hay forma de
        evaluarla (en ese caso la respuesta lleva has_metrics = false).

        1. Consulta del catálogo -> su lista explícita de IDs.
        2. Consulta libre -> heurística `free_query_relevant_docs`, si existe y está activa.
        3. Si no -> None.
        """
        test_query = self.find_test_query(query)
        if test_query is not None:
            return test_query["relevant"]

        if config.ENABLE_FREE_QUERY_HEURISTIC:
            # globals().get permite borrar `free_query_relevant_docs` sin romper nada.
            heuristic = globals().get("free_query_relevant_docs")
            if callable(heuristic):
                return heuristic(terminos, self.index)
        return None

    # ---- Búsqueda -------------------------------------------------------- #
    def run_search(self, query: str, top_k: int, beta: float = config.DEFAULT_BETA) -> dict:
        """
        Ejecuta la búsqueda y devuelve:
            results     -> [{id, title, faculty, snippet}, ...] (máximo top_k)
            has_metrics -> bool
            metrics     -> dict o None
        """
        if not self.refresh():
            return {"results": [], "has_metrics": False, "metrics": None}

        terminos = self.procesador.procesar(query)
        ranking = self.buscador.buscar(
            query=query, procesador=self.procesador, index=self.index, documents=self.documents, top_k=top_k
        )

        results = [
            {
                "id": doc_id,
                "title": self.documents[doc_id]["title"],
                "faculty": self.documents[doc_id]["faculty"],
                "snippet": self.documents[doc_id]["snippet"],
            }
            for doc_id in ranking
            if doc_id in self.documents
        ]

        relevantes = self.relevant_docs_for(query, terminos)
        metrics = build_metrics(ranking, relevantes, beta) if relevantes else None

        return {"results": results, "has_metrics": metrics is not None, "metrics": metrics}


# Instancia única que usa el servidor.
engine = SearchEngine(config.INDEX_PATH, config.TEST_QUERIES_PATH, procesador, buscador)
