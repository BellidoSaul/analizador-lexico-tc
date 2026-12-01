"""MermaDSL · aplicación web (Streamlit) del transpilador de fichas de merma: DSL → SQL.

Estructura según la guía «Tips de proyecto»: A) Caso, B) Proceso interno (3.1 léxico, 3.2 sintáctico, 3.3 semántico,
traducción) y C) Resultado (traducción a SQL y reporte PDF).
"""
import pandas as pd
import streamlit as st

import gramatica as G
from automata import RESERVADAS, a_dot, a_jff, automatas, construir, quintupla, tabla_afd, tabla_afnd
from reporte import RUTA_LOG, generar_pdf, leer_registro, registrar
from transpilador import CATALOGO_CAUSAS, PRIM, SIG, TABLA, arbol_a_dot, fmt, procesar

st.set_page_config(page_title="MermaDSL · Transpilador de fichas de merma", layout="wide")


def plantilla(umbral="10 kg", cantidad="12", unidad="kg", **cambios):
    campos = {"CODIGO": "P0012", "PRODUCTO": '"Harina de trigo"', "LOTE": "L2045", "CANTIDAD": cantidad, "UNIDAD": unidad,
              "CAUSA": '"rotura de empaque"', "FECHA_INCIDENTE": "10/11/2026", "FECHA_REGISTRO": "11/11/2026",
              "RESPONSABLE": "OP015"}
    campos.update(cambios)
    return ("MERMA {\n" + "".join(f"  {k} {v}\n" for k, v in campos.items())
            + f"  SI CANTIDAD > {umbral} ENTONCES REQUIERE_AUTORIZACION\n}}")


EJEMPLOS = {
    "Ficha válida (ejemplo del informe)": plantilla(),
    "Plantilla de Calidad · secos (umbral 10 kg)": plantilla(),
    "Plantilla de Calidad · refrigerados (umbral 5 kg)": plantilla("5 kg", "3", PRODUCTO='"Pollo entero"', CODIGO="P0340",
                                                                  CAUSA='"vencimiento"'),
    "Plantilla de Calidad · líquidos (umbral 20 l)": plantilla("20 l", "25", "l", PRODUCTO='"Leche UHT"', CODIGO="P0102",
                                                              CAUSA='"derrame"'),
    "Error léxico: «12kg» (número y unidad juntos)": plantilla().replace("CANTIDAD 12\n  UNIDAD kg", "CANTIDAD 12kg\n  UNIDAD kg"),
    "Error sintáctico: UNIDAD antes de CANTIDAD": plantilla().replace("  CANTIDAD 12\n  UNIDAD kg", "  UNIDAD kg\n  CANTIDAD 12"),
    "Error semántico: fecha 31/02/2026 inexistente": plantilla(FECHA_INCIDENTE="31/02/2026"),
    "Error semántico: LOTE con un código de producto": plantilla(LOTE="P2045"),
}

# ------------------------------------------------------------------ A) CASO
st.title("MermaDSL · Transpilador de fichas de merma (DSL → SQL)")
st.caption("Teoría de la Computación · caso de estudio: Gourmet Express S.A.C. (Ate, Lima) · "
           "Léxico (ER → AFND → AFD) → Sintáctico (GLC LL(1)) → Semántico (atributos) → Traducción a SQL")
st.header("A) Caso: ficha de merma")
st.markdown(
    "El operario o el supervisor escribe la **ficha de merma** en el lenguaje MermaDSL (o carga un archivo .txt). "
    "El **transpilador** la procesa en cuatro fases: el **análisis léxico** separa los lexemas y los clasifica con un AFD por "
    "cada expresión regular; el **análisis sintáctico** comprueba con la gramática libre de contexto (analizador LL(1)) que los "
    "campos estén completos y en orden y construye el árbol; el **análisis semántico** valida las reglas de negocio y evalúa la "
    "regla SI … ENTONCES; y la **traducción** genera la sentencia **SQL** (INSERT). Si una fase encuentra un error, el proceso se "
    "detiene e informa la **fase, la línea y la columna**. MermaDSL y SQL son lenguajes de alto nivel: por eso es un "
    "**transpilador** y no un compilador.")

