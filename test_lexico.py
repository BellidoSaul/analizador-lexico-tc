"""Pruebas del análisis léxico de MermaDSL (ejecutar con: pytest -v)."""
import itertools
import re

import pytest

from automata import EPS, RESERVADAS, automatas, etiqueta, tokenizar

FICHA = '''MERMA {
  CODIGO P0012
  PRODUCTO "Harina de trigo"
  LOTE L2045
  CANTIDAD 12
  UNIDAD kg
  CAUSA "rotura de empaque"
  FECHA_INCIDENTE 10/11/2026
  FECHA_REGISTRO 11/11/2026
  RESPONSABLE OP015
  SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION
}'''


def _interseccion_vacia(a, b):
    """BFS sobre el autómata producto: True si ninguna cadena es aceptada por los dos AFD."""
    ini = (a.inicial, b.inicial)
    vistos, pila = {ini}, [ini]
    while pila:
        x, y = pila.pop()
        if x in a.finales and y in b.finales:
            return False
        for c in set(a.alfabeto) & set(b.alfabeto):
            nx, ny = a.paso(x, c), b.paso(y, c)
            if nx and ny and (nx, ny) not in vistos:
                vistos.add((nx, ny))
                pila.append((nx, ny))
    return True


def test_lenguajes_disjuntos():
    for (_, c1, _, _, _, d1), (_, c2, _, _, _, d2) in itertools.combinations(automatas(), 2):
        assert _interseccion_vacia(d1, d2), f"{c1} y {c2} aceptan un mismo lexema"


def test_afd_sin_epsilon_y_determinista():
    for *_, afd in automatas():
        for (estado, simbolo), destinos in afd.trans.items():
            assert simbolo is not EPS
            assert len(destinos) == 1


def test_etiquetas_sin_rangos_con_guion():
    for *_, afnd, afd in automatas():
        for a in (afnd, afd):
            assert not re.search(r"[0-9A-Za-z]-[0-9A-Za-z]", etiqueta(a.alfabeto))


def test_ejemplo_reconoce_cada_er():
    for _, campo, _, ejemplo, _, afd in automatas():
        assert afd.recorrer(ejemplo)[1], f"el ejemplo de {campo} no es aceptado"


def test_ficha_de_ejemplo():
    tokens, errores = tokenizar(FICHA)
    assert errores == []
    assert len(tokens) == 28
    assert [t["token"] for t in tokens[:6]] == ["T_PALABRA_RESERVADA", "T_DELIMITADOR", "T_PALABRA_RESERVADA",
                                                "T_CODIGO", "T_PALABRA_RESERVADA", "T_CADENA"]
    codigos = [(t["lexema"], t["campo"]) for t in tokens if t["token"] == "T_CODIGO"]
    assert codigos == [("P0012", "codigo_producto"), ("L2045", "lote"), ("OP015", "responsable")]
    assert all(t["lexema"] in RESERVADAS for t in tokens if t["token"] == "T_PALABRA_RESERVADA")


@pytest.mark.parametrize("entrada", ["LOTE L-2045", "CANTIDAD 12kg", 'PRODUCTO "Harina', "CANTIDAD 12.505",
                                     "UNIDAD KG", "MERMAS", "CODIGO P001", "LOTE L20456", "RESPONSABLE OP15",
                                     "CAUSA 'rotura'", 'PRODUCTO " Harina"'])
def test_errores_lexicos(entrada):
    _, errores = tokenizar(entrada)
    assert len(errores) == 1
    linea, columna, mensaje = errores[0]
    assert linea == 1 and columna >= 1 and mensaje.startswith("Error léxico")


def test_fecha_solo_valida_la_forma():
    tokens, errores = tokenizar("FECHA_INCIDENTE 35/13/2026")
    assert errores == [] and tokens[1]["token"] == "T_FECHA"      # el día 35 lo rechaza el semántico
    _, errores = tokenizar("FECHA_INCIDENTE 45/10/2026")
    assert len(errores) == 1                                         # el primer dígito del día va de 0 a 3


def test_posicion_de_los_lexemas():
    tokens, _ = tokenizar(FICHA)
    lote = next(t for t in tokens if t["lexema"] == "L2045")
    assert (lote["línea"], lote["columna"]) == (4, 8)


@pytest.mark.parametrize("cadena", ['"Leche UHT 1.5 l"', '"Aceite vegetal (bidón)"', '"mal estado"', '"Harina de trigo"'])
def test_cadenas_validas(cadena):
    tokens, errores = tokenizar("PRODUCTO " + cadena)
    assert errores == [] and tokens[1]["token"] == "T_CADENA"
