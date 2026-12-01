"""MermaDSL · núcleo del análisis léxico.

ER -> AFND (construcción de Thompson, con ε) -> AFD (método de subconjuntos, sin ε) -> AFD completo
(con el estado de error qe y la transición «otro»).

Notación de ER soportada: concatenación, | (unión), * + ? , {n} y {n,m}, ( ), clases [A-Z0-9], literales
y \\x para escapar un símbolo especial. El espacio es un símbolo normal (se muestra como ␣).
"""
from collections import deque
from dataclasses import dataclass, field

EPS = None              # etiqueta interna de la transición ε
SIMBOLO_EPS = "ε"
ERROR = "qe"            # estado de error (sumidero) del AFD completo
OTRO = "otro"           # etiqueta de «cualquier otro símbolo de Σ»

MAYUS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MINUS = "abcdefghijklmnopqrstuvwxyz"
TILDES = "áéíóúñÁÉÍÓÚÑ"
DIGITOS = "0123456789"
SIGNOS_TEXTO = "./()-"


# ---------------------------------------------------------------- cuantificadores {n} y {n,m}
def expandir_llaves(er):
    """Reescribe X{n} como XX…X y X{n,m} como X…X(X?)…: el resto del motor no necesita conocer las llaves."""
    out, atomos, i = [], [], 0      # atomos: índice en `out` donde empieza el último átomo
    while i < len(er):
        c = er[i]
        if c == "\\":
            atomos.append(len(out)); out.append(er[i:i + 2]); i += 2; continue
        if c == "[":
            j = er.index("]", i + 1)
            atomos.append(len(out)); out.append(er[i:j + 1]); i = j + 1; continue
        if c == "(":
            atomos.append(len(out)); out.append("("); i += 1; continue
        if c == ")":
            # el átomo es todo el grupo: buscar su paréntesis de apertura
            nivel, k = 0, len(out) - 1
            while k >= 0:
                if out[k] == ")":
                    nivel += 1
                elif out[k] == "(":
                    if nivel == 0:
                        break
                    nivel -= 1
                k -= 1
            out.append(")"); atomos.append(k); i += 1; continue
        if c == "{" and i + 1 < len(er) and er[i + 1].isdigit():
            j = er.index("}", i)
            partes = er[i + 1:j].split(",")
            n = int(partes[0]); m = int(partes[1]) if len(partes) > 1 else n
            ini = atomos.pop()
            atomo = "".join(out[ini:])
            del out[ini:]
            atomos.append(len(out))
            out.append(atomo * n + ("(" + atomo + ")?") * (m - n))
            i = j + 1; continue
        if c not in "|*+?":
            atomos.append(len(out))
        out.append(c); i += 1
    return "".join(out)


