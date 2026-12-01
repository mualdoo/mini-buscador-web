from abc import ABC, abstractmethod
from collections import Counter
from typing import Dict, List, Optional, Set


class BuscadorStrategy(ABC):
    """Interfaz común para distintos algoritmos de recuperación/ranking."""

    @abstractmethod
    def buscar(
        self, query: str, procesador, index: Dict[str, Set[int]], documents: Dict[int, dict], top_k: int
    ) -> List[int]:
        """Devuelve una lista ordenada de doc_id (máximo top_k)."""


class BuscadorInvertido(BuscadorStrategy):
    """Búsqueda por índice invertido: +1 punto por término y desempate por menor ID."""

    def buscar(
        self,
        query: str,
        procesador,
        index: Dict[str, Set[int]],
        documents: Optional[Dict[int, dict]] = None,
        top_k: Optional[int] = None,
    ) -> List[int]:
        """
        Cada término de la consulta suma 1 punto a los documentos que lo contienen.
        Orden: mayor puntuación primero; en empate, menor ID primero.

        Devuelve una lista ordenada de `doc_id`. Si se indica `top_k`, el ranking
        se limita a esa cantidad.

        `documentos` no se usa; se conserva en la firma.
        """
        terminos = procesador.procesar(query)
        puntuaciones: Counter = Counter()
        for termino in terminos:
            for doc_id in index.get(termino, set()):
                puntuaciones[doc_id] += 1

        ranking = [doc_id for doc_id, _ in sorted(puntuaciones.items(), key=lambda x: (-x[1], x[0]))]
        if top_k is not None:
            ranking = ranking[:top_k]
        return ranking
