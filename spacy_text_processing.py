import hashlib
import re
import unicodedata
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Set, Tuple

import spacy

_RE_ETIQUETAS_HTML = re.compile(r"<[^>]+>")
_RE_NO_ALFABETICO = re.compile(r"[^a-z\s]")

_TABLA_TRADUCCION = str.maketrans(
    {
        "á": "a",
        "à": "a",
        "ä": "a",
        "â": "a",
        "é": "e",
        "è": "e",
        "ë": "e",
        "ê": "e",
        "í": "i",
        "ì": "i",
        "ï": "i",
        "î": "i",
        "ó": "o",
        "ò": "o",
        "ö": "o",
        "ô": "o",
        "ú": "u",
        "ù": "u",
        "ü": "u",
        "û": "u",
        "ñ": "n",
    }
)

STOPWORDS_ES: Set[str] = {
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


def _limpiar_forma(texto: str) -> str:
    texto = texto.lower()
    texto = _RE_ETIQUETAS_HTML.sub(" ", texto)
    texto = texto.translate(_TABLA_TRADUCCION)
    decompuesto = unicodedata.normalize("NFD", texto)
    texto = "".join(ch for ch in decompuesto if unicodedata.category(ch) != "Mn")
    texto = _RE_NO_ALFABETICO.sub(" ", texto)
    return " ".join(texto.split())


class ProcesadorTextoSpacy:
    """Usa spaCy para obtener lemas en español conservando la misma interfaz."""

    def __init__(
        self,
        modelo: str = "es_core_news_md",
        stopwords: Optional[Set[str]] = None,
        sufijos: Optional[Tuple[str, ...]] = None,
        usar_stopwords_spacy: bool = False,
        batch_size: int = 64,
    ) -> None:
        self.modelo_nombre = modelo
        self.nlp = spacy.load(modelo, disable=["ner", "parser"])
        self.batch_size = batch_size
        self.sufijos: Tuple[str, ...] = tuple(sufijos) if sufijos is not None else ()

        base_stops = set(stopwords) if stopwords is not None else set(STOPWORDS_ES)
        if usar_stopwords_spacy:
            spacy_stops = {_limpiar_forma(w) for w in self.nlp.Defaults.stop_words}
            base_stops.update(spacy_stops)
        self.stopwords: Set[str] = base_stops

    def normalizar(self, texto: str) -> str:
        """Limpia etiquetas HTML, acentos y signos; conserva la firma del método."""
        return _limpiar_forma(texto)

    def eliminar_stopwords(self, tokens: Iterable[str]) -> List[str]:
        stops = self.stopwords
        return [t for t in tokens if t not in stops]

    def stem_simple(self, palabra: str) -> str:
        """Obtiene el lema normalizado de una palabra suelta para mantener compatibilidad."""
        limpia = _limpiar_forma(palabra)
        if not limpia:
            return ""
        doc = self.nlp(limpia)
        if not doc:
            return limpia
        lema = doc[0].lemma_
        if not lema or lema == "-PRON-":
            lema = doc[0].text
        return _limpiar_forma(lema)

    def _extraer_lemas_doc(self, doc) -> List[str]:
        salida: List[str] = []
        for token in doc:
            if token.is_space or token.is_punct:
                continue
            base = token.lemma_ if (token.lemma_ and token.lemma_ != "-PRON-") else token.text
            limpio = _limpiar_forma(base)
            if not limpio:
                continue
            for subtoken in limpio.split():
                if subtoken and subtoken not in self.stopwords:
                    salida.append(subtoken)
        return salida

    def procesar(self, texto: str) -> List[str]:
        limpio = _RE_ETIQUETAS_HTML.sub(" ", texto.lower())
        limpio = " ".join(limpio.split())
        if not limpio:
            return []
        doc = self.nlp(limpio)
        return self._extraer_lemas_doc(doc)

    def crear_indice_invertido(self, documentos: Dict[int, str]) -> Dict[str, Set[int]]:
        """documentos: {doc_id: texto}. Devuelve {lema: {doc_id, ...}}."""
        indice: Dict[str, Set[int]] = defaultdict(set)
        doc_ids = list(documentos.keys())
        textos_preparados = [
            " ".join(_RE_ETIQUETAS_HTML.sub(" ", documentos[doc_id].lower()).split()) for doc_id in doc_ids
        ]

        for doc_id, doc in zip(doc_ids, self.nlp.pipe(textos_preparados, batch_size=self.batch_size)):
            for termino in set(self._extraer_lemas_doc(doc)):
                indice[termino].add(doc_id)

        return dict(indice)

    def processing_fingerprint(self) -> str:
        payload = repr((self.modelo_nombre, sorted(self.stopwords), self.sufijos))
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]
