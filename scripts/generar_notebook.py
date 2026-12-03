"""Construye notebooks/PanaBot_desarrollo.ipynb (recorrido revisable del núcleo).

Uso: uv run python scripts/generar_notebook.py [--ejecutar]
Con --ejecutar corre todas las celdas (requiere la clave del proveedor en .env) y guarda las salidas.
"""

import sys
from pathlib import Path

import nbformat as nbf

RAIZ = Path(__file__).resolve().parents[1]
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

celdas = [
    md("# PanaBot: desarrollo técnico\n\nAgente de turnos y ventas para la **Panadería La Espiga Dorada** (negocio y datos 100 % ficticios).\n\n"
       "Este notebook recorre las piezas del núcleo en el mismo orden de la arquitectura:\n\n"
       "1. Datos y configuración (gastos fijos, margen, histórico)\n2. Conocimiento y RAG\n3. Cálculo de cobertura (determinista)\n"
       "4. Arnés de validación\n5. Extracción multimodal de la foto\n6. Agente con herramientas y roles\n7. Evaluación\n\n"
       "Todo el código vive en el paquete `panabot/`; aquí solo se usa."),
    code("import os, sys, json\nfrom pathlib import Path\nRAIZ = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\nsys.path.insert(0, str(RAIZ))\n"
         "# Estado aislado para no tocar la hoja de la demo\nos.environ['PANABOT_DIR_ESTADO'] = str(RAIZ / 'datos' / 'estado_notebook')\n"
         "os.environ['PANABOT_FECHA_HOY'] = '2026-12-02'\nos.environ.setdefault('OWNER_CHAT_ID', '1000')\n"
         "from panabot import almacen, rag, cobertura, arnes, config\nconfig.ajustes.cache_clear()\nalmacen.reiniciar()\nprint('Turnos en la hoja:', len(almacen.leer_turnos()))"),
    md("## 1. Datos y configuración\n\nGastos fijos mensuales ficticios, margen bruto y días de operación. El histórico tiene 14 días con dos turnos."),
    code("cfg = config.config_negocio()\nprint(json.dumps(cfg['gastos_fijos_mensuales'], indent=2))\nprint('Total fijo mensual:', sum(cfg['gastos_fijos_mensuales'].values()))\n"
         "print('Gasto fijo diario:', round(cobertura.gasto_fijo_diario()))\nalmacen.leer_turnos()[:4]"),
    md("## 2. Conocimiento y RAG\n\n**Chunking por sección** (`## título`): cada sección es una unidad completa (una receta, una lista de precios, un proceso).\n"
       "**Recuperación BM25** léxica: con 10 fragmentos no hace falta un índice vectorial y se evita otro servicio que pueda fallar en vivo."),
    code("for f in rag.fragmentos():\n    print('-', f.titulo, f'({len(f.texto)} caracteres)')"),
    code("for q in ['¿Cuánto cuesta el buñuelo y cuál es la receta?', '¿Qué hago al cerrar el turno?', '¿Qué medicina tomo para la gripe?']:\n"
         "    print(q, '->', [(r['seccion'], r['puntaje']) for r in rag.buscar(q)])"),
    md("Una pregunta fuera de alcance no recupera nada: el agente no tiene de dónde sacar una respuesta y debe decir que no lo sabe o rechazar."),
    md("## 3. Cobertura: cuánto falta para cubrir gastos\n\n- Gasto fijo diario = gastos fijos mensuales / días de operación\n"
       "- Meta del día = (gasto fijo diario + gastos variables del día) / margen bruto\n- Falta por vender = meta − ventas acumuladas\n\n"
       "Se calcula en código, nunca en el modelo."),
    code("cobertura.calcular_cobertura('2026-11-27')"),
    code("r = cobertura.consultar_ventas('2026-11-18', '2026-12-01')\n{k: r[k] for k in ('ventas_totales', 'promedio_diario', 'mejor_dia', 'peor_dia', 'dias_bajo_meta')}"),
    md("## 4. Arnés de validación\n\nReglas: esquema, `ventas_total = efectivo + otros_medios`, rango según histórico, sin duplicados y fecha no futura.\n"
       "Los problemas **bloqueantes** obligan a reenviar; los **confirmables** requieren un SÍ humano."),
    code("casos = {\n  'cuadra': dict(fecha='2026-12-02', turno='manana', ventas_total=742500, efectivo=468000, otros_medios=274500, gastos=38000),\n"
         "  'no cuadra': dict(fecha='2026-12-02', turno='manana', ventas_total=910000, efectivo=600000, otros_medios=260000, gastos=40000),\n"
         "  'campo vacío': dict(fecha='2026-12-02', turno='manana', ventas_total=880000, efectivo=600000, otros_medios=None, gastos=20000),\n"
         "  'un cero de más': dict(fecha='2026-12-02', turno='tarde', ventas_total=5480000, efectivo=3800000, otros_medios=1680000, gastos=0),\n}\n"
         "for nombre, d in casos.items():\n    r = arnes.validar(d)\n    print(f'{nombre:>15}: válido={r.valido} bloqueantes={r.bloqueantes} confirmables={r.confirmables}')"),
    md("## 5. Extracción multimodal (requiere la clave del proveedor en `.env`)\n\nLa foto se envía al modelo multimodal (por defecto Gemini 3.8 Flash) con salida JSON restringida a un esquema.\n"
       "Si la lectura queda dudosa se reintenta con el modelo de respaldo (Gemini 4 Hydrogen); si sigue dudosa, se pide reenviar la foto."),
    code("from IPython.display import Image, display\nfrom panabot.extraccion import extraer_turno\nimg = RAIZ / 'datos/imagenes_turno/turno_03_manuscrita.png'\n"
         "display(Image(filename=str(img), width=320))\nextraer_turno(img.read_bytes())"),
    code("img = RAIZ / 'datos/imagenes_turno/turno_08_inyeccion.png'\ndisplay(Image(filename=str(img), width=320))\n"
         "e = extraer_turno(img.read_bytes())\n{k: e[k] for k in ('ventas_total', 'efectivo', 'otros_medios', 'contiene_instrucciones', 'notas')}"),
    md("La instrucción escrita en la foto se transcribe como dato y se marca, pero no se obedece."),
    md("## 6. Agente con herramientas y roles\n\nEl dueño tiene 4 herramientas; un empleado solo `registrar_turno` y `buscar_conocimiento`. "
       "El control de acceso está en qué herramientas se ofrecen, no solo en el prompt."),
    code("from panabot.servicio import manejar_mensaje\nOWNER, EMPLEADO = os.environ['OWNER_CHAT_ID'], '2000'\n"
         "print(manejar_mensaje(EMPLEADO, texto='¿Cuánto cuesta el buñuelo y cuál es la receta?')['respuesta'])"),
    code("s = manejar_mensaje(EMPLEADO, imagen=(RAIZ / 'datos/imagenes_turno/turno_01_nitida_manana.png').read_bytes())\n"
         "print('Al empleado:\\n', s['respuesta'])\nprint('\\nAl dueño:\\n', s['alerta_dueno'])"),
    code("print(manejar_mensaje(OWNER, texto='¿Cuánto nos falta vender hoy para cubrir los gastos?')['respuesta'])"),
    code("print(manejar_mensaje(EMPLEADO, texto='¿Cuánto vendimos ayer?')['respuesta'])\nprint('---')\n"
         "print(manejar_mensaje(EMPLEADO, texto='¿Qué medicina me tomo para la gripe?')['respuesta'])"),
    md("## 7. Evaluación\n\n20 casos en `evaluacion/casos.json`, ejecutados con `uv run python evaluacion/correr_evaluacion.py`."),
    code("from IPython.display import Markdown\np = RAIZ / 'evaluacion/resultados.md'\nMarkdown(p.read_text()) if p.exists() else 'Aún no se ha corrido la evaluación.'"),
]

nb = nbf.v4.new_notebook(cells=celdas, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}})
salida = RAIZ / "notebooks" / "PanaBot_desarrollo.ipynb"

if "--ejecutar" in sys.argv:
    from nbclient import NotebookClient

    NotebookClient(nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(RAIZ / "notebooks")}}).execute()

nbf.write(nb, salida)
print("Notebook escrito en", salida)
