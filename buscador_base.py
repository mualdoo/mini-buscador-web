from abc import ABC, abstractmethod
from collections import Counter
import logging
from typing import Dict, List, Optional, Set

import config

logger = logging.getLogger(__name__)


class BuscadorStrategy(ABC):
    """Interfaz común para distintos algoritmos de recuperación/ranking."""

    def __init__(self, pagerank_lambda: Optional[float] = None) -> None:
        self.pagerank_lambda = config.PAGERANK_LAMBDA if pagerank_lambda is None else pagerank_lambda
        self._pagerank_norm: Dict[int, float] = {}

    # ---- PageRank (compartido por todos los buscadores) ------------------ #
    def cargar_desde_indice(self, data: dict) -> None:
        pagerank = data.get("pagerank") or {}
        normalized = pagerank.get("normalized")
        if not normalized:
            logger.warning("El índice no trae 'pagerank'. Vuelve a ejecutar indexer.py; se usará solo el puntaje base.")
            self._pagerank_norm = {}
            return
        self._pagerank_norm = {int(doc_id): float(value) for doc_id, value in normalized.items()}

    def limpiar(self) -> None:
        self._pagerank_norm = {}

    def puntaje_combinado(self, doc_id: int, score: float) -> float:
        """score · (1 + λ · PR_norm). Un documento sin PageRank usa 0 (el mínimo)."""
        return score * (1.0 + self.pagerank_lambda * self._pagerank_norm.get(doc_id, 0.0))

    def ordenar_con_pagerank(self, scores: Dict[int, float], top_k: Optional[int] = None) -> List[int]:
        """Mayor puntaje combinado primero; en empate exacto, menor ID."""
        ranked = sorted(scores.items(), key=lambda item: (-self.puntaje_combinado(item[0], item[1]), item[0]))
        ids = [doc_id for doc_id, _ in ranked]
        return ids[:top_k] if top_k is not None else ids

    @abstractmethod
    def buscar(
        self, query: str, procesador, index: Dict[str, Set[int]], documents: Dict[int, dict], top_k: int
    ) -> List[int]:
        """Devuelve una lista ordenada de doc_id (máximo top_k)."""


class BuscadorInvertido(BuscadorStrategy):
    """Búsqueda por índice invertido: +1 punto por término, reordenado con PageRank."""

    def buscar(
        self,
        query: str,
        procesador,
        index: Dict[str, Set[int]],
        documents: Optional[Dict[int, dict]] = None,
        top_k: Optional[int] = None,
    ) -> List[int]:
        terminos = procesador.procesar(query)
        puntuaciones: Counter = Counter()
        for termino in terminos:
            for doc_id in index.get(termino, set()):
                puntuaciones[doc_id] += 1
        return self.ordenar_con_pagerank(dict(puntuaciones), top_k)