modo = st.radio("Ingreso de datos", ["Escribir la ficha", "Cargar un archivo .txt"], horizontal=True)
if modo == "Cargar un archivo .txt":
    archivo = st.file_uploader("Ficha de merma (.txt)", type=["txt"])
    texto = archivo.getvalue().decode("utf-8", errors="replace") if archivo else ""
    if archivo:
        st.text_area("Contenido cargado", texto, height=300, disabled=True)
else:
    ej = st.selectbox("Ejemplos y plantillas", list(EJEMPLOS))
    texto = st.text_area("Ficha en MermaDSL (un campo por línea)", EJEMPLOS[ej], height=320, key=f"txt_{ej}")

if st.button("Analizar y traducir", type="primary"):
    r = procesar(texto)
    try:
        registrar(r)
    except OSError:
        pass
    st.session_state["r"] = r
r = st.session_state.get("r") or procesar(texto)

if r["valido"]:
    st.success(f"Ficha válida: superó los análisis léxico, sintáctico y semántico y se tradujo a SQL "
               f"({len(r['sql'])} sentencia{'s' if len(r['sql']) > 1 else ''}).")
else:
    st.error(f"Ficha inválida: el proceso se detuvo en el análisis {r['etapa']}.")
    for lin, col, msg in r["errores"]:
        st.error(f"Fase: {r['etapa']} · línea {lin if lin else '—'}, columna {col if col else '—'} · {msg}")

# ------------------------------------------------------------------ B) PROCESO INTERNO
st.header("B) Proceso interno")
t_lex, t_sin, t_sem, t_tra = st.tabs(["3.1 Análisis léxico", "3.2 Análisis sintáctico", "3.3 Análisis semántico", "Traducción"])

