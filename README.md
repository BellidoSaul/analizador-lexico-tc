# MermaDSL · Transpilador de fichas de merma (DSL → SQL)

Trabajo final de Teoría de la Computación. Caso de estudio: Gourmet Express S.A.C. (Ate, Lima).

| Archivo | Qué contiene |
|---|---|
| `automata.py` | Análisis léxico: ER → AFND (Thompson) → AFD (subconjuntos) completo con estado de error `qe`; tokens y analizador. |
| `gramatica.py` | Gramática G = (V, T, P, S), conjuntos PRIMERO/SIGUIENTE y tabla LL(1). |
| `transpilador.py` | Análisis sintáctico LL(1), análisis semántico (atributos, reglas S1–S9) y traducción a SQL. |
| `reporte.py` | Registro de ejecuciones (CSV) y reporte PDF de la traducción. |
| `app.py` | Aplicación web (Streamlit): A) Caso, B) Proceso interno, C) Resultado. |
| `tests/` | Pruebas automáticas (pytest); `tests/bateria.py` tiene las 38 fichas de laboratorio creadas por el equipo. |
| `medir_tiempos.py` | Mide el tiempo por ficha de la batería (50 repeticiones, mediana). |

Ejecutar en una computadora con Python 3:

```
pip install -r requirements.txt
pytest -v              # pruebas (83)
python medir_tiempos.py   # tiempos de la batería
python demo_consola.py    # plan B: ficha válida + 3 errores, sin interfaz web
streamlit run app.py   # aplicación
```
