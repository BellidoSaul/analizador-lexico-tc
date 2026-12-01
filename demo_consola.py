"""Plan B: demostración sin interfaz web.  Uso:  python demo_consola.py  [archivo.txt]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transpilador import procesar  # noqa: E402


def mostrar(titulo, texto):
    r = procesar(texto)
    print("=" * 70 + f"\n{titulo}\n" + "=" * 70)
    if r["valido"]:
        print(f"Tokens: {len(r['tokens'])}  ·  pasos de la derivación: {len(r['derivacion'])}")
        for reg in r["registros"]:
            print("requiere_autorizacion =", reg.get("requiere_autorizacion"))
        print("\n".join(r["sql"]) if isinstance(r["sql"], list) else r["sql"])
    else:
        for lin, col, msg in r["errores"]:
            print(f"Fase: {r['etapa']} · línea {lin}, columna {col} · {msg}")
    print()


base = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("ejemplo_ficha.txt")).read_text(encoding="utf-8")
mostrar("Ficha válida", base)
if len(sys.argv) == 1:
    mostrar("Error léxico: «12kg»", base.replace("CANTIDAD 12\n", "CANTIDAD 12kg\n"))
    mostrar("Error sintáctico: UNIDAD antes de CANTIDAD", base.replace("  CANTIDAD 12\n  UNIDAD kg", "  UNIDAD kg\n  CANTIDAD 12"))
    mostrar("Error semántico: fecha 31/02/2026", base.replace("FECHA_INCIDENTE 10/11/2026", "FECHA_INCIDENTE 31/02/2026"))