with t_lex:
    st.subheader("Secuencia de tokens reconocidos (salida del analizador léxico)")
    if r["tokens"]:
        st.dataframe(pd.DataFrame([{"Línea": t["línea"], "Columna": t["columna"], "Lexema": t["lexema"], "Token": t["token"],
                                    "Campo (códigos)": t["campo"], "Recorrido del AFD": " → ".join(t["camino"])}
                                   for t in r["tokens"]]), hide_index=True)
    else:
        st.info("No hay lexemas válidos para mostrar.")

    st.subheader("Tokens (agrupadores) y lexemas")
    st.dataframe(pd.DataFrame([
        {
            "Token (agrupador)": "T_PALABRA_RESERVADA",
            "Campos / lexemas que agrupa": ", ".join(RESERVADAS),
            "Ejemplos reales": "MERMA, CODIGO, LOTE",
        },
        {
            "Token (agrupador)": "T_CODIGO",
            "Campos / lexemas que agrupa": "codigo_producto, lote, responsable",
            "Ejemplos reales": "P0012, L2045, OP015",
        },
        {
            "Token (agrupador)": "T_CADENA",
            "Campos / lexemas que agrupa": "producto, causa",
            "Ejemplos reales": '"Harina de trigo", "rotura de empaque"',
        },
        {
            "Token (agrupador)": "T_NUMERO",
            "Campos / lexemas que agrupa": "cantidad, umbral de la regla",
            "Ejemplos reales": "12, 10",
        },
        {
            "Token (agrupador)": "T_UNIDAD",
            "Campos / lexemas que agrupa": "unidad (de la cantidad y de la regla)",
            "Ejemplos reales": "kg, g, l, ml, und",
        },
        {
            "Token (agrupador)": "T_FECHA",
            "Campos / lexemas que agrupa": "fecha_incidente, fecha_registro",
            "Ejemplos reales": "10/11/2026, 11/11/2026",
        },
        {
            "Token (agrupador)": "T_OPERADOR_REL",
            "Campos / lexemas que agrupa": "operador relacional de la regla (>, >=)",
            "Ejemplos reales": ">, >=",
        },
        {
            "Token (agrupador)": "T_DELIMITADOR",
            "Campos / lexemas que agrupa": "llaves de inicio y fin de ficha ({, })",
            "Ejemplos reales": "{, }",
        },
    ]), hide_index=True)

    st.subheader("Expresiones regulares por autómata (AFND / AFD)")
    st.dataframe(pd.DataFrame([
        {
            "Token": t,
            "Campo / lexemas": ", ".join(RESERVADAS) if t == "T_PALABRA_RESERVADA" else c,
            "Expresión regular": er,
            "Ejemplo real": ej,
        }
        for t, c, er, ej, _, _ in automatas()
    ]), hide_index=True)
    st.caption("Nota: El token agrupador T_CODIGO utiliza 3 expresiones regulares disjuntas (una por tipo de código) "
               "para validar su prefijo y longitud exacta desde el análisis léxico.")

    st.subheader("Autómatas de cada expresión regular")
    opciones = {f"{t} · {c}": (er, ej) for t, c, er, ej, _, _ in automatas()}
    opciones["Ejemplo: palabra reservada MERMA"] = ("MERMA", "MERMA")
    nombre = st.selectbox("Expresión regular", list(opciones))
    er, ejemplo = opciones[nombre]
    afnd, afd = construir(er)
    st.markdown(f"**ER:** `{er}` · **ejemplo:** `{ejemplo}`")
    c1, c2 = st.columns(2)
    for col, a, titulo in ((c1, afnd, "AFND (Thompson, con ε)"), (c2, afd, "AFD completo (subconjuntos, con estado de error qe)")):
        with col:
            st.markdown(f"#### {titulo}")
            st.graphviz_chart(a_dot(a))
            q = quintupla(a)
            st.markdown(f"Q = {q['Q']}  \nq0 = {q['q0']} · F = {q['F']}")
            cab, filas = tabla_afnd(a) if a.es_afnd else tabla_afd(a)
            st.dataframe(pd.DataFrame(filas, columns=cab), hide_index=True)
            st.download_button("Descargar para JFLAP (.jff)", a_jff(a), f"{nombre.split(' ·')[0]}_{'AFND' if a.es_afnd else 'AFD'}.jff",
                               "application/xml", key=f"jff_{nombre}_{a.es_afnd}")
    st.caption("Las etiquetas listan los símbolos separados por comas; «otro» lleva al estado de error qe; Σ_texto = letras, tildes, ñ, "
               "dígitos y . / ( ) -.")

with t_sin:
    st.subheader("Gramática libre de contexto G = (V, T, P, S)")
    st.markdown(f"- **V** = {{{', '.join(G.V)}}}\n- **T** (salen de los tokens) = {{{', '.join(G.T)}}}\n- **S** = {G.S}")
    st.code("\n".join(f"{n}: {v} → {' '.join(c) if c else 'ε'}" for n, v, c in G.P), language="text")
    with st.expander("Conjuntos PRIMERO y SIGUIENTE y tabla LL(1)"):
        st.dataframe(pd.DataFrame([{"Variable": v, "PRIMERO": "{" + ", ".join(sorted(PRIM[v])) + "}",
                                    "SIGUIENTE": "{" + ", ".join(sorted(SIG[v])) + "}"} for v in G.V]), hide_index=True)
        st.dataframe(pd.DataFrame([{"Variable": v, "Siguiente token": a, "Producción": n} for (v, a), n in TABLA.items()]),
                     hide_index=True)
    if r["derivacion"]:
        st.subheader("Derivación por la izquierda")
        st.code("\n\n".join(f"{n:>4} ⇒ {f}" for n, f in r["derivacion"]), language="text")
    if r["arbol"]:
        st.subheader("Árbol sintáctico")
        st.graphviz_chart(arbol_a_dot(r["arbol"]))
    elif r["etapa"] == "sintáctico":
        for lin, col, msg in r["errores"]:
            st.error(f"Línea {lin}, columna {col}: {msg}")
    else:
        st.info("El árbol se construye cuando el análisis léxico es correcto.")

