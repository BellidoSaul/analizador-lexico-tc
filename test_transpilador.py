"""Pruebas del análisis sintáctico LL(1), del análisis semántico y de la traducción a SQL (pytest -v)."""
from datetime import date

import pytest

from transpilador import procesar

HOY = date(2026, 12, 1)   # fecha de procesamiento fija para que las pruebas no dependan del día


def ficha(**cambios):
    campos = {"CODIGO": "P0012", "PRODUCTO": '"Harina de trigo"', "LOTE": "L2045", "CANTIDAD": "12", "UNIDAD": "kg",
              "CAUSA": '"rotura de empaque"', "FECHA_INCIDENTE": "10/11/2026", "FECHA_REGISTRO": "11/11/2026", "RESPONSABLE": "OP015"}
    regla = cambios.pop("REGLA", "SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION")
    campos.update(cambios)
    return "MERMA {\n" + "".join(f"  {k} {v}\n" for k, v in campos.items()) + f"  {regla}\n}}"


SQL = ("INSERT INTO mermas (codigo_producto, producto, lote, cantidad, unidad, causa, fecha_incidente, fecha_registro, "
       "responsable, requiere_autorizacion)\nVALUES ('P0012', 'Harina de trigo', 'L2045', 12, 'kg', 'rotura de empaque', "
       "'2026-11-10', '2026-11-11', 'OP015', 1);")


def test_ficha_valida_se_traduce_a_sql():
    r = procesar(ficha(), HOY)
    assert r["valido"] and r["errores"] == []
    assert r["sql"] == [SQL]
    assert [n for n, _ in r["derivacion"]][:3] == ["P1", "P4", "P5"] and r["derivacion"][-1][0] == "P3"


def test_dos_fichas_en_un_archivo():
    r = procesar(ficha() + "\n" + ficha(LOTE="L2046"), HOY)
    assert r["valido"] and len(r["sql"]) == 2


@pytest.mark.parametrize("texto, fragmento", [
    (ficha().replace("  CANTIDAD 12\n  UNIDAD kg", "  UNIDAD kg\n  CANTIDAD 12"), "se esperaba CANTIDAD"),
    (ficha()[:-1], "se esperaba }"),
    (ficha().replace("  RESPONSABLE OP015\n", ""), "se esperaba RESPONSABLE"),
    (ficha().replace("ENTONCES", "LUEGO"), "no está en la tabla"),        # error léxico, no sintáctico
])
def test_errores_de_estructura(texto, fragmento):
    r = procesar(texto, HOY)
    assert not r["valido"] and any(fragmento in m for _, _, m in r["errores"])


def test_error_sintactico_indica_linea_y_columna():
    r = procesar(ficha().replace("  CANTIDAD 12\n  UNIDAD kg", "  UNIDAD kg\n  CANTIDAD 12"), HOY)
    assert r["etapa"] == "sintáctico"
    linea, columna, _ = r["errores"][0]
    assert (linea, columna) == (5, 3)


@pytest.mark.parametrize("cambios, regla", [
    ({"LOTE": "P2045"}, "S1"),
    ({"CANTIDAD": "0"}, "S2"),
    ({"REGLA": "SI CANTIDAD > 0 kg ENTONCES REQUIERE_AUTORIZACION"}, "S3"),
    ({"CAUSA": '"robo"'}, "S4"),
    ({"FECHA_INCIDENTE": "31/02/2026"}, "S5"),
    ({"FECHA_INCIDENTE": "12/11/2026"}, "S6"),
    ({"FECHA_REGISTRO": "15/12/2026"}, "S7"),
    ({"UNIDAD": "l"}, "S8"),
    ({"UNIDAD": "und"}, "S8"),
])
def test_errores_semanticos(cambios, regla):
    r = procesar(ficha(**cambios), HOY)
    assert r["etapa"] == "semántico" and not r["valido"]
    assert any(f"({regla})" in m for _, _, m in r["errores"])
    assert all(lin is not None for lin, _, _ in r["errores"])


@pytest.mark.parametrize("cantidad, unidad, regla, esperado", [
    ("12", "kg", "SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION", 1),
    ("10", "kg", "SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION", 0),
    ("10", "kg", "SI CANTIDAD >= 10 kg ENTONCES REQUIERE_AUTORIZACION", 1),
    ("500", "g", "SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION", 0),    # 500 g = 0,5 kg
    ("12000", "g", "SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION", 1),  # 12 000 g = 12 kg
    ("2.5", "l", "SI CANTIDAD > 2000 ml ENTONCES REQUIERE_AUTORIZACION", 1),  # 2,5 l = 2500 ml
    ("30", "und", "SI CANTIDAD > 50 und ENTONCES REQUIERE_AUTORIZACION", 0),
])
def test_regla_y_conversion_de_unidades(cantidad, unidad, regla, esperado):
    r = procesar(ficha(CANTIDAD=cantidad, UNIDAD=unidad, REGLA=regla), HOY)
    assert r["valido"], r["errores"]
    assert r["registros"][0]["requiere_autorizacion"] == esperado
    assert r["sql"][0].rstrip(");").endswith(f", {esperado}")