# ---------------------------------------------------------------- parser de ER (Thompson)
class _Parser:
    def __init__(self, er):
        self.s, self.i, self.n = er, 0, 0

    def nuevo(self):
        self.n += 1
        return self.n - 1

    def peek(self):
        return self.s[self.i] if self.i < len(self.s) else None

    def eat(self):
        c = self.s[self.i]
        self.i += 1
        return c

    def union(self):
        frags = [self.concat()]
        while self.peek() == "|":
            self.eat()
            frags.append(self.concat())
        if len(frags) == 1:
            return frags[0]
        s, f = self.nuevo(), self.nuevo()
        aristas = []
        for (a, b, ar) in frags:
            aristas += ar + [(s, EPS, a), (b, EPS, f)]
        return (s, f, aristas)

    def concat(self):
        frag = None
        while self.peek() not in (None, "|", ")"):
            nxt = self.postfijo()
            if frag is None:
                frag = nxt
            else:   # se une el final de frag con el inicio de nxt (Thompson)
                a, b, ar = frag
                c, d, ar2 = nxt
                ar2 = [(a2 if a2 != c else b, l, b2 if b2 != c else b) for (a2, l, b2) in ar2]
                frag = (a, d, ar + ar2)
        if frag is None:
            raise ValueError("ER vacía o mal formada")
        return frag

    def postfijo(self):
        a, b, ar = self.atomo()
        while self.peek() in ("*", "+", "?"):
            op = self.eat()
            s, f = self.nuevo(), self.nuevo()
            ar = ar + [(s, EPS, a), (b, EPS, f)]
            if op in ("*", "+"):
                ar.append((b, EPS, a))
            if op in ("*", "?"):
                ar.append((s, EPS, f))
            a, b = s, f
        return (a, b, ar)

    def atomo(self):
        c = self.peek()
        if c == "(":
            self.eat()
            frag = self.union()
            if self.peek() != ")":
                raise ValueError("Falta ')' en la ER")
            self.eat()
            return frag
        if c == "[":
            return self.simbolos(self.clase())
        if c == "\\":
            self.eat()
            return self.simbolos({self.eat()})
        if c in ("*", "+", "?", ")", "|"):
            raise ValueError(f"Operador inesperado '{c}'")
        return self.simbolos({self.eat()})

    def clase(self):
        self.eat()
        out = set()
        while self.peek() != "]":
            if self.peek() is None:
                raise ValueError("Falta ']' en la ER")
            c = self.eat()
            if self.peek() == "-" and self.s[self.i + 1:self.i + 2] not in ("]", ""):
                self.eat()
                d = self.eat()
                out |= {chr(x) for x in range(ord(c), ord(d) + 1)}
            else:
                out.add(c)
        self.eat()
        return out

    def simbolos(self, conj):
        a, b = self.nuevo(), self.nuevo()
        return (a, b, [(a, frozenset(conj), b)])


# ---------------------------------------------------------------- autómatas
@dataclass
class Automata:
    estados: list
    alfabeto: list
    trans: dict                     # (estado, símbolo | EPS) -> set(estados)
    inicial: str
    finales: set
    es_afnd: bool = False
    subconjuntos: dict = field(default_factory=dict)   # estado del AFD -> estados del AFND que representa

    def paso(self, estado, c):
        d = self.trans.get((estado, c))
        return next(iter(d)) if d else None

    def recorrer(self, texto):
        """Simula el AFD completo. Devuelve (camino, aceptada, posición donde cayó en qe o len(texto))."""
        e, camino = self.inicial, [self.inicial]
        for i, c in enumerate(texto):
            e2 = self.paso(e, c)
            if e2 is None:
                camino.append(ERROR)
                return camino, False, i
            e = e2
            camino.append(e)
        return camino, e in self.finales, len(texto)


def _cierre(trans, S):
    pila, res = list(S), set(S)
    while pila:
        s = pila.pop()
        for t in trans.get((s, EPS), ()):
            if t not in res:
                res.add(t)
                pila.append(t)
    return frozenset(res)


def er_a_afnd(er):
    er = expandir_llaves(er)
    p = _Parser(er)
    ini, fin, aristas = p.union()
    if p.i != len(er):
        raise ValueError("ER mal formada cerca de la posición %d" % p.i)
    ady = {}
    for (a, l, b) in aristas:
        ady.setdefault(a, []).append((l, b))
    orden, vistos, cola = [], {ini}, deque([ini])
    while cola:
        s = cola.popleft()
        orden.append(s)
        for (_, t) in sorted(ady.get(s, []), key=lambda x: x[1]):
            if t not in vistos:
                vistos.add(t)
                cola.append(t)
    nom = {s: f"q{i}" for i, s in enumerate(orden)}
    trans, alfabeto = {}, set()
    for (a, l, b) in aristas:
        if l is EPS:
            trans.setdefault((nom[a], EPS), set()).add(nom[b])
        else:
            for c in l:
                alfabeto.add(c)
                trans.setdefault((nom[a], c), set()).add(nom[b])
    return Automata([nom[s] for s in orden], sorted(alfabeto), trans, nom[ini], {nom[fin]}, es_afnd=True)


