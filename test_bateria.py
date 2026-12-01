"""Batería de laboratorio: cada ficha debe terminar en la fase esperada (pytest -v)."""
import pytest

from bateria import BATERIA
from test_transpilador import HOY
from transpilador import procesar


@pytest.mark.parametrize("nombre, texto, esperado", BATERIA, ids=[b[0].split()[0] for b in BATERIA])
def test_bateria(nombre, texto, esperado):
    r = procesar(texto, HOY)
    assert r["etapa"] == esperado, (nombre, r["errores"])
    assert r["valido"] == (esperado == "traducción")
    if not r["valido"]:
        lin, col, msg = r["errores"][0]
        assert lin is not None and col is not None and msg.lower().startswith(f"error {esperado}")
