"""MermaDSL · transpilador: análisis sintáctico LL(1), análisis semántico (gramática de atributos) y traducción a SQL.

Usa el análisis léxico de automata.py y la gramática y la tabla LL(1) de gramatica.py.
"""
from datetime import date

import gramatica as G
from automata import tokenizar

PRIM, SIG, TABLA, _ = G.calcular()
CATALOGO_CAUSAS = ["vencimiento", "rotura de empaque", "contaminación", "derrame", "mal estado"]
MAGNITUD = {"kg": "masa", "g": "masa", "l": "volumen", "ml": "volumen", "und": "conteo"}
A_BASE = {"kg": 1000, "g": 1, "l": 1000, "ml": 1, "und": 1}          # factor a g, ml o und
COLUMNAS = ["codigo_producto", "producto", "lote", "cantidad", "unidad", "causa", "fecha_incidente", "fecha_registro",
            "responsable", "requiere_autorizacion"]


# ---------------------------------------------------------------- árbol
class Nodo:
    def __init__(self, simbolo, token=None):
        self.simbolo = simbolo          # variable <…> o terminal
        self.token = token              # dict del léxico (solo hojas terminales)
        self.hijos = []
        self.attrs = {}                 # atributos semánticos calculados
        self.tipos = {}                 # atributo -> "heredado" | "sintetizado"

    def hoja(self):
        return self.token is not None or not self.hijos

    def pos(self):
        """(línea, columna) del primer token del subárbol."""
        if self.token:
            return self.token["línea"], self.token["columna"]
        for h in self.hijos:
            p = h.pos()
            if p:
                return p
        return None


def terminal_de(tok):
    """Terminal de la gramática que corresponde a un token del léxico."""
    if tok["token"] in ("T_PALABRA_RESERVADA", "T_DELIMITADOR", "T_OPERADOR_REL"):
        return tok["lexema"]
    return tok["token"]


# ---------------------------------------------------------------- sintáctico (LL(1) dirigido por la tabla)
def _fin(tokens):
    """Posición justo después del último token (para errores de «fin de archivo»)."""
    if not tokens:
        return 1, 1
    t = tokens[-1]
    return t["línea"], t["columna"] + len(t["lexema"])


def analizar_sintaxis(tokens):
    """Analizador descendente predictivo con pila y la tabla M de gramatica.py.
    Devuelve (árbol, derivación por la izquierda [(producción, forma sentencial)], errores)."""
    entrada = tokens + [{"token": "$", "lexema": "$", "línea": None, "columna": None}]
    raiz = Nodo(G.S)
    pila = [("$", None), (G.S, raiz)]
    i, derivacion, forma = 0, [], [G.S]
    while pila:
        simbolo, nodo = pila.pop()
        tok = entrada[i]
        a = "$" if tok["token"] == "$" else terminal_de(tok)
        if simbolo == "$":
            if a == "$":
                return raiz, derivacion, []
            return None, derivacion, [(tok["línea"], tok["columna"],
                                       f"Error sintáctico: sobra «{tok['lexema']}»; el archivo debía terminar")]
        if simbolo not in G.V:                         # terminal: debe coincidir con el token actual
            if simbolo == a:
                nodo.token = tok
                i += 1
                continue
            donde = "el fin del archivo" if a == "$" else f"«{tok['lexema']}»"
            lin, col = (tok["línea"], tok["columna"]) if a != "$" else _fin(tokens)
            return None, derivacion, [(lin, col, f"Error sintáctico: se esperaba {simbolo} y se encontró {donde}")]
        num = TABLA.get((simbolo, a))
        if num is None:                                # celda vacía de la tabla LL(1)
            esperados = sorted(t for (v, t) in TABLA if v == simbolo)
            donde = "el fin del archivo" if a == "$" else f"«{tok['lexema']}»"
            lin, col = (tok["línea"], tok["columna"]) if a != "$" else _fin(tokens)
            return None, derivacion, [(lin, col, f"Error sintáctico: en {simbolo} se esperaba {' o '.join(esperados)} "
                                                 f"y se encontró {donde}")]
        cuerpo = next(c for n, v, c in G.P if n == num)
        k = forma.index(simbolo)                       # variable más a la izquierda
        forma = forma[:k] + cuerpo + forma[k + 1:]
        derivacion.append((num, " ".join(forma) if forma else "ε"))
        hijos = [Nodo(s) for s in cuerpo] or [Nodo("ε")]
        nodo.hijos = hijos
        for s, h in reversed(list(zip(cuerpo, hijos))):
            pila.append((s, h))
    return None, derivacion, [(None, None, "Error sintáctico: la pila terminó antes que la entrada")]