def afnd_a_afd(nfa):
    ini = _cierre(nfa.trans, {nfa.inicial})
    nombres, cola, trans = {ini: "q0"}, deque([ini]), {}
    while cola:
        S = cola.popleft()
        for c in nfa.alfabeto:
            mov = set()
            for s in S:
                mov |= nfa.trans.get((s, c), set())
            if not mov:
                continue
            T = _cierre(nfa.trans, mov)
            if T not in nombres:
                nombres[T] = f"q{len(nombres)}"
                cola.append(T)
            trans[(nombres[S], c)] = {nombres[T]}
    finales = {n for S, n in nombres.items() if S & nfa.finales}
    return Automata(list(nombres.values()), nfa.alfabeto, trans, "q0", finales, False,
                    {n: sorted(S, key=lambda x: int(x[1:])) for S, n in nombres.items()})


def construir(er):
    nfa = er_a_afnd(er)
    return nfa, afnd_a_afd(nfa)


# ---------------------------------------------------------------- presentación (etiquetas con comas)
def _vis(c):
    return "␣" if c == " " else c


def _orden(c):
    for k, grupo in enumerate((MAYUS, MINUS, TILDES, DIGITOS, SIGNOS_TEXTO)):
        if c in grupo:
            return (k, grupo.index(c))
    return (9, ord(c))


SIGMA_TEXTO = set(MAYUS + MINUS + TILDES + DIGITOS + SIGNOS_TEXTO)


def etiqueta(simbolos, sep=", ", con_nombres=False):
    """Símbolos separados por comas (nunca rangos con guion). Los alfabetos completos se abrevian como en la
    guía del curso: «A, B, C, …, Z», «a, b, c, …, z»; los dígitos se escriben todos."""
    s = set(simbolos)
    partes = []
    if con_nombres and SIGMA_TEXTO <= s:
        partes.append("Σ_texto")
        s -= SIGMA_TEXTO
    for grupo in (MAYUS, MINUS):
        if set(grupo) <= s:
            partes.append(f"{grupo[0]}, {grupo[1]}, {grupo[2]}, …, {grupo[-1]}")
            s -= set(grupo)
    partes += [_vis(x) for x in sorted(s, key=_orden)]
    return sep.join(partes)


def clases(a):
    """Agrupa los símbolos que tienen exactamente las mismas transiciones en todos los estados (columnas de la tabla)."""
    firma = {}
    for c in a.alfabeto:
        k = tuple(tuple(sorted(a.trans.get((e, c), ()))) for e in a.estados)
        firma.setdefault(k, []).append(c)
    return sorted(firma.values(), key=lambda g: _orden(g[0]))


def tabla_afd(a):
    """Filas de la tabla de transiciones del AFD completo: columnas = clases de símbolos + «otro»."""
    cl = clases(a)
    cab = ["Estado", "Subconjunto del AFND"] + [etiqueta(g, con_nombres=True) for g in cl] + [OTRO]
    filas = []
    for e in a.estados + [ERROR]:
        marca = ("→ " if e == a.inicial else "") + e + (" *" if e in a.finales else "")
        sub = "{" + ", ".join(a.subconjuntos.get(e, [])) + "}" if e != ERROR else "∅"
        fila = [marca, sub]
        for g in cl:
            fila.append(ERROR if e == ERROR else (a.paso(e, g[0]) or ERROR))
        fila.append(ERROR)
        filas.append(fila)
    return cab, filas


def tabla_afnd(a):
    cl = clases(a)
    cab = ["Estado"] + [etiqueta(g, con_nombres=True) for g in cl] + [SIMBOLO_EPS]
    filas = []
    for e in a.estados:
        marca = ("→ " if e == a.inicial else "") + e + (" *" if e in a.finales else "")
        fila = [marca]
        for g in cl + [[EPS]]:
            d = sorted(a.trans.get((e, g[0]), ()), key=lambda x: int(x[1:]))
            fila.append("{" + ", ".join(d) + "}" if d else "—")
        filas.append(fila)
    return cab, filas


