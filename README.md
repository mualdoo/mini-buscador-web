# Buscador de Documentos

Buscador de documentos en español sobre un corpus de 500 artículos. Combina un índice invertido, **BM25** y **PageRank** (NetworkX), y ofrece una API REST (FastAPI), una interfaz web y un script de evaluación con métricas de recuperación de información.

## Características

- Dos algoritmos de búsqueda intercambiables: **BM25** (`rank_bm25`) e **índice invertido** (+1 punto por término).
- **PageRank** calculado offline sobre un grafo de enlaces y aplicado a ambos algoritmos con la fórmula `score = base · (1 + λ · PR_norm)` (λ = 0.5 por defecto).
- Procesamiento de texto con **spaCy** (`es_core_news_md`).
- Indexación **offline**: el servidor solo lee el índice y lo recarga solo si el archivo cambia.
- Métricas por consulta: precisión, exhaustividad, F<sub>β</sub>, P@k y series acumuladas (con gráficas en la interfaz).
- Interfaz web con vistas de inicio, resultados y documento (con columna de enlaces).
- Evaluación automática de las consultas de prueba con distintos `k` y `λ`.

## Estructura

```
.
├── main.py                    # Servidor FastAPI y endpoints
├── config.py                  # Rutas y parámetros compartidos
├── factory.py                 # Creación del procesador y del buscador
├── indexer.py                 # Indexación offline + cálculo de PageRank
├── search_engine.py           # Carga del índice, búsqueda, métricas y documentos
├── buscador_base.py           # Interfaz, índice invertido y combinación con PageRank
├── buscador_bm25.py           # Buscador BM25
├── text_extraction.py         # Lectura y validación de los JSON de documentos
├── basic_text_processing.py   # Procesador de texto básico
├── spacy_text_processing.py   # Procesador de texto con spaCy
├── evaluate.py                # Evaluación automática
├── static/                    # index.html, styles.css, app.js
├── corpus/                    # Documentos JSON (500)
└── data/
    ├── graphs.json            # Grafo de enlaces (lista de adyacencia)
    ├── test_queries.json      # Consultas de prueba con relevantes
    └── opt_index.json         # Índice generado por indexer.py
```

## Requisitos

- Python 3.13
- Dependencias de `requirements.txt` (entre ellas FastAPI, Uvicorn, spaCy, `rank-bm25`, NumPy) y, para PageRank, `networkx` y `scipy`. `indexer.py` las necesita; el servidor no.
- Conexión a internet en el navegador: Chart.js se carga desde un CDN.

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install networkx scipy       # si aún no están en requirements.txt
```

El modelo de spaCy (`es_core_news_md`) ya figura en `requirements.txt`. Si hiciera falta instalarlo aparte:

```bash
python -m spacy download es_core_news_md
```

## Datos de entrada

### Documentos (`corpus/`)

Un JSON por documento. Los IDs deben ser enteros y coincidir con los del grafo.

```json
{
  "id": 1234567890,
  "title": "Gestión estratégica",
  "faculty": "Ciencias Económicas",
  "content": "Texto del documento...",
  "word_count": 1000,
  "links": {
    "2161547885": "Finanzas corporativas",
    "3324937955": "Recursos humanos"
  }
}
```

- `faculty` va sin el prefijo; la interfaz muestra "Facultad de {faculty}".
- `links` (`{id: título}`) solo se usa para mostrar enlaces en la interfaz. **No** alimenta PageRank.
- El corpus se generó pidiendo a una IA los nombres de 500 tópicos y obteniendo el contenido de cada uno con la API de Wikipedia, por lo que **no todos los documentos llegan a las 1000 palabras** solicitadas.

### Grafo (`data/graphs.json`)

Lista de adyacencia dirigida; es la fuente de PageRank.

```json
{
  "992970877": [1188852196, 2161547885, 1978203949],
  "1188852196": [2161547885, 3324937955]
}
```

### Consultas de prueba (`data/test_queries.json`)

```json
{
  "queries": [
    { "id": 1, "text": "Inteligencia artificial", "relevant": [2469261017, 200958057] }
  ]
}
```

Opcionalmente, cada consulta puede incluir `"type": "corta" | "mediana" | "larga"`; si no, se infiere por el número de palabras.

## Uso

### 1. Indexar (offline)

```bash
python indexer.py corpus
python indexer.py corpus --output data/opt_index.json --graph data/graphs.json
python indexer.py corpus --list-ids      # imprime la correspondencia ID -> archivo
```

Genera `data/opt_index.json` (escritura atómica) con el índice invertido, los datos de BM25, los puntajes de PageRank y los metadatos. Al terminar imprime un resumen; debe indicar 500 nodos con PageRank.

Hay que **reindexar** si cambia el corpus, el grafo, el procesamiento de texto o los parámetros `PAGERANK_ALPHA`, `PAGERANK_MAX_ITER` o `PAGERANK_TOL`. Cambiar `PAGERANK_LAMBDA` **no** requiere reindexar.

### 2. Iniciar el servidor

```bash
python main.py
# o bien:
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Abre `http://localhost:8000`. El servidor escucha en todas las interfaces, así que también es accesible desde la red local. Si el índice cambia en disco, se recarga en la siguiente petición.

### 3. Evaluar

