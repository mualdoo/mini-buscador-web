import os
from typing import Optional, Set, Tuple, Union

from basic_text_processing import ProcesadorTextoPracticas
from spacy_text_processing import ProcesadorTextoSpacy

Procesador = Union[ProcesadorTextoPracticas, ProcesadorTextoSpacy]


from buscador_base import BuscadorInvertido, BuscadorStrategy
from buscador_bm25 import BuscadorBM25


def crear_procesador(
    tipo: Optional[str] = None, stopwords: Optional[Set[str]] = None, sufijos: Optional[Tuple[str, ...]] = None
) -> Procesador:
    seleccion = (tipo or os.getenv("PROCESADOR_TIPO", "base")).strip().lower()

    if seleccion in ("spacy"):
        return ProcesadorTextoSpacy(stopwords=stopwords, sufijos=sufijos)

    if seleccion in ("def"):
        return ProcesadorTextoPracticas(stopwords=stopwords, sufijos=sufijos)

    raise ValueError(f"Tipo de procesador no soportado: '{seleccion}'")


procesador = crear_procesador("spacy")


def crear_buscador(algoritmo: Optional[str] = None) -> BuscadorStrategy:
    seleccion = (algoritmo or os.getenv("ALGORITMO_BUSQUEDA", "bm25")).strip().lower()

    if seleccion in ("bm25", "bm25okapi"):
        return BuscadorBM25()

    if seleccion in ("invertido", "booleano", "base", "simple"):
        return BuscadorInvertido()

    raise ValueError(f"Algoritmo de búsqueda no soportado: '{seleccion}'")


buscador = crear_buscador("bm25")
