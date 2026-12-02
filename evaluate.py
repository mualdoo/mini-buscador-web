"""
Evaluación automática: ejecuta test_queries.json con 4 configuraciones
(BM25 / Invertido, con y sin PageRank) y resume por tipo de consulta.

Uso:
    python evaluate.py                       # k = 10, lambda de config.py
    python evaluate.py --k 5 --lambda 0.5
    python evaluate.py --k 10 --lambda 1.0
Salidas: consola, data/resultados_k{K}_l{LAMBDA}.json y .tex
"""

import argparse
import json
import sys
from pathlib import Path

import config
from search_engine import engine
from buscador_base import BuscadorInvertido
from buscador_bm25 import BuscadorBM25

SHORT_MAX = 3  # palabras: corta <= 3
MEDIUM_MAX = 6  # mediana 4-6, larga >= 7
TIPOS = ("corta", "mediana", "larga")
METRICAS = (("P", "Precisión"), ("R", "Exhaustividad"), ("F1", "Medida $F_1$"), ("AP", "MAP"))


def clasificar(item: dict) -> str:
    manual = str(item.get("type", "")).strip().lower()
    if manual in TIPOS:
        return manual
    n = len(item["text"].split())
    return "corta" if n <= SHORT_MAX else "mediana" if n <= MEDIUM_MAX else "larga"


def evaluar(ranking, relevantes, k):
    ranking = ranking[:k]
    aciertos, ap = 0, 0.0
    for pos, doc_id in enumerate(ranking, start=1):
        if doc_id in relevantes:
            aciertos += 1
            ap += aciertos / pos
    p = aciertos / len(ranking) if ranking else 0.0
    r = aciertos / len(relevantes) if relevantes else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    ap = ap / min(len(relevantes), k) if relevantes else 0.0
    return {"P": p, "R": r, "F1": f1, "AP": ap}


def crear_buscadores(data: dict, lam: float) -> dict:
    """Las variantes '+ PR' usan `lam`; las demás usan lambda = 0 (sin PageRank)."""
    buscadores = {}
    for nombre, clase in (("BM25", BuscadorBM25), ("Invertido", BuscadorInvertido)):
        # for con_pr in (False, True):
        b = clase()
        b.cargar_desde_indice(data)
        b.pagerank_lambda = lam
        buscadores[f"{nombre} + PR"] = b
    return buscadores


def promedio(filas, cfg, metrica):
    return sum(f["configs"][cfg][metrica] for f in filas) / len(filas) if filas else 0.0


def tabla_latex(resumen, nombres_cfg, k, lam):
    grupos = ["corta", "mediana", "larga", "todas"]
    salida = []
    for clave, titulo in METRICAS:
        salida += [
            "\\begin{table}[htbp]",
            "\\centering",
            f"\\caption{{{titulo} promedio con $k={k}$ y $\\lambda={lam:g}$}}"
            f"\\label{{tab:res-{clave.lower()}-k{k}}}",
            "\\begin{tabular}{l" + "c" * len(grupos) + "}",
            "\\toprule",
            "Configuración & " + " & ".join(g.capitalize() for g in grupos) + " \\\\",
            "\\midrule",
        ]
        for cfg in nombres_cfg:
            valores = " & ".join(f"{resumen[g][cfg][clave]:.3f}" for g in grupos)
            salida.append(f"{cfg} & {valores} \\\\")
        salida += ["\\bottomrule", "\\end{tabular}", "\\end{table}", ""]
    return "\n".join(salida)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evalúa todas las consultas de prueba.")
    parser.add_argument("--k", type=int, default=10, help="Cantidad de resultados evaluados (por defecto 10).")
    parser.add_argument(
        "--lambda",
        dest="lam",
        type=float,
        default=config.PAGERANK_LAMBDA,
        help=f"Peso de PageRank en las variantes '+ PR' (por defecto {config.PAGERANK_LAMBDA}, de config.py).",
    )
    args = parser.parse_args()

    if args.k <= 0:
        print("Error: --k debe ser mayor que 0.", file=sys.stderr)
        return 1
    if args.lam < 0:
        print("Error: --lambda no puede ser negativo.", file=sys.stderr)
        return 1

    if not engine.refresh():
        print("Índice no disponible. Ejecuta primero indexer.py", file=sys.stderr)
        return 1

    with open(config.INDEX_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    with open(config.TEST_QUERIES_PATH, "r", encoding="utf-8") as handle:
        consultas = json.load(handle)["queries"]

    buscadores = crear_buscadores(data, args.lam)
    detalle = []
    for item in consultas:
        relevantes = {int(x) for x in item.get("relevant", [])}
        fuera = [d for d in relevantes if d not in engine.documents]
        if fuera:
            print(f"Aviso: consulta {item.get('id')} tiene {len(fuera)} relevantes fuera del índice.", file=sys.stderr)
        fila = {
            "id": item.get("id"),
            "text": item["text"],
            "tipo": clasificar(item),
            "palabras": len(item["text"].split()),
            "total_relevantes": len(relevantes),
            "configs": {},
        }
        for nombre, buscador in buscadores.items():
            ranking = buscador.buscar(
                query=item["text"],
                procesador=engine.procesador,
                index=engine.index,
                documents=engine.documents,
                top_k=args.k,
            )
            fila["configs"][nombre] = evaluar(ranking, relevantes, args.k)
        detalle.append(fila)

    grupos = {"todas": detalle, **{t: [f for f in detalle if f["tipo"] == t] for t in TIPOS}}
    resumen = {
        g: {cfg: {m: promedio(filas, cfg, m) for m, _ in METRICAS} for cfg in buscadores} for g, filas in grupos.items()
    }

    # ---- Consola ---------------------------------------------------------- #
    print(f"\nResultados con k = {args.k}  (λ PageRank = {args.lam:g})")
    print(f"Tipos: corta <= {SHORT_MAX} palabras, mediana <= {MEDIUM_MAX}, larga > {MEDIUM_MAX}")
    for g, filas in grupos.items():
        print(f"\n== {g.upper()} ({len(filas)} consultas) ==")
        print(f"{'Configuración':<16}{'P':>8}{'R':>8}{'F1':>8}{'MAP':>8}")
        for cfg in buscadores:
            r = resumen[g][cfg]
            print(f"{cfg:<16}{r['P']:>8.3f}{r['R']:>8.3f}{r['F1']:>8.3f}{r['AP']:>8.3f}")

    # ---- Archivos --------------------------------------------------------- #
    # out_dir = Path(config.BASE_DIR) / "data"
    # out_dir.mkdir(exist_ok=True)
    # base = f"resultados_k{args.k}_l{args.lam:g}"
    # json_path, tex_path = out_dir / f"{base}.json", out_dir / f"{base}.tex"
    # with open(json_path, "w", encoding="utf-8") as handle:
    #     json.dump(
    #         {
    #             "k": args.k,
    #             "lambda": args.lam,
    #             "short_max": SHORT_MAX,
    #             "medium_max": MEDIUM_MAX,
    #             "resumen": resumen,
    #             "detalle": detalle,
    #         },
    #         handle,
    #         ensure_ascii=False,
    #         indent=2,
    #     )
    # with open(tex_path, "w", encoding="utf-8") as handle:
    #     handle.write(tabla_latex(resumen, list(buscadores), args.k, args.lam))
    # print(f"\nGuardado: {json_path} y {tex_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