with t_sem:
    st.subheader("Reglas semánticas")
    st.dataframe(pd.DataFrame([
        ("S1", "El código corresponde a su palabra reservada (CODIGO, LOTE, RESPONSABLE)", "↓ esperado / ↑ tipo"),
        ("S2", "La cantidad es mayor que cero", "↑ val"),
        ("S3", "El umbral de la regla es mayor que cero", "↑ umbral"),
        ("S4", "La causa está en el catálogo: " + ", ".join(CATALOGO_CAUSAS), "↑ val"),
        ("S5", "Cada fecha existe en el calendario", "↑ fecha"),
        ("S6", "La fecha del incidente no es posterior a la de registro", "↑ fecha"),
        ("S7", "La fecha de registro no es posterior al día de procesamiento", "↑ fecha"),
        ("S8", "La unidad de la regla es de la misma magnitud que la de la ficha (convierte g↔kg, ml↔l)", "↓ unidad / ↑ cantidad_conv"),
        ("S9", "Evalúa la regla y calcula requiere_autorizacion", "↓ cantidad / ↑ valor, requiere")],
        columns=["Regla", "Qué verifica o calcula", "Atributos (↑ sintetizado, ↓ heredado)"]), hide_index=True)
    if r["atributos"]:
        st.subheader("Atributos calculados")
        st.dataframe(pd.DataFrame([{"Nodo": (f"{n.simbolo} ({n.token['lexema']})" if n.token else n.simbolo), "Atributo": a,
                                    "Tipo": ("↓ " if t == "heredado" else "↑ ") + t, "Valor": fmt(v), "Regla": rg}
                                   for n, a, t, v, rg in r["atributos"]]), hide_index=True)
        st.subheader("Árbol semántico (árbol anotado)")
        st.graphviz_chart(arbol_a_dot(r["arbol"], anotado=True))
    if r["etapa"] == "semántico" and r["errores"]:
        for lin, col, msg in r["errores"]:
            st.error(f"Línea {lin}, columna {col}: {msg}")
    elif not r["atributos"]:
        st.info("El análisis semántico se ejecuta cuando los análisis léxico y sintáctico son correctos.")

with t_tra:
    st.markdown("La traducción genera una sentencia **INSERT** por cada ficha válida (MermaDSL y SQL son lenguajes de alto nivel: "
                "transpilación). La cantidad se guarda en la unidad en que se escribió; la conversión solo se usa para evaluar la regla.")
    if r["valido"]:
        for s in r["sql"]:
            st.code(s, language="sql")
    else:
        st.info("No hay traducción: la ficha no es válida.")

# ------------------------------------------------------------------ C) RESULTADO
st.header("C) Resultado")
if r["valido"]:
    st.markdown("**Traducción a SQL**")
    st.code("\n\n".join(r["sql"]), language="sql")
    st.markdown("**Regla aplicada:** " + "; ".join(reg["regla"] for reg in r["registros"]))
c1, c2 = st.columns(2)
if r["valido"]:
    c1.download_button("Descargar SQL", "\n\n".join(r["sql"]), "mermas.sql", "text/plain")
try:
    c2.download_button("Descargar reporte PDF de la traducción", generar_pdf(r), "reporte_traduccion.pdf", "application/pdf")
except Exception as e:  # el reporte no debe tumbar la aplicación
    c2.warning(f"No se pudo generar el PDF: {e}")
with st.expander(f"Registro de ejecuciones (archivo {RUTA_LOG})"):
    filas = leer_registro()
    if filas:
        st.dataframe(pd.DataFrame(filas), hide_index=True)
    else:
        st.info("Aún no hay ejecuciones registradas. Pulse «Analizar y traducir».")
