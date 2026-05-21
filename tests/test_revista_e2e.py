"""End-to-end: gera revista completa e valida critérios de aceitação."""
import json
import re
from pathlib import Path

import pytest

from app import app as flask_app


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as c:
        yield c


def test_revista_html_contem_todos_os_38_brincos(client):
    r = client.get("/revista/M-N")
    assert r.status_code == 200
    html = r.get_data(as_text=True)

    snap = json.loads(
        Path("revista/data/snapshot_safra_M_N.json").read_text(encoding="utf-8")
    )
    for t in snap["touros"]:
        assert t["brinco"] in html, f"falta {t['brinco']} no HTML"


def test_revista_html_tem_total_de_paginas_esperado(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    capa = html.count('class="capa"')
    contracapa = html.count('class="contracapa"')
    paginas = len(re.findall(r'class="page"|class="page ', html))
    total = capa + contracapa + paginas
    assert capa == 1
    assert contracapa == 1
    assert 22 <= total <= 26, f"esperado entre 22-26 páginas, obtive {total}"


def test_revista_marca_vendidos(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    n_vendido = html.count("VENDIDO")
    assert n_vendido >= 9, f"esperado ≥9 marcações VENDIDO, obtive {n_vendido}"


def test_revista_tem_todos_os_videos_no_html(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    snap = json.loads(
        Path("revista/data/snapshot_safra_M_N.json").read_text(encoding="utf-8")
    )
    n_videos = sum(1 for t in snap["touros"] if t.get("video_external"))
    n_callback = html.count("abrirVideo(")
    assert n_callback >= n_videos, (
        f"esperado ≥{n_videos} chamadas abrirVideo, obtive {n_callback}"
    )


def test_revista_top1_destaque_visivel(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    assert "M167 M 08924" in html
    assert "17.30" in html or "17,30" in html


def test_revista_preco_minimo_e_maximo_aparecem(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    assert "12.292" in html
    assert "28.798" in html


def test_revista_kpis_incluem_top_pais(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    assert "SAUVIGNON AJ" in html
    assert "CIA LORD DA MATA" in html
    assert "CIA BERNABEU AJ" in html