# ---------------------------------------------------------------- semántico (gramática de atributos)
def _hijo(n, simbolo):
    return next(h for h in n.hijos if h.simbolo == simbolo)


def _fecha(lex):
    d, m, a = (int(x) for x in lex.split("/"))
    try:
        return date(a, m, d)
    except ValueError:
        return None


def analizar_semantica(raiz, hoy=None):
    """Recorre el árbol, calcula atributos heredados (↓) y sintetizados (↑) y valida las reglas S1–S9.
    Devuelve (registros, atributos, errores); atributos = [(nodo, atributo, tipo, valor, regla)]."""
    hoy = hoy or date.today()
    registros, attrs, errores = [], [], []

    def A(nodo, nombre, tipo, valor, regla):
        nodo.attrs[nombre] = valor
        nodo.tipos[nombre] = tipo
        attrs.append((nodo, nombre, tipo, valor, regla))

    def err(nodo, regla, msg):
        lin, col = nodo.pos() or (None, None)
        errores.append((lin, col, f"Error semántico ({regla}): {msg}"))

    fichas, n = [], raiz
    while n.simbolo in ("<archivo>", "<mas_fichas>") and n.hijos and n.hijos[0].simbolo == "<ficha>":
        fichas.append(n.hijos[0])
        n = n.hijos[1]
    for f in fichas:
        campos, regla = _hijo(f, "<campos>"), _hijo(f, "<regla>")
        reg = {}
        # códigos: el tipo esperado se HEREDA de la palabra reservada; el tipo leído se SINTETIZA en el léxico
        for var, esperado, col in (("<codigo>", "codigo_producto", "codigo_producto"), ("<lote>", "lote", "lote"),
                                   ("<responsable>", "responsable", "responsable")):
            nv = _hijo(campos, var)
            hoja = nv.hijos[1]
            A(hoja, "esperado", "heredado", esperado, "S1")
            A(hoja, "tipo", "sintetizado", hoja.token["campo"], "S1")
            if hoja.token["campo"] != esperado:
                err(hoja, "S1", f"después de {nv.hijos[0].simbolo} se esperaba un código de {esperado} y se escribió "
                                f"«{hoja.token['lexema']}», que tiene el formato de {hoja.token['campo']}")
            A(nv, "val", "sintetizado", hoja.token["lexema"], "S1")
            reg[col] = hoja.token["lexema"]
        # cadenas
        for var, col in (("<producto>", "producto"), ("<causa>", "causa")):
            nv = _hijo(campos, var)
            A(nv, "val", "sintetizado", nv.hijos[1].token["lexema"][1:-1], "—" if col == "producto" else "S4")
            reg[col] = nv.attrs["val"]
        if reg["causa"] not in CATALOGO_CAUSAS:
            err(_hijo(campos, "<causa>").hijos[1], "S4", f"la causa «{reg['causa']}» no está en el catálogo "
                                                         f"({', '.join(CATALOGO_CAUSAS)})")
        # cantidad y unidad
        nc, nu = _hijo(campos, "<cantidad>"), _hijo(campos, "<unidad>")
        A(nc, "val", "sintetizado", float(nc.hijos[1].token["lexema"]), "S2")
        if nc.attrs["val"] <= 0:
            err(nc.hijos[1], "S2", "la cantidad debe ser mayor que cero")
        A(nu, "u", "sintetizado", nu.hijos[1].token["lexema"], "S8")
        A(nu, "magnitud", "sintetizado", MAGNITUD[nu.attrs["u"]], "S8")
        reg["cantidad"], reg["unidad"] = nc.hijos[1].token["lexema"], nu.attrs["u"]
        # fechas
        fechas = {}
        for var, col, regla_id in (("<fecha_incidente>", "fecha_incidente", "S5"), ("<fecha_registro>", "fecha_registro", "S5")):
            nf = _hijo(campos, var)
            fe = _fecha(nf.hijos[1].token["lexema"])
            A(nf, "fecha", "sintetizado", fe.isoformat() if fe else "inexistente", regla_id)
            if fe is None:
                err(nf.hijos[1], "S5", f"la fecha {nf.hijos[1].token['lexema']} no existe en el calendario")
            fechas[col] = fe
            reg[col] = fe.isoformat() if fe else None
        fi, fr = fechas["fecha_incidente"], fechas["fecha_registro"]
        if fi and fr and fi > fr:
            err(_hijo(campos, "<fecha_incidente>").hijos[1], "S6", "la fecha del incidente es posterior a la fecha de registro")
        if fr and fr > hoy:
            err(_hijo(campos, "<fecha_registro>").hijos[1], "S7", f"la fecha de registro es posterior a la fecha de "
                                                                  f"procesamiento ({hoy.strftime('%d/%m/%Y')})")
        # regla: la cantidad y la unidad de la ficha se HEREDAN hacia <regla> y <condicion>
        cond = _hijo(regla, "<condicion>")
        A(regla, "cantidad", "heredado", nc.attrs["val"], "S9")
        A(regla, "unidad", "heredado", nu.attrs["u"], "S9")
        A(cond, "cantidad", "heredado", nc.attrs["val"], "S9")
        A(cond, "unidad", "heredado", nu.attrs["u"], "S9")
        op = cond.hijos[1].hijos[0].simbolo
        A(cond.hijos[1], "op", "sintetizado", op, "S9")
        umbral, u_regla = float(cond.hijos[2].token["lexema"]), cond.hijos[3].token["lexema"]
        A(cond, "umbral", "sintetizado", umbral, "S3")
        A(cond, "u_regla", "sintetizado", u_regla, "S8")
        if umbral <= 0:
            err(cond.hijos[2], "S3", "el umbral de la regla debe ser mayor que cero")
        requiere = None
        if MAGNITUD[u_regla] != MAGNITUD[nu.attrs["u"]]:
            err(cond.hijos[3], "S8", f"la regla usa «{u_regla}» ({MAGNITUD[u_regla]}) y la ficha «{nu.attrs['u']}» "
                                     f"({MAGNITUD[nu.attrs['u']]}): no se pueden comparar")
        else:
            conv = round(nc.attrs["val"] * A_BASE[nu.attrs["u"]] / A_BASE[u_regla], 6)
            A(cond, "cantidad_conv", "sintetizado", conv, "S8")
            requiere = conv > umbral if op == ">" else conv >= umbral
            A(cond, "valor", "sintetizado", requiere, "S9")
            A(regla, "requiere", "sintetizado", int(requiere), "S9")
            reg["requiere_autorizacion"] = int(requiere)
        reg["regla"] = f"SI CANTIDAD {op} {cond.hijos[2].token['lexema']} {u_regla} ENTONCES REQUIERE_AUTORIZACION"
        A(f, "registro", "sintetizado", "fila de la tabla mermas", "—")
        registros.append(reg)
    return registros, attrs, errores


