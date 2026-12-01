"""
Buscador de documentos - servidor FastAPI.

Fase 2: los endpoints usan el índice JSON generado por `indexer.py` (script
independiente que NO se ejecuta desde la aplicación web). Los contratos que consume
el frontend son los mismos de la Fase 1.

Ejecución (accesible desde la red local):
    python main.py
    # o bien:
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config
from search_engine import engine

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

HOST = "0.0.0.0"  # escucha en todas las interfaces de red
PORT = 8000

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if engine.refresh():
        logger.info("Índice listo: %d documentos.", len(engine.documents))
    else:
        logger.warning(
            "No hay un índice utilizable en %s. Ejecuta: python indexer.py RUTA_CARPETA_RAIZ", config.INDEX_PATH
        )
    yield


app = FastAPI(
    title="Buscador de Documentos",
    description="Búsqueda por coincidencia exacta de términos sobre un índice invertido.",
    version="0.2.0-fase2",
    lifespan=lifespan,
)


# --------------------------------------------------------------------------- #
# Modelos del contrato (sin cambios respecto a la Fase 1)
# --------------------------------------------------------------------------- #
class TestQuery(BaseModel):
    id: int
    text: str


class TestQueriesResponse(BaseModel):
    queries: List[TestQuery]


class SearchResult(BaseModel):
    id: int
    title: str
    faculty: str
    snippet: str  # inicio del documento; el CSS lo limita a 2 renglones


class Cumulative(BaseModel):
    """Series acumuladas: el valor en la posición i se calcula con los primeros i resultados."""

    k: List[int]
    precision: List[float]
    recall: List[float]
    f_beta: List[float]


class PAtK(BaseModel):
    """Datos para la gráfica de barras de P@k."""

    k: List[int]
    values: List[float]


class Metrics(BaseModel):
    k: int  # cantidad de resultados evaluados (N)
    total_relevant: int  # relevantes totales para la consulta
    relevant_retrieved: int  # relevantes dentro de los N resultados
    precision: float
    recall: float
    beta: float
    f_beta: float
    cumulative: Cumulative
    p_at_k: PAtK
    relevance: List[bool]  # relevancia de cada resultado, en orden de ranking


class SearchResponse(BaseModel):
    query: str
    top_k: int
    has_metrics: bool  # False => `metrics` es null
    results: List[SearchResult]
    metrics: Optional[Metrics] = None


class LinkItem(BaseModel):
    id: int
    title: str


class DocumentResponse(BaseModel):
    id: int
    title: str
    faculty: str
    content: str
    word_count: int
    links: List[LinkItem] = []


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def require_index() -> None:
    """Recarga el índice si cambió en disco; responde 503 si no hay uno usable."""
    if not engine.refresh():
        raise HTTPException(status_code=503, detail="El índice no está disponible. Ejecuta indexer.py para generarlo.")


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """Sirve la aplicación web."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/test-queries", response_model=TestQueriesResponse)
def test_queries() -> TestQueriesResponse:
    """Consultas de prueba, leídas de test_queries.json."""
    return TestQueriesResponse(queries=[TestQuery(id=q["id"], text=q["text"]) for q in engine.test_queries()])


@app.get("/api/search", response_model=SearchResponse)
def search(
    q: str = Query(..., min_length=1, max_length=300, description="Consulta de búsqueda"),
    top_k: int = Query(10, ge=1, le=50, description="Máximo de resultados a devolver"),
    beta: float = Query(
        config.DEFAULT_BETA, gt=0, le=10, description="β de la medida F (opcional; el frontend no lo envía)"
    ),
) -> SearchResponse:
    """Búsqueda por coincidencia exacta de términos, con métricas cuando aplican."""
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="La consulta no puede estar vacía.")

    require_index()
    outcome = engine.run_search(query, top_k, beta)

    return SearchResponse(
        query=query,
        top_k=top_k,
        has_metrics=outcome["has_metrics"],
        results=[SearchResult(**result) for result in outcome["results"]],
        metrics=Metrics(**outcome["metrics"]) if outcome["metrics"] else None,
    )


@app.get("/api/document/{doc_id}", response_model=DocumentResponse)
def get_document(doc_id: int) -> DocumentResponse:
    """Documento completo."""
    require_index()
    doc = engine.get_document(doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado.")
    return DocumentResponse(**doc)


# Archivos estáticos (CSS, JS). Se monta al final para no tapar las rutas anteriores.
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT, reload=True)
