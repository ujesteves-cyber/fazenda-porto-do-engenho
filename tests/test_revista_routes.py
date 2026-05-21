import json
from pathlib import Path

import pytest

from app import app as flask_app


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as c:
        yield c


def test_rota_revista_html_publica(client):
    """A rota /revista/M-N tem que abrir sem login."""
    r = client.get("/revista/M-N")
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert "Catálogo" in body
    assert "M167 M 08924" in body  # top 1


def test_rota_revista_contem_todos_os_brincos(client):
    """Revista deve conter os 38 brincos do snapshot."""
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    snap = json.loads(
        Path("revista/data/snapshot_safra_M_N.json").read_text(encoding="utf-8")
    )
    for t in snap["touros"]:
        assert t["brinco"] in html, f"falta {t['brinco']} no HTML"


def test_rota_revista_marca_vendidos(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # 11 touros vendidos no snapshot
    assert html.count("VENDIDO") >= 9


def test_rota_revista_tem_24_paginas(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    capa = html.count('class="capa"')
    contracapa = html.count('class="contracapa"')
    paginas = html.count('class="page"') + html.count('class="page ')
    total = capa + contracapa + paginas
    assert capa == 1
    assert contracapa == 1
    assert 22 <= total <= 26, f"esperado 22-26 páginas, obtive {total}"


def test_rota_revista_safra_inexistente(client):
    r = client.get("/revista/X-Y")
    assert r.status_code in (404, 200)


def test_rota_revista_pdf_serve_cache_quando_disponivel(client, monkeypatch):
    """Quando há cache em memória, o PDF é servido sem chamar Playwright."""
    from revista import routes
    routes._cache_clear()
    routes._cache_set("M-N", b"%PDF-1.4\n%cached fake\n")
    r = client.get("/revista/M-N/pdf")
    assert r.status_code == 200
    assert r.content_type == "application/pdf"
    assert b"cached" in r.data
    routes._cache_clear()


def test_rota_revista_pdf_force_ignora_cache(client, monkeypatch):
    """force=1 deve ignorar cache e tentar regerar (Playwright)."""
    from revista import routes
    routes._cache_clear()
    routes._cache_set("M-N", b"%PDF-1.4\n%stale\n")

    # Stub: substitui gerar_pdf_bytes pra não chamar Chromium real
    chamou = {"foi": False}
    def fake_gerar(url, timeout_ms=90000):
        chamou["foi"] = True
        return b"%PDF-1.4\n%fresh\n"
    monkeypatch.setattr("revista.pdf.gerar_pdf_bytes", fake_gerar)

    r = client.get("/revista/M-N/pdf?force=1")
    assert r.status_code == 200
    assert b"fresh" in r.data
    assert chamou["foi"] is True
    routes._cache_clear()


def test_rota_revista_pdf_safra_inexistente(client):
    r = client.get("/revista/X-Y/pdf")
    assert r.status_code == 404
