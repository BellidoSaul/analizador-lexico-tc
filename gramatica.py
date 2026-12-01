"""Gramática libre de contexto de MermaDSL G = (V, T, P, S) y su análisis LL(1) (PRIMERO, SIGUIENTE y tabla)."""
EPSILON = "ε"
FIN = "$"
S = "<archivo>"
P = [  # (número, variable, cuerpo)
    ("P1", "<archivo>", ["<ficha>", "<mas_fichas>"]),
    ("P2", "<mas_fichas>", ["<ficha>", "<mas_fichas>"]),
    ("P3", "<mas_fichas>", []),
    ("P4", "<ficha>", ["MERMA", "{", "<campos>", "<regla>", "}"]),
    ("P5", "<campos>", ["<codigo>", "<producto>", "<lote>", "<cantidad>", "<unidad>", "<causa>",
                        "<fecha_incidente>", "<fecha_registro>", "<responsable>"]),
    ("P6", "<codigo>", ["CODIGO", "T_CODIGO"]),
    ("P7", "<producto>", ["PRODUCTO", "T_CADENA"]),
    ("P8", "<lote>", ["LOTE", "T_CODIGO"]),
    ("P9", "<cantidad>", ["CANTIDAD", "T_NUMERO"]),
    ("P10", "<unidad>", ["UNIDAD", "T_UNIDAD"]),
    ("P11", "<causa>", ["CAUSA", "T_CADENA"]),
    ("P12", "<fecha_incidente>", ["FECHA_INCIDENTE", "T_FECHA"]),
    ("P13", "<fecha_registro>", ["FECHA_REGISTRO", "T_FECHA"]),
    ("P14", "<responsable>", ["RESPONSABLE", "T_CODIGO"]),
    ("P15", "<regla>", ["SI", "<condicion>", "ENTONCES", "<accion>"]),
    ("P16", "<condicion>", ["CANTIDAD", "<op_rel>", "T_NUMERO", "T_UNIDAD"]),
    ("P17", "<op_rel>", [">"]),
    ("P18", "<op_rel>", [">="]),
    ("P19", "<accion>", ["REQUIERE_AUTORIZACION"]),
]
V = list(dict.fromkeys(v for _, v, _ in P))
T = list(dict.fromkeys(s for _, _, cuerpo in P for s in cuerpo if s not in V))


def primero_de(secuencia, PRIM):
    out = set()
    for s in secuencia:
        f = PRIM[s] if s in V else {s}
        out |= f - {EPSILON}
        if EPSILON not in f:
            return out
    return out | {EPSILON}


def calcular():
    PRIM = {v: set() for v in V}
    cambio = True
    while cambio:
        cambio = False
        for _, v, cuerpo in P:
            nuevo = primero_de(cuerpo, PRIM)
            if not nuevo <= PRIM[v]:
                PRIM[v] |= nuevo
                cambio = True
    SIG = {v: set() for v in V}
    SIG[S].add(FIN)
    cambio = True
    while cambio:
        cambio = False
        for _, v, cuerpo in P:
            for i, s in enumerate(cuerpo):
                if s in V:
                    resto = primero_de(cuerpo[i + 1:], PRIM)
                    nuevo = (resto - {EPSILON}) | (SIG[v] if EPSILON in resto else set())
                    if not nuevo <= SIG[s]:
                        SIG[s] |= nuevo
                        cambio = True
    TABLA, conflictos = {}, []
    for num, v, cuerpo in P:
        pr = primero_de(cuerpo, PRIM)
        destinos = (pr - {EPSILON}) | (SIG[v] if EPSILON in pr else set())
        for a in destinos:
            if (v, a) in TABLA:
                conflictos.append((v, a, TABLA[(v, a)], num))
            TABLA[(v, a)] = num
    return PRIM, SIG, TABLA, conflictos


if __name__ == "__main__":
    PRIM, SIG, TABLA, conf = calcular()
    for v in V:
        print(f"{v:18} PRIMERO = {{{', '.join(sorted(PRIM[v]))}}}   SIGUIENTE = {{{', '.join(sorted(SIG[v]))}}}")
    print("conflictos:", conf)
    for (v, a), n in TABLA.items():
        print(f"M[{v}, {a}] = {n}")
