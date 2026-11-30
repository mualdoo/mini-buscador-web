from typing import Dict, List, Optional, Set
from rank_bm25 import BM25Okapi

from buscador_base import BuscadorStrategy


class BuscadorBM25(BuscadorStrategy):
    """Búsqueda rankeada con BM25Okapi sobre los tokens/lemas indexados."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._bm25: Optional[BM25Okapi] = None
        self._doc_ids: List[int] = []

    def cargar_desde_indice(self, data: dict) -> None:
        bm25_data = data.get("bm25") or {}
        raw_ids = bm25_data.get("doc_ids") or []
        if not raw_ids:
            self._bm25 = None
            self._doc_ids = []
            return

        doc_ids: List[int] = [int(doc_id) for doc_id in raw_ids]
        doc_tokens_map = {int(doc_id): tokens for doc_id, tokens in (bm25_data.get("doc_tokens") or {}).items()}
        corpus = [doc_tokens_map.get(doc_id, []) for doc_id in doc_ids]

        k1 = float(bm25_data.get("k1", self.k1))
        b = float(bm25_data.get("b", self.b))

        self._bm25 = BM25Okapi(corpus, k1=k1, b=b)
        self._doc_ids = doc_ids

    def limpiar(self) -> None:
        self._bm25 = None
        self._doc_ids = []

    def buscar(
        self, query: str, procesador, index: Dict[str, Set[int]], documents: Dict[int, dict], top_k: int
    ) -> List[int]:
        terminos = procesador.procesar(query)
        if not terminos or self._bm25 is None or not self._doc_ids:
            return []

        scores = self._bm25.get_scores(terminos)
        ranked = sorted(
            (
                (doc_id, float(score))
                for doc_id, score in zip(self._doc_ids, scores)
                if score > 0 and doc_id in documents
            ),
            key=lambda item: item[1],
            reverse=True,
        )
        return [doc_id for doc_id, _score in ranked[:top_k]]