# ---------------------------------------------------------------- traducción
def _sql_valor(col, v):
    if col in ("cantidad", "requiere_autorizacion"):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"      # el alfabeto ya excluye el apóstrofo; se escapa por seguridad


def traducir(registros):
    """Esquema de traducción: una sentencia INSERT por ficha válida."""
    out = []
    for r in registros:
        vals = ", ".join(_sql_valor(c, r[c]) for c in COLUMNAS)
        out.append(f"INSERT INTO mermas ({', '.join(COLUMNAS)})\nVALUES ({vals});")
    return out


# ---------------------------------------------------------------- tubería completa
def procesar(texto, hoy=None):
    """Léxico → sintáctico → semántico → traducción. Se detiene en la primera fase con errores (fail-fast)."""
    r = {"texto": texto, "tokens": [], "errores": [], "arbol": None, "derivacion": [], "registros": [], "atributos": [],
         "sql": [], "etapa": "léxico", "valido": False}
    if not texto.strip():
        r["errores"] = [(None, None, "Error léxico: el texto está vacío")]
        return r
    r["tokens"], err = tokenizar(texto)
    if err:
        r["errores"] = err
        return r
    r["etapa"] = "sintáctico"
    r["arbol"], r["derivacion"], err = analizar_sintaxis(r["tokens"])
    if err:
        r["errores"] = err
        return r
    r["etapa"] = "semántico"
    r["registros"], r["atributos"], err = analizar_semantica(r["arbol"], hoy)
    if err:
        r["errores"] = err
        return r
    r["etapa"], r["valido"] = "traducción", True
    r["sql"] = traducir(r["registros"])
    return r


