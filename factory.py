import os
from typing import Optional, Set, Tuple, Union

from basic_text_processing import ProcesadorTextoPracticas
from spacy_text_processing import ProcesadorTextoSpacy

Procesador = Union[ProcesadorTextoPracticas, ProcesadorTextoSpacy]


def crear_procesador(
    tipo: Optional[str] = None, stopwords: Optional[Set[str]] = None, sufijos: Optional[Tuple[str, ...]] = None
) -> Procesador:
    seleccion = (tipo or os.getenv("PROCESADOR_TIPO", "base")).strip().lower()

    if seleccion in ("opt"):
        return ProcesadorTextoSpacy(stopwords=stopwords, sufijos=sufijos)

    if seleccion in ("def"):
        return ProcesadorTextoPracticas(stopwords=stopwords, sufijos=sufijos)

    raise ValueError(f"Tipo de procesador no soportado: '{seleccion}'")


procesador = crear_procesador("opt")
