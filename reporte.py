"""MermaDSL · registro de ejecuciones (archivo CSV) y reporte PDF de la traducción (reportlab)."""
import csv
import io
import os
from datetime import datetime

from transpilador import fmt

RUTA_LOG = "registro_traducciones.csv"
COLUMNAS_LOG = ["fecha_hora", "estado", "etapa", "detalle"]


def registrar(r, ruta=RUTA_LOG):
    """Agrega una fila al archivo CSV de registro (se crea si no existe)."""
    nuevo = not os.path.exists(ruta)
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if nuevo:
            w.writerow(COLUMNAS_LOG)
        if r["valido"]:
            detalle = " | ".join(s.replace("\n", " ") for s in r["sql"]) + " | regla: " + \
                      "; ".join(reg["regla"] for reg in r["registros"])
        else:
            detalle = " | ".join(f"línea {l}, columna {c}: {m}" for l, c, m in r["errores"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "VÁLIDA" if r["valido"] else "INVÁLIDA", r["etapa"], detalle])


def leer_registro(ruta=RUTA_LOG):
    if not os.path.exists(ruta):
        return []
    with open(ruta, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


_REEMPLAZOS = {"⇒": "=>", "→": "->", "ε": "(vacía)", "↑": "^", "↓": "v", "…": "...", "Σ": "Sigma", "␣": "(espacio)", "≤": "<=", "≥": ">=", "—": "-", "–": "-"}


def latin1(s):
    """Las fuentes estándar del PDF solo tienen caracteres Latin-1: se reemplazan los demás."""
    s = str(s)
    for a, b in _REEMPLAZOS.items():
        s = s.replace(a, b)
    return s.encode("latin-1", "replace").decode("latin-1")


def _arbol_texto(n, nivel=0, out=None):
    out = [] if out is None else out
    lab = n.simbolo
    if n.token is not None and n.token["lexema"] != n.simbolo:
        lab += f"  «{n.token['lexema']}»"
    out.append("  " * nivel + lab)
    for h in n.hijos:
        _arbol_texto(h, nivel + 1, out)
    return out


def generar_pdf(r):
    """Reporte PDF de la traducción: ficha, resultado, tokens, derivación, árbol, atributos y SQL."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

    est = getSampleStyleSheet()
    h1, h2, nrm = est["Heading1"], est["Heading2"], est["BodyText"]
    mono = ParagraphStyle("mono", parent=nrm, fontName="Courier", fontSize=7.5, leading=9)
    peq = ParagraphStyle("peq", parent=nrm, fontSize=8, leading=10)
    esc = lambda s: latin1(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    ancho = A4[0] - 4 * cm

    def tabla(filas, cols):
        t = Table([[Paragraph(esc(c), peq) for c in f] for f in filas], colWidths=cols, repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbe5f1"))]))
        return t

    S = [Paragraph("MermaDSL · Reporte de la traducción", h1),
         Paragraph(esc("Transpilador de fichas de merma (DSL -> SQL) · Teoría de la Computación · caso de estudio Gourmet Express S.A.C."), nrm),
         Paragraph(f"Fecha y hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", nrm), Spacer(1, 6)]
    veredicto = "FICHA VÁLIDA: traducida a SQL" if r["valido"] else f"FICHA INVÁLIDA: el proceso se detuvo en el análisis {r['etapa']}"
    S += [Paragraph(f"<b>Resultado: {esc(veredicto)}</b>", h2), Paragraph("Ficha de entrada", h2), Preformatted(latin1(r["texto"].strip()), mono)]
    if r["errores"]:
        S += [Paragraph("Errores", h2)] + [Paragraph(esc(f"Línea {l}, columna {c}: {m}"), nrm) for l, c, m in r["errores"]]
    if r["tokens"]:
        S += [Paragraph("3.1 Análisis léxico", h2),
              tabla([["Línea", "Col.", "Lexema", "Token", "Campo"]] +
                    [[t["línea"], t["columna"], t["lexema"], t["token"], t["campo"]] for t in r["tokens"]],
                    [1.2 * cm, 1.2 * cm, 5 * cm, 4.5 * cm, ancho - 11.9 * cm])]
    if r["derivacion"]:
        S += [Paragraph("3.2 Análisis sintáctico (derivación por la izquierda, LL(1))", h2),
              Table([[Paragraph(esc(n), mono), Paragraph(esc("=> " + f), mono)] for n, f in r["derivacion"]],
                    colWidths=[1.2 * cm, ancho - 1.2 * cm],
                    style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                      ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))]
    if r["arbol"]:
        S += [Paragraph("Árbol sintáctico", h2), Preformatted(latin1("\n".join(_arbol_texto(r["arbol"]))), mono)]
    if r["atributos"]:
        S += [Paragraph("3.3 Análisis semántico (atributos)", h2),
              tabla([["Nodo", "Atributo", "Tipo", "Valor", "Regla"]] +
                    [[(f"{n.simbolo} ({n.token['lexema']})" if n.token else n.simbolo), a, t, fmt(v), rg]
                     for n, a, t, v, rg in r["atributos"]],
                    [4.5 * cm, 2.6 * cm, 2.4 * cm, ancho - 11 * cm, 1.5 * cm])]
    if r["valido"]:
        S += [Paragraph("Traducción a SQL", h2)] + [Paragraph(esc(q).replace("\n", "<br/>"), mono) for q in r["sql"]]
        S += [
              Paragraph("Regla aplicada: " + esc("; ".join(reg["regla"] for reg in r["registros"])), nrm)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                      title="Reporte de la traducción - MermaDSL").build(S)
    return buf.getvalue()
