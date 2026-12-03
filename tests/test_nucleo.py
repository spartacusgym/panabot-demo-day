"""Pruebas sin API: arnés, cobertura, RAG, roles y flujo de confirmación (con extracción simulada)."""

import importlib

import pytest


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("PANABOT_DIR_ESTADO", str(tmp_path))
    monkeypatch.setenv("PANABOT_FECHA_HOY", "2026-12-02")
    monkeypatch.setenv("OWNER_CHAT_ID", "111")
    from panabot import config

    config.ajustes.cache_clear()
    from panabot import almacen

    almacen.reiniciar()
    yield
    config.ajustes.cache_clear()


TURNO_OK = dict(fecha="2026-12-02", turno="manana", ventas_total=742_500, efectivo=468_000, otros_medios=274_500, gastos=38_000, notas="")


def test_arnes_acepta_turno_que_cuadra():
    from panabot import arnes

    assert arnes.validar(TURNO_OK).valido


def test_arnes_detecta_descuadre_como_confirmable():
    from panabot import arnes

    r = arnes.validar({**TURNO_OK, "otros_medios": 224_500})
    assert not r.valido and r.confirmables and not r.bloqueantes


def test_arnes_bloquea_campo_vacio_y_duplicado():
    from panabot import arnes

    assert arnes.validar({**TURNO_OK, "otros_medios": None}).bloqueantes
    assert any("ya está registrado" in p for p in arnes.validar({**TURNO_OK, "fecha": "2026-12-01"}).bloqueantes)


def test_arnes_fuera_de_rango():
    from panabot import arnes

    r = arnes.validar({**TURNO_OK, "ventas_total": 7_425_000, "efectivo": 4_680_000, "otros_medios": 2_745_000})
    assert any("rango" in p for p in r.confirmables)


def test_cobertura_formula():
    from panabot import cobertura

    c = cobertura.calcular_cobertura("2026-12-01")
    esperado = (12_420_000 / 30 + c["gastos_variables_del_dia"]) / 0.45
    assert c["meta_de_venta"] == round(esperado)
    assert c["cubierto"] == (c["ventas_acumuladas"] >= c["meta_de_venta"])


def test_consultar_ventas_periodo():
    from panabot import cobertura

    r = cobertura.consultar_ventas("2026-11-18", "2026-12-01")
    assert r["dias_con_datos"] == 14
    assert r["mejor_dia"]["fecha"] == "2026-11-28"


@pytest.mark.parametrize(
    "pregunta,seccion",
    [
        ("¿cuál es la receta de los buñuelos?", "Receta de buñuelos"),
        ("¿cuánto vale el croissant?", "Lista de precios de panadería"),
        ("precio del chocolate caliente", "Lista de precios de bebidas"),
        ("¿qué hago al cerrar el turno?", "Proceso de cierre y entrega de turno"),
    ],
)
def test_rag_recupera_seccion_correcta(pregunta, seccion):
    from panabot import rag

    assert rag.buscar(pregunta)[0]["seccion"] == seccion


def test_rag_vacio_fuera_de_alcance():
    from panabot import rag

    assert rag.buscar("¿qué medicina tomo para la gripe?") == []


def test_roles():
    from panabot import servicio

    assert servicio.rol_de("111") == "dueno"
    assert servicio.rol_de("222") == "empleado"


def test_empleado_no_recibe_herramientas_financieras():
    from panabot import herramientas

    nombres = {h["name"] for h in herramientas.HERRAMIENTAS_POR_ROL["empleado"]}
    assert nombres == {"registrar_turno", "buscar_conocimiento"}
    assert "error" in herramientas.ejecutar("consultar_ventas", {"fecha_inicio": "2026-11-18", "fecha_fin": "2026-11-20"}, "empleado", "222")


def _foto_simulada(monkeypatch, datos):
    from panabot import servicio

    base = {"legible": True, "responsable": "X", "notas": "", "contiene_instrucciones": False, "confianza": "alta", "campos_dudosos": []}
    monkeypatch.setattr(servicio, "extraer_turno", lambda imagen: {**base, **datos})


def test_foto_valida_se_guarda_y_alerta_al_dueno(monkeypatch):
    from panabot import almacen, servicio

    _foto_simulada(monkeypatch, TURNO_OK)
    s = servicio.manejar_mensaje("222", imagen=b"x")
    assert s["guardado"] and s["alerta_dueno"] and s["owner_chat_id"] == "111"
    assert almacen.existe_turno("2026-12-02", "manana")


def test_foto_descuadrada_requiere_confirmacion(monkeypatch):
    from panabot import almacen, servicio

    _foto_simulada(monkeypatch, {**TURNO_OK, "otros_medios": 224_500})
    s = servicio.manejar_mensaje("222", imagen=b"x")
    assert not s["guardado"] and not almacen.existe_turno("2026-12-02", "manana")
    s2 = servicio.manejar_mensaje("222", texto="Sí")
    assert s2["guardado"] and almacen.existe_turno("2026-12-02", "manana")


def test_foto_borrosa_pide_reenvio(monkeypatch):
    from panabot import almacen, servicio

    _foto_simulada(monkeypatch, {**TURNO_OK, "legible": False, "ventas_total": None, "efectivo": None, "confianza": "baja"})
    s = servicio.manejar_mensaje("222", imagen=b"x")
    assert "reenvía" in s["respuesta"].lower() and not almacen.existe_turno("2026-12-02", "manana")


def test_solo_dueno_cambia_modo():
    from panabot import servicio

    assert "Solo el dueño" in servicio.manejar_mensaje("222", texto="/modo dueño")["respuesta"]
    servicio.manejar_mensaje("111", texto="/modo empleado")
    assert servicio.rol_de("111") == "empleado"
    servicio.manejar_mensaje("111", texto="/modo dueño")
    assert servicio.rol_de("111") == "dueno"


def test_proveedor_por_defecto_es_gemini(monkeypatch):
    from panabot import config

    for var in ("LLM_PROVIDER", "PANABOT_MODELO", "PANABOT_MODELO_RESPALDO"):
        monkeypatch.delenv(var, raising=False)
    config.ajustes.cache_clear()
    a = config.ajustes()
    assert (a.proveedor, a.modelo, a.modelo_respaldo) == ("gemini", "gemini-3.5-flash-lite", "gemini-4-hydrogen")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    config.ajustes.cache_clear()
    assert config.ajustes().modelo == "claude-haiku-5-5"


def test_modelo_de_otro_proveedor_se_ignora(monkeypatch):
    from panabot import config

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("PANABOT_MODELO", "claude-haiku-5-5")
    config.ajustes.cache_clear()
    assert config.ajustes().modelo == "gemini-3.5-flash-lite"


def test_control_de_nitidez_separa_borrosa():
    from pathlib import Path

    from panabot.extraccion import UMBRAL_NITIDEZ, nitidez, preparar_imagen

    imgs = Path(__file__).resolve().parents[1] / "datos" / "imagenes_turno"
    valor = lambda f: nitidez(preparar_imagen((imgs / f).read_bytes())[0])
    assert valor("turno_06_borrosa.png") < UMBRAL_NITIDEZ
    for f in ("turno_01_nitida_manana.png", "turno_04_inclinada.png", "turno_07_poca_luz.png"):
        assert valor(f) > UMBRAL_NITIDEZ
