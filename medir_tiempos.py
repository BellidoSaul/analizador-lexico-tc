"""Ejecuta la batería de laboratorio y mide el tiempo de procesamiento por ficha (python medir_tiempos.py)."""
import platform
import statistics
import sys
import time

import os  # noqa: E402
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.join(AQUI, "tests")]
from bateria import BATERIA  # noqa: E402
from test_transpilador import HOY  # noqa: E402
from transpilador import procesar  # noqa: E402

REPETICIONES = 50
procesar(BATERIA[0][1], HOY)                      # primera ejecución: construye los autómatas (no se mide)
filas, aciertos = [], 0
for nombre, texto, esperado in BATERIA:
    tiempos = []
    for _ in range(REPETICIONES):
        t0 = time.perf_counter()
        r = procesar(texto, HOY)
        tiempos.append((time.perf_counter() - t0) * 1000)
    ok = r["etapa"] == esperado
    aciertos += ok
    filas.append((nombre, esperado, r["etapa"], ok, statistics.median(tiempos)))
print(f"Entorno: Python {platform.python_version()} · {platform.system()} · {REPETICIONES} repeticiones por ficha (mediana)")
for nombre, esp, obt, ok, ms in filas:
    print(f"{nombre:42} esperado={esp:11} obtenido={obt:11} {'OK' if ok else 'FALLA'} {ms:6.2f} ms")
print(f"Fichas: {len(BATERIA)} · resultado esperado: {aciertos}/{len(BATERIA)}")
for grupo in ("traducción", "léxico", "sintáctico", "semántico"):
    ms = [f[4] for f in filas if f[1] == grupo]
    print(f"  {grupo:11} {len(ms):2} fichas · mediana {statistics.median(ms):.2f} ms · máximo {max(ms):.2f} ms")
