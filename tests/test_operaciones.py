import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    monkeypatch.setenv("OPS_DB", str(tmp_path / "test.db"))


def test_buscar_pedido_existente_y_no_existente():
    from operaciones.herramientas import buscar_pedido

    pedido = json.loads(buscar_pedido(" rn-10244 ", "Bicis.Moncayo@example.com"))
    assert pedido["encontrado"] and pedido["estado"] == "en reparto" and pedido["transportista"] == "GLS"
    assert "cliente" not in pedido
    assert json.loads(buscar_pedido("RN-99999", "bicis.moncayo@example.com")) == {"encontrado": False, "referencia": "RN-99999"}


def test_buscar_pedido_de_otro_cliente_no_se_distingue_de_uno_inexistente():
    from operaciones.herramientas import buscar_pedido

    assert json.loads(buscar_pedido("RN-10244", "intruso@example.com")) == {"encontrado": False, "referencia": "RN-10244"}


def test_consultar_stock_por_nombre_y_sku():
    from operaciones.herramientas import consultar_stock

    cubierta = json.loads(consultar_stock("tubeless"))
    assert cubierta[0]["unidades"] == 0 and cubierta[0]["reposicion"] == "2026-12-19"
    assert json.loads(consultar_stock("CAD-11V"))[0]["sku"] == "CAD-11V-HG"
    assert json.loads(consultar_stock("no existe")) == []


@pytest.mark.parametrize(
    "pregunta,fuente",
    [
        ("¿Puedo devolver una cadena cortada a medida?", "devoluciones"),
        ("el paquete llegó dañado", "envios"),
        ("cambiar el NIF de una factura", "facturacion"),
        ("garantía de unas pastillas gastadas", "garantias"),
    ],
)
def test_buscar_politica_encuentra_el_documento(pregunta, fuente):
    from operaciones.herramientas import buscar_politica

    assert json.loads(buscar_politica(pregunta))[0]["fuente"] == fuente


def test_registrar_triaje_guarda_el_borrador():
    from operaciones.datos import conectar
    from operaciones.herramientas import registrar_triaje

    r = json.loads(registrar_triaje("c99", "stock", "media", "Pregunta stock", "Hola...", False))
    with conectar() as con:
        fila = con.execute("SELECT * FROM triajes WHERE id=?", (r["triaje_id"],)).fetchone()
    assert fila["correo_id"] == "c99" and fila["escalar"] == 0


def test_coste_por_llamada_y_contador():
    from operaciones.coste import Contador, coste_usd
    from operaciones.datos import conectar

    assert coste_usd("claude-opus-5-5", 1_000_000, 0) == pytest.approx(4.0)
    assert coste_usd("claude-opus-5-5", 0, 0, cache_lectura=1_000_000) == pytest.approx(0.20)
    with pytest.raises(KeyError):
        coste_usd("modelo-inventado", 1, 1)

    c = Contador("c01")
    uso = SimpleNamespace(input_tokens=2000, output_tokens=500, cache_read_input_tokens=10_000, cache_creation_input_tokens=0)
    c.registrar("claude-opus-5-5", uso)
    c.registrar("claude-opus-5-5", uso)
    assert c.llamadas == 2
    assert c.coste == pytest.approx(2 * (2000 * 4 + 500 * 20 + 10_000 * 0.2) / 1e6)
    with conectar() as con:
        assert con.execute("SELECT COUNT(*) FROM llamadas WHERE correo_id='c01'").fetchone()[0] == 2


async def test_servidor_mcp_expone_las_cuatro_herramientas():
    from servidor_mcp import servidor

    nombres = {t.name for t in await servidor.list_tools()}
    assert nombres == {"buscar_pedido", "consultar_stock", "buscar_politica", "registrar_triaje"}
    triaje = next(t for t in await servidor.list_tools() if t.name == "registrar_triaje")
    assert "incidencia_transporte" in json.dumps(triaje.input_schema)


async def test_servidor_mcp_ejecuta_una_herramienta():
    from servidor_mcp import servidor

    resultado = await servidor.call_tool("buscar_pedido", {"referencia": "RN-10262", "remitente": "rutas.pirineo@example.com"})
    assert "incidencia transporte" in json.dumps(resultado.model_dump(), ensure_ascii=False)


def test_puntuar_eval():
    from evals.evaluar import puntuar

    esperado = {"categoria": "stock", "escalar": False, "debe_usar": ["consultar_stock"]}
    assert puntuar(esperado, {"categoria": "stock", "escalar": 0}, ["consultar_stock"]) == {
        "categoria": True, "escalar": True, "herramientas": True}
    assert puntuar(esperado, None, []) == {"categoria": False, "escalar": False, "herramientas": False}
    assert puntuar(esperado, {"categoria": "otro", "escalar": 1}, [])["herramientas"] is False


def test_bandeja_y_esperado_cuadran():
    raiz = Path(__file__).resolve().parent.parent
    ids = {json.loads(p.read_text(encoding="utf-8"))["id"] for p in (raiz / "bandeja").glob("*.json")}
    assert ids == set(json.loads((raiz / "evals" / "esperado.json").read_text(encoding="utf-8")))