def aristas(a, con_nombres=False):
    g = {}
    for (e, c), dests in a.trans.items():
        for t in dests:
            g.setdefault((e, t), {"s": set(), "eps": False})
            if c is EPS:
                g[(e, t)]["eps"] = True
            else:
                g[(e, t)]["s"].add(c)
    out = []
    for (e, t), v in sorted(g.items(), key=lambda kv: (int(kv[0][0][1:]), int(kv[0][1][1:]))):
        et = etiqueta(v["s"], con_nombres=con_nombres) if v["s"] else ""
        if v["eps"]:
            et = (et + ", " if et else "") + SIMBOLO_EPS
        out.append((e, et, t))
    return out


def _partir(et, ancho=15):
    """Parte una etiqueta larga en varias líneas sin cortar símbolos."""
    lineas, act = [], ""
    for p in et.split(", "):
        prop = (act + ", " + p) if act else p
        if len(prop) > ancho and act:
            lineas.append(act + ",")
            act = p
        else:
            act = prop
    lineas.append(act)
    return "\\n".join(lineas)


def a_dot(a, completo=True, titulo=None, vertical=False):
    """DOT del autómata en una sola figura. Si es AFD y completo=True, dibuja qe y las transiciones «otro».
    Σ_texto se escribe con su nombre y se define (con comas) en la leyenda de la figura."""
    q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"').replace("\\\\n", "\\n")
    L = ["digraph G {", "rankdir=%s;" % ("TB" if vertical else "LR"), 'bgcolor="white";', "nodesep=0.35;",
         "ranksep=%s;" % ("0.28" if vertical else "0.5"),
         'node [shape=circle, fontname="DejaVu Sans", fontsize=13, width=0.5, fixedsize=true];',
         'edge [fontname="DejaVu Sans", fontsize=12, arrowsize=0.8];']
    if titulo:
        L.append(f'labelloc="t"; label="{q(titulo)}"; fontname="DejaVu Sans Bold"; fontsize=15;')
    L += ['__i [shape=none, label="inicio", fixedsize=false, fontsize=12];', f"__i -> {a.inicial};"]
    for e in a.estados:
        L.append(f'{e} [shape={"doublecircle" if e in a.finales else "circle"}];')
    for (o, et, d) in aristas(a, con_nombres=True):
        lab = q(_partir(et))
        extra = ', color="#555555", fontcolor="#555555", style=dashed' if et == SIMBOLO_EPS else ""
        L.append(f'{o} -> {d} [label="{lab}"{extra}];')
    if completo and not a.es_afnd:
        L.append(f'{ERROR} [shape=circle, style=filled, fillcolor="#fde8e8", color="#c0392b", fontcolor="#c0392b"];')
        for e in a.estados:   # «otro» = todo símbolo de Σ sin transición dibujada desde e
            L.append(f'{e} -> {ERROR} [label="{OTRO}", color="#c0392b", fontcolor="#c0392b", constraint=false];')
        L.append(f'{ERROR} -> {ERROR} [label="Σ", color="#c0392b", fontcolor="#c0392b"];')
        L.append(f"{{rank=sink; {ERROR};}}" if vertical else f"{{rank=max; {ERROR};}}")
    if SIGMA_TEXTO <= set(a.alfabeto):   # leyenda al pie de la figura
        L.append('labelloc="b"; labeljust="l"; fontname="DejaVu Sans"; fontsize=12; label="Σ_texto = {'
                 + _partir(etiqueta(SIGMA_TEXTO), 70).replace("\\n", "\\l") + '}\\l";')
    L.append("}")
    return "\n".join(L)


def quintupla(a):
    sig = "{" + etiqueta(a.alfabeto) + "}"
    Q = a.estados + ([ERROR] if not a.es_afnd else [])
    return {"Q": "{" + ", ".join(Q) + "}", "Σ": sig, "q0": a.inicial,
            "F": "{" + ", ".join(sorted(a.finales, key=lambda x: int(x[1:]))) + "}"}