```bash
python evaluate.py                       # k = 10, λ de config.py
python evaluate.py --k 5 --lambda 0.5
python evaluate.py --k 10 --lambda 1.0
python evaluate.py --k 10 --lambda 0     # sin PageRank
```

Ejecuta las consultas con cuatro configuraciones (BM25, BM25 + PR, Invertido, Invertido + PR) y reporta P, R, F<sub>1</sub> y MAP, global y por tipo de consulta (corta ≤ 3 palabras, mediana de 4 a 6, larga ≥ 7). Guarda `data/resultados_k{K}_l{LAMBDA}.json` y `.tex` (tablas con `booktabs`). El parámetro `--lambda` solo afecta a las variantes "+ PR".

## API

| Endpoint | Descripción |
|---|---|
| `GET /` | Aplicación web |
| `GET /api/test-queries` | Consultas de prueba (`id`, `text`) |
| `GET /api/search` | Parámetros: `q` (1–300 caracteres), `top_k` (1–50, por defecto 10), `beta` (0 < β ≤ 10, por defecto 1). Devuelve `results` (`id`, `title`, `faculty`, `snippet`), `has_metrics` y `metrics` (o `null`) |
| `GET /api/document/{id}` | Documento completo: `title`, `faculty`, `content`, `word_count` y `links` (`[{id, title}]`, solo documentos indexados) |

Códigos de error: `503` si no hay índice (ejecuta `indexer.py`), `404` si el documento no existe, `422` si la consulta es vacía o inválida. La documentación interactiva está en `/docs`.

## Configuración

Los parámetros están en `config.py`. Las rutas pueden sobrescribirse con variables de entorno.

| Variable | Por defecto | Entorno |
|---|---|---|
| `CORPUS_PATH` | `corpus/` | `CORPUS_PATH` |
| `INDEX_PATH` | `data/opt_index.json` | `BUSQUEDA_INDEX_PATH` |
| `TEST_QUERIES_PATH` | `data/test_queries.json` | `BUSQUEDA_TEST_QUERIES_PATH` |
| `GRAPH_PATH` | `data/graphs.json` | `BUSQUEDA_GRAPH_PATH` |
| `PAGERANK_LAMBDA` | 0.5 | — |
| `PAGERANK_ALPHA` | 0.85 | — |
| `PAGERANK_MAX_ITER` | 100 | — |
| `PAGERANK_TOL` | 1e-6 | — |
| `SNIPPET_LENGTH` | 300 | — |
| `DEFAULT_BETA` | 1.0 | — |
| `P_AT_K_CUTOFFS` | (1, 3, 5, 10) | — |
| `EXPECTED_FACULTIES` | 25 | — |
| `ENABLE_FREE_QUERY_HEURISTIC` | `True` | — |

### Cambiar de algoritmo o de procesador

`factory.py` crea las instancias que usa el servidor con valores fijos en el código:

```python
procesador = crear_procesador("spacy")
buscador = crear_buscador("bm25")        # o "invertido"
```

Para cambiar de algoritmo, edita ese argumento (por ejemplo, `crear_buscador("invertido")`). Las variables de entorno `ALGORITMO_BUSQUEDA` y `PROCESADOR_TIPO` solo se leen cuando se llama a las funciones sin argumento, por lo que con las líneas anteriores no tienen efecto.

## Cómo funciona

1. **Indexación:** `indexer.py` extrae el texto de cada JSON, lo procesa (tokenización y lematización), construye el índice invertido y los datos de BM25, calcula PageRank sobre `graphs.json` y guarda todo en un solo JSON.
2. **PageRank:** se construye un grafo dirigido con NetworkX restringido a los documentos del corpus (los enlaces a IDs externos se descartan con un aviso) y se normaliza con min-max a [0, 1]. Los documentos sin presencia en el grafo reciben el valor mínimo.
3. **Búsqueda:** cada buscador calcula su puntaje base (BM25 o conteo de términos) para todos los candidatos, lo combina con `1 + λ · PR_norm` y ordena de mayor a menor; en un empate exacto gana el menor ID. Después se corta a `top_k`.
4. **Métricas:** si la consulta está en el catálogo, se usan sus relevantes. Para consultas libres, la heurística considera relevantes los documentos que contienen todos los términos (activable con `ENABLE_FREE_QUERY_HEURISTIC`); si ninguno los contiene, la respuesta no lleva métricas.

## Verificación manual

No hay pruebas automatizadas. Tras indexar, conviene comprobar que:

- `pagerank.normalized` tiene 500 entradas, con mínimo 0 y máximo 1, y que la suma de `pagerank.raw` es aproximadamente 1.
- Al iniciar el servidor no aparece el aviso "El índice no trae 'pagerank'" ni el de huella de procesamiento inconsistente.
- Con el buscador invertido, los documentos con el mismo conteo de términos se ordenan por PageRank y no por ID.

## Limitaciones

- Corpus generado de forma automática: las longitudes varían y no todos los documentos alcanzan las 1000 palabras.
- Evaluación con 30 consultas (10 por tipo): las diferencias pequeñas no son concluyentes.
- Las métricas de consultas libres son aproximadas (la relevancia se infiere por coincidencia de términos).
- Búsqueda léxica sobre lemas, sin componente semántico.
- Chart.js se carga desde un CDN, por lo que las gráficas requieren internet en el cliente.