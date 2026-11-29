# Buscador de Documentos — Fase 1

Maqueta funcional con **FastAPI** y frontend en **HTML + CSS + JavaScript simple**
(sin frameworks), con **Chart.js** vía CDN para las gráficas.

En esta fase **no hay indexación real ni algoritmo de recuperación**: los endpoints
devuelven datos simulados (`mock_data.py`) y la interfaz ya está completa.

## Estructura

```
busqueda-fase1/
├── main.py            # App FastAPI, modelos del contrato y endpoints
├── mock_data.py       # Corpus ficticio, consultas de prueba y métricas simuladas
├── requirements.txt
└── static/
    ├── index.html     # Vistas (inicio, resultados, documento) y modal de métricas
    ├── styles.css
    └── app.js
```

## Ejecución

Requiere Python 3.9 o superior.

```bash
python -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements.txt

python main.py
# equivalente: uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- En el mismo equipo: <http://localhost:8000>
- Desde otro dispositivo de la red local: `http://<IP-del-servidor>:8000`
  (por ejemplo, `ipconfig` en Windows o `ip a` en Linux para conocer la IP).
  Si no conecta, permite el puerto 8000 en el firewall del servidor.
- Documentación interactiva de la API: <http://localhost:8000/docs>

> **Chart.js se carga desde un CDN** (`cdn.jsdelivr.net`), así que el navegador
> que abra la aplicación necesita acceso a internet para ver las gráficas. Si la
> red local no tiene salida a internet, descarga `chart.umd.min.js` a `static/` y
> cambia la etiqueta `<script>` de `index.html`.

## Contrato de la API

### `GET /api/test-queries`

```json
{ "queries": [ { "id": 1, "text": "recuperación de información en documentos digitales" } ] }
```

### `GET /api/search?q=...&top_k=...`

`top_k`: entero entre 1 y 50 (por defecto 10). Devuelve como máximo `top_k` resultados.
La respuesta no incluye contador de resultados ni tiempo de búsqueda.

```json
{
  "query": "cambio climático y biodiversidad",
  "top_k": 10,
  "has_metrics": true,
  "results": [
    { "id": 16, "title": "...", "faculty": "...", "snippet": "..." }
  ],
  "metrics": {
    "k": 10,
    "total_relevant": 8,
    "relevant_retrieved": 5,
    "precision": 0.5,
    "recall": 0.625,
    "beta": 1.0,
    "f_beta": 0.5556,
    "cumulative": {
      "k": [1, 2, "..."],
      "precision": [1.0, 1.0, "..."],
      "recall": [0.125, 0.25, "..."],
      "f_beta": [0.2222, 0.4, "..."]
    },
    "p_at_k": { "k": [1, 3, 5, 10], "values": [1.0, 1.0, 0.8, 0.5] },
    "relevance": [true, true, false, "..."]
  }
}
```

Si `has_metrics` es `false`, `metrics` es `null` y el modal muestra un aviso.

La medida F se calcula como:

```
F_β = (1 + β²) · P · R / (β² · P + R)
```

El backend envía los valores con `beta = 1`; el frontend recalcula el valor y la
serie acumulada de F cuando el usuario cambia β en el modal.

### `GET /api/document/{doc_id}`

```json
{ "id": 16, "title": "...", "faculty": "...", "content": "Párrafos separados por una línea en blanco." }
```

Devuelve `404` si el documento no existe.

## Comportamiento de la simulación

- Los resultados son **deterministas**: la misma consulta devuelve siempre el mismo ranking.
- El corpus tiene 40 documentos ficticios de 8 facultades.
- En `mock_data.py`, la constante `ENABLE_METRICS_FOR_FREE_QUERIES` controla qué
  consultas tienen métricas:
  - `True` (por defecto): todas las consultas tienen métricas simuladas.
  - `False`: solo las consultas de prueba; el resto devuelve `has_metrics: false`,
    lo que permite ver el aviso del modal.

## Qué se reemplaza en la Fase 2

| Pieza actual | Se sustituye por |
|---|---|
| `mock_data.DOCUMENTS` / `DOCUMENTS_BY_ID` | Indexación real de archivos |
| `mock_data.mock_search()` | Algoritmo real de recuperación |
| Juicios de relevancia simulados | Juicios reales de las consultas de prueba |
| `mock_data.build_metrics()` | Se conserva: solo necesita la lista de relevancia por resultado y el total de relevantes |

Los modelos de `main.py` y todo `static/` deberían mantenerse sin cambios.