def a_jff(a, espacio="_"):
    """XML de JFLAP (.jff). JFLAP no tiene «otro»: las transiciones no dibujadas llevan al rechazo, que equivale a qe."""
    from xml.sax.saxutils import escape
    ids = {e: i for i, e in enumerate(a.estados)}
    nivel, cola = {a.inicial: 0}, deque([a.inicial])
    while cola:
        e = cola.popleft()
        for (o, c), ds in a.trans.items():
            if o == e:
                for d in ds:
                    if d not in nivel:
                        nivel[d] = nivel[e] + 1
                        cola.append(d)
    por_nivel = {}
    L = ['<?xml version="1.0" encoding="UTF-8" standalone="no"?>', "<structure>", "\t<type>fa</type>", "\t<automaton>"]
    for e in a.estados:
        k = nivel.get(e, 0)
        j = por_nivel.get(k, 0)
        por_nivel[k] = j + 1
        L += [f'\t\t<state id="{ids[e]}" name="{e}">', f"\t\t\t<x>{80 + 140 * k}.0</x>", f"\t\t\t<y>{80 + 90 * j}.0</y>"]
        if e == a.inicial:
            L.append("\t\t\t<initial/>")
        if e in a.finales:
            L.append("\t\t\t<final/>")
        L.append("\t\t</state>")
    for (o, c), ds in sorted(a.trans.items(), key=lambda kv: (ids[kv[0][0]], "" if kv[0][1] is EPS else kv[0][1])):
        for d in sorted(ds, key=lambda x: ids[x]):
            L += ["\t\t<transition>", f"\t\t\t<from>{ids[o]}</from>", f"\t\t\t<to>{ids[d]}</to>"]
            L.append("\t\t\t<read/>" if c is EPS else f"\t\t\t<read>{escape(espacio if c == ' ' else c)}</read>")
            L.append("\t\t</transition>")
    L += ["\t</automaton>", "</structure>"]
    return "\n".join(L)


# ---------------------------------------------------------------- tokens de MermaDSL
_T = f"[A-Za-zÁÉÍÓÚáéíóúÑñ0-9{SIGNOS_TEXTO}]"     # Σ_texto: símbolos permitidos dentro de una cadena (sin espacio)
TOKENS = [  # (token agrupador, campo(s) / lexemas, ER, ejemplo real)
    ("T_PALABRA_RESERVADA", "palabra reservada", "[A-Z]+(_[A-Z]+)*", "MERMA"),
    ("T_CODIGO", "codigo_producto", "P[0-9]{4}", "P0012"),
    ("T_CODIGO", "lote", "L[0-9]{4}", "L2045"),
    ("T_CODIGO", "responsable", "OP[0-9]{3}", "OP015"),
    ("T_CADENA", "producto, causa", f'"{_T}+( {_T}+)*"', '"Harina de trigo"'),
    ("T_NUMERO", "cantidad, umbral", r"[0-9]+(\.[0-9]{1,2})?", "12"),
    ("T_UNIDAD", "unidad", "kg|g|l|ml|und", "kg"),
    ("T_FECHA", "fecha_incidente, fecha_registro", "[0-3][0-9]/[0-1][0-9]/[0-9]{4}", "10/11/2026"),
    ("T_OPERADOR_REL", ">, >=", ">=?", ">"),
    ("T_DELIMITADOR", "{, }", r"\{|\}", "{"),
]
RESERVADAS = ["MERMA", "CODIGO", "PRODUCTO", "LOTE", "CANTIDAD", "UNIDAD", "CAUSA", "FECHA_INCIDENTE",
              "FECHA_REGISTRO", "RESPONSABLE", "SI", "ENTONCES", "REQUIERE_AUTORIZACION"]
SEPARADORES = " \t"

_AFD = None


def automatas():
    """[(token, campo, er, ejemplo, afnd, afd)] (se construyen una sola vez)."""
    global _AFD
    if _AFD is None:
        _AFD = [(t, c, er, ej, *construir(er)) for t, c, er, ej in TOKENS]
    return _AFD


