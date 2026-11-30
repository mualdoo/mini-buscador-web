"""
Procesamiento de texto: normalización, stopwords, stemming simple e índice invertido.

Es la lógica de la práctica anterior, sin cambios de comportamiento. La usan tanto
el indexador como el buscador: ambos DEBEN procesar el texto exactamente igual.
Si modificas STOPWORDS_ES, SUFIJOS o `normalizar`, vuelve a ejecutar `indexer.py`.

IMPORTANTE: las listas STOPWORDS_ES y SUFIJOS de abajo son PROVISIONALES (una lista
estándar de español). Reemplázalas por las de tu práctica. Como `normalizar` elimina
los acentos, ambas deben escribirse SIN acentos y en minúsculas. Los sufijos deben ir
ordenados del más largo al más corto, porque se aplica el primero que coincida.
"""

import hashlib
import re
from collections import defaultdict
from typing import Dict, List, Set

STOPWORDS_ES = {
    "a",
    "al",
    "algo",
    "algun",
    "alguna",
    "algunas",
    "alguno",
    "algunos",
    "ante",
    "antes",
    "como",
    "con",
    "contra",
    "cual",
    "cuando",
    "de",
    "del",
    "desde",
    "donde",
    "durante",
    "e",
    "el",
    "ella",
    "ellas",
    "ellos",
    "en",
    "entre",
    "era",
    "eran",
    "es",
    "esa",
    "esas",
    "ese",
    "eso",
    "esos",
    "esta",
    "estas",
    "este",
    "esto",
    "estos",
    "fue",
    "fueron",
    "ha",
    "han",
    "hasta",
    "hay",
    "la",
    "las",
    "le",
    "les",
    "lo",
    "los",
    "mas",
    "me",
    "mi",
    "mis",
    "mucho",
    "muy",
    "nada",
    "ni",
    "no",
    "nos",
    "nosotros",
    "o",
    "otra",
    "otras",
    "otro",
    "otros",
    "para",
    "pero",
    "poco",
    "por",
    "porque",
    "que",
    "quien",
    "quienes",
    "se",
    "sea",
    "sean",
    "segun",
    "ser",
    "si",
    "sido",
    "sin",
    "sobre",
    "solo",
    "son",
    "su",
    "sus",
    "tambien",
    "tanto",
    "te",
    "tiene",
    "tienen",
    "todo",
    "todos",
    "tu",
    "tus",
    "un",
    "una",
    "unas",
    "uno",
    "unos",
    "y",
    "ya",
    "yo",
}

SUFIJOS = (
    "aciones",
    "amientos",
    "imientos",
    "amiento",
    "imiento",
    "adores",
    "adoras",
    "idades",
    "mente",
    "acion",
    "ador",
    "adora",
    "idad",
    "ando",
    "iendo",
    "ados",
    "adas",
    "idos",
    "idas",
    "ante",
    "ar",
    "er",
    "ir",
    "es",
    "s",
)


def normalizar(texto):
    texto = texto.lower()
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = re.sub(r"[áàä]", "a", texto)
    texto = re.sub(r"[éèë]", "e", texto)
    texto = re.sub(r"[íìï]", "i", texto)
    texto = re.sub(r"[óòö]", "o", texto)
    texto = re.sub(r"[úùü]", "u", texto)
    texto = re.sub(r"[ñ]", "n", texto)
    texto = re.sub(r"[^a-z\s]", " ", texto)
    return " ".join(texto.split())


def eliminar_stopwords(tokens):
    return [t for t in tokens if t not in STOPWORDS_ES]


def stem_simple(palabra):
    for sufijo in SUFIJOS:
        if palabra.endswith(sufijo) and len(palabra) > len(sufijo) + 2:
            return palabra[: -len(sufijo)]
    return palabra


def procesar(texto):
    normalizado = normalizar(texto)
    tokens = normalizado.split()
    sin_stopwords = eliminar_stopwords(tokens)
    stems = [stem_simple(t) for t in sin_stopwords]
    return stems


def crear_indice_invertido(documentos: Dict[int, str]) -> Dict[str, Set[int]]:
    """documentos: {doc_id: texto}. Devuelve {término: {doc_id, ...}}."""
    indice = defaultdict(set)
    for doc_id, texto in documentos.items():
        for termino in set(procesar(texto)):
            indice[termino].add(doc_id)
    return dict(indice)


def processing_fingerprint() -> str:
    """
    Huella de la configuración de procesamiento. El indexador la guarda en el índice
    y el servidor la compara al cargarlo para avisar si cambiaron las stopwords o los
    sufijos sin reindexar.
    """
    payload = repr((sorted(STOPWORDS_ES), SUFIJOS))
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]