# ---------------------------------------------------------------- dibujo de los árboles (Graphviz)
def fmt(v):
    """Valor legible: 12.0 -> 12, True -> sí."""
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def arbol_a_dot(raiz, anotado=False, horizontal=True):
    esc = lambda s: fmt(s).replace("\\", "\\\\").replace('"', '\\"')
    L = ["digraph T {", 'bgcolor="white";', "rankdir=%s;" % ("LR" if horizontal else "TB"), "nodesep=0.08;", "ranksep=0.3;", "ordering=out;",
         'node [fontname="DejaVu Sans", fontsize=%d, margin="0.06,0.03"];' % (14 if anotado else 12), 'edge [arrowhead=none];']
    k = [0]

    def omitir(n):   # el árbol anotado (semántico) no repite palabras reservadas, llaves ni ε
        return anotado and (n.simbolo == "ε" or (n.token is not None and
                                                  n.token["token"] in ("T_PALABRA_RESERVADA", "T_DELIMITADOR")))

    def rec(n):
        nid = f"n{k[0]}"
        k[0] += 1
        if n.token is not None:
            lab = n.simbolo if n.simbolo == n.token["lexema"] else f"{n.simbolo}\\n{esc(n.token['lexema'])}"
            extra = ""
            if anotado and n.attrs:
                lab += "\\n" + "\\n".join(f"{'↓' if n.tipos[a] == 'heredado' else '↑'}{a}={esc(v)}" for a, v in n.attrs.items())
            L.append(f'{nid} [shape=box, style="rounded,filled", fillcolor="#e8f0fe", color="#2f5d8a", label="{lab}"{extra}];')
        elif n.simbolo == "ε":
            L.append(f'{nid} [shape=plaintext, label="ε"];')
        else:
            lab = esc(n.simbolo)
            if anotado and n.attrs:
                lab += "\\n" + "\\n".join(f"{'↓' if n.tipos[a] == 'heredado' else '↑'}{a}={esc(v)}" for a, v in n.attrs.items())
            color = ', style=filled, fillcolor="#fff3c4"' if anotado and n.attrs else ""
            L.append(f'{nid} [shape=ellipse, label="{lab}"{color}];')
        for h in n.hijos:
            if not omitir(h):
                L.append(f"{nid} -> {rec(h)};")
        return nid

    rec(raiz)
    L.append("}")
    return "\n".join(L)