def sigma():
    return set().union(*[set(a.alfabeto) for *_, a in automatas()]) | set(SEPARADORES)


def separar_lexemas(texto):
    """Lexemas con su línea y columna. Separan el espacio y la tabulación, salvo dentro de comillas.
    Devuelve (lexemas, errores)."""
    lex, err = [], []
    for nl, linea in enumerate(texto.splitlines(), 1):
        i = 0
        while i < len(linea):
            if linea[i] in SEPARADORES:
                i += 1
                continue
            ini = i
            if linea[i] == '"':
                j = linea.find('"', i + 1)
                if j < 0:
                    err.append((nl, ini + 1, f"Error léxico: la cadena {linea[ini:]} no tiene comilla de cierre"))
                    break
                i = j + 1
            else:
                while i < len(linea) and linea[i] not in SEPARADORES:
                    i += 1
            lex.append((linea[ini:i], nl, ini + 1))
    return lex, err


def tokenizar(texto):
    """Devuelve (tokens, errores). token = dict(línea, columna, lexema, token, campo, er, camino)."""
    sig = sigma()
    lexemas, errores = separar_lexemas(texto)
    tokens = []
    for lex, nl, col in lexemas:
        ajeno = next((k for k, c in enumerate(lex) if c not in sig), None)
        if ajeno is not None:
            errores.append((nl, col + ajeno, f"Error léxico: el símbolo «{lex[ajeno]}» no pertenece al alfabeto Σ"))
            continue
        if not lex.startswith('"'):
            fuera = set().union(*[set(afd.alfabeto) for t, *_, afd in automatas() if t != "T_CADENA"])
            k = next((k for k, c in enumerate(lex) if c not in fuera), None)
            if k is not None:
                errores.append((nl, col + k, f"Error léxico: el símbolo «{lex[k]}» solo puede aparecer dentro de una "
                                             f"cadena entre comillas (lexema «{lex}»)"))
                continue
        aceptan = []
        for t, campo, er, _, _, afd in automatas():
            camino, ok, pos = afd.recorrer(lex)
            if ok:
                aceptan.append((t, campo, er, camino))
        if len(aceptan) > 1:   # no debería ocurrir: los lenguajes son disjuntos (ver pruebas)
            errores.append((nl, col, f"Error léxico: «{lex}» es ambiguo"))
            continue
        if aceptan:
            t, campo, er, camino = aceptan[0]
            if t == "T_PALABRA_RESERVADA" and lex not in RESERVADAS:
                errores.append((nl, col, f"Error léxico: «{lex}» no está en la tabla de palabras reservadas"))
                continue
            tokens.append({"línea": nl, "columna": col, "lexema": lex, "token": t,
                           "campo": campo if t == "T_CODIGO" else "", "er": er, "camino": camino})
            continue
        # ningún AFD acepta: se informa el que más avanzó
        # el que más avanzó; ante un empate se prefiere el de un campo antes que el de palabras reservadas
        mejor = max(((afd.recorrer(lex)[2], t != "T_PALABRA_RESERVADA", campo if t == "T_CODIGO" else t, afd)
                     for t, campo, er, _, _, afd in automatas()), key=lambda x: (x[0], x[1]))
        pos, _, campo, afd = mejor
        camino = afd.recorrer(lex[:pos])[0]
        esperados = sorted({c for (e, c) in afd.trans if e == camino[-1]}, key=_orden)
        if pos >= len(lex):
            msg = f"Error léxico: «{lex}» está incompleto para {campo}; faltaba: {etiqueta(esperados)}"
        else:
            msg = (f"Error léxico: «{lex}» no corresponde a ningún token; con el AFD de {campo}, en la posición "
                   f"{pos + 1} se esperaba {etiqueta(esperados) or 'el fin del lexema'}")
        errores.append((nl, col + min(pos, len(lex) - 1), msg))
    errores.sort()
    return tokens, errores
