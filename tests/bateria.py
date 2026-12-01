"""Batería de pruebas de laboratorio de MermaDSL: fichas de prueba creadas por el equipo (no son datos de la empresa).
Cada caso indica la fase en la que se espera el resultado: «traducción» (ficha válida) o la fase del error sembrado."""
from test_transpilador import ficha

R10 = "SI CANTIDAD > 10 kg ENTONCES REQUIERE_AUTORIZACION"
BATERIA = [
    # ---- fichas válidas
    ("V01 ficha de ejemplo", ficha(), "traducción"),
    ("V02 cantidad bajo el umbral", ficha(CANTIDAD="8"), "traducción"),
    ("V03 gramos convertidos a kg", ficha(CANTIDAD="500", UNIDAD="g"), "traducción"),
    ("V04 litros con regla en ml", ficha(CANTIDAD="2.5", UNIDAD="l", REGLA="SI CANTIDAD > 2000 ml ENTONCES REQUIERE_AUTORIZACION"), "traducción"),
    ("V05 unidades sueltas", ficha(CANTIDAD="30", UNIDAD="und", REGLA="SI CANTIDAD >= 30 und ENTONCES REQUIERE_AUTORIZACION"), "traducción"),
    ("V06 decimales", ficha(CANTIDAD="0.75"), "traducción"),
    ("V07 otra causa del catálogo", ficha(CAUSA='"contaminación"'), "traducción"),
    ("V08 producto con signos", ficha(PRODUCTO='"Leche UHT (1.5 l)"'), "traducción"),
    ("V09 mismas fechas", ficha(FECHA_INCIDENTE="11/11/2026"), "traducción"),
    ("V10 dos fichas en un archivo", ficha() + "\n" + ficha(LOTE="L2046"), "traducción"),
    # ---- errores léxicos
    ("L01 número y unidad juntos", ficha(CANTIDAD="12kg"), "léxico"),
    ("L02 lote con guion", ficha(LOTE="L-2045"), "léxico"),
    ("L03 código de producto corto", ficha(CODIGO="P001"), "léxico"),
    ("L04 cadena sin cerrar", ficha(PRODUCTO='"Harina de trigo'), "léxico"),
    ("L05 tres decimales", ficha(CANTIDAD="12.505"), "léxico"),
    ("L06 unidad en mayúsculas", ficha(UNIDAD="KG"), "léxico"),
    ("L07 palabra no reservada", ficha().replace("MERMA {", "MERMAS {"), "léxico"),
    ("L08 día fuera de forma", ficha(FECHA_INCIDENTE="45/10/2026"), "léxico"),
    ("L09 apóstrofo en la causa", ficha(CAUSA="'rotura'"), "léxico"),
    ("L10 responsable corto", ficha(RESPONSABLE="OP15"), "léxico"),
    # ---- errores sintácticos
    ("S01 UNIDAD antes de CANTIDAD", ficha().replace("  CANTIDAD 12\n  UNIDAD kg", "  UNIDAD kg\n  CANTIDAD 12"), "sintáctico"),
    ("S02 falta la llave de cierre", ficha()[:-1], "sintáctico"),
    ("S03 falta RESPONSABLE", ficha().replace("  RESPONSABLE OP015\n", ""), "sintáctico"),
    ("S04 falta MERMA", ficha().replace("MERMA {", "{"), "sintáctico"),
    ("S05 campo repetido", ficha().replace("  LOTE L2045\n", "  LOTE L2045\n  LOTE L2045\n"), "sintáctico"),
    ("S06 falta la regla", ficha().replace(f"  {R10}\n", ""), "sintáctico"),
    ("S07 falta ENTONCES", ficha().replace(" ENTONCES", ""), "sintáctico"),
    ("S08 falta el operador", ficha().replace(" > 10", " 10"), "sintáctico"),
    # ---- errores semánticos
    ("M01 S1 lote con código de producto", ficha(LOTE="P2045"), "semántico"),
    ("M02 S1 responsable con código de lote", ficha(RESPONSABLE="L2045"), "semántico"),
    ("M03 S2 cantidad cero", ficha(CANTIDAD="0"), "semántico"),
    ("M04 S3 umbral cero", ficha(REGLA="SI CANTIDAD > 0 kg ENTONCES REQUIERE_AUTORIZACION"), "semántico"),
    ("M05 S4 causa fuera del catálogo", ficha(CAUSA='"robo"'), "semántico"),
    ("M06 S5 fecha inexistente", ficha(FECHA_INCIDENTE="31/02/2026"), "semántico"),
    ("M07 S6 incidente después del registro", ficha(FECHA_INCIDENTE="12/11/2026"), "semántico"),
    ("M08 S7 registro en el futuro", ficha(FECHA_REGISTRO="15/12/2026"), "semántico"),
    ("M09 S8 litros con regla en kg", ficha(UNIDAD="l"), "semántico"),
    ("M10 S8 unidades sueltas con regla en kg", ficha(UNIDAD="und"), "semántico"),
]
