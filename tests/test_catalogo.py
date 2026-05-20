import os
import sqlite3
import tempfile
import pytest
from pathlib import Path

import app as flask_app_module


@pytest.fixture
def client():
    """Flask test client com DB temporário isolado."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    flask_app_module.app.config["TESTING"] = True
    conn = sqlite3.connect(db_path)
    schema = Path("schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    conn.execute(
        "INSERT INTO usuarios (nome, email, senha_hash, papel) "
        "VALUES (?, ?, ?, ?)",
        ("Tester", "test@ex.com", "x", "master")
    )
    conn.commit()
    conn.close()

    original_get_db = flask_app_module.get_db

    def get_db_test():
        from flask import g
        if "db" not in g:
            g.db = sqlite3.connect(db_path)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    flask_app_module.get_db = get_db_test

    with flask_app_module.app.test_client() as c:
        with c.session_transaction() as sess:
            sess["user_id"] = 1
            sess["user_nome"] = "Tester"
            sess["papel"] = "master"
        yield c

    flask_app_module.get_db = original_get_db
    os.close(db_fd)
    os.unlink(db_path)


def _insert_touro(client, **kw):
    """Insere um touro de estoque no DB temporário."""
    with client.application.app_context():
        db = flask_app_module.get_db()
        db.execute(
            "INSERT OR IGNORE INTO estoque_grupos (id, nome) VALUES (1, 'Safra Teste')"
        )
        cols = ['brinco', 'grupo_id', 'iciagen', 'idesm', 'rmat', 'ifrig',
                'peso', 'data_nasc', 'pai', 'preco', 'vendido', 'video_url']
        defaults = {
            'brinco': 'A1', 'grupo_id': 1, 'iciagen': 0.50, 'idesm': 0.30,
            'rmat': 0.20, 'ifrig': 0.10, 'peso': 480, 'data_nasc': '01/01/2023',
            'pai': 'TOURO PAI', 'preco': 10000.0, 'vendido': 0, 'video_url': None,
        }
        defaults.update(kw)
        db.execute(
            f"INSERT INTO estoque_touros ({','.join(cols)}) "
            f"VALUES ({','.join('?' * len(cols))})",
            [defaults[c] for c in cols]
        )
        db.commit()


def test_schema_tem_coluna_preco(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        cols = [r[1] for r in
                db.execute("PRAGMA table_info(estoque_touros)").fetchall()]
        assert 'preco' in cols


def test_schema_tem_tabela_catalogo_config(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        tabelas = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        assert 'catalogo_config' in tabelas


def test_catalogo_config_helper_cria_e_reusa(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        c1 = flask_app_module._catalogo_config(db)
        c2 = flask_app_module._catalogo_config(db)
        assert c1["token"]
        assert len(c1["token"]) >= 12
        assert c1["token"] == c2["token"]  # idempotente


def test_estoque_editar_nao_aceita_mais_preco(client):
    # preco deixou de ser editável — a fórmula governa o preço.
    _insert_touro(client, brinco="A12")
    r = client.put("/api/estoque/1", json={"preco": "12500.50"})
    assert r.status_code == 400


def test_catalogo_config_endpoint_retorna_token_url(client):
    r = client.get("/api/catalogo/config")
    assert r.status_code == 200
    assert len(r.json["token"]) >= 12
    assert r.json["url"].endswith("/c/" + r.json["token"])
    assert r.json["ativo"] is True


def test_catalogo_config_salvar_ativo(client):
    r = client.post("/api/catalogo/config", json={"ativo": False})
    assert r.status_code == 200
    assert client.get("/api/catalogo/config").json["ativo"] is False


def test_catalogo_regenerar_muda_token(client):
    t1 = client.get("/api/catalogo/config").json["token"]
    r = client.post("/api/catalogo/regenerar")
    assert r.status_code == 200
    assert r.json["token"] != t1
    assert client.get("/api/catalogo/config").json["token"] == r.json["token"]
    # o link antigo deve parar de funcionar
    assert client.get(f"/c/{t1}").status_code == 404
    assert client.get(f"/c/{t1}/dados").status_code == 404


def _token(client):
    return client.get("/api/catalogo/config").json["token"]


def test_catalogo_dados_token_invalido_404(client):
    assert client.get("/c/tokenfalso/dados").status_code == 404


def test_catalogo_dados_inclui_vendidos(client):
    token = _token(client)
    _insert_touro(client, brinco="DISP", vendido=0, preco=10000)
    _insert_touro(client, brinco="VEND", vendido=1, preco=9000)
    r = client.get(f"/c/{token}/dados")
    assert r.status_code == 200
    touros = {t["brinco"]: t for t in r.json["touros"]}
    assert "DISP" in touros and touros["DISP"]["vendido"] == 0
    assert "VEND" in touros and touros["VEND"]["vendido"] == 1


def test_catalogo_dados_inativo_404(client):
    token = _token(client)
    client.post("/api/catalogo/config", json={"ativo": False})
    assert client.get(f"/c/{token}/dados").status_code == 404


def test_orcamento_pdf_gera_bytes(client):
    _insert_touro(client, brinco="A1", vendido=0)
    _insert_touro(client, brinco="A2", vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1, 2], 'Fulano')
        assert erro is None
        assert buf.getvalue()[:4] == b'%PDF'


def test_orcamento_pdf_rejeita_vendido(client):
    _insert_touro(client, brinco="V1", preco=10000, vendido=1)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1], None)
        assert buf is None
        assert 'vendido' in erro.lower()


def test_orcamento_pdf_rejeita_sem_preco(client):
    _insert_touro(client, brinco="SP", iciagen=None, vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1], None)
        assert buf is None
        assert 'preço' in erro.lower() or 'preco' in erro.lower()


def test_orcamento_pdf_dedup_ids(client):
    _insert_touro(client, brinco="D1", vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1, 1, 1], None)
        assert erro is None
        assert buf.getvalue()[:4] == b'%PDF'


def test_orcamento_pdf_nome_com_xml_nao_quebra(client):
    _insert_touro(client, brinco="X1", vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(
            db, logo, [1], 'Fazenda <Boi> & Cia')
        assert erro is None
        assert buf.getvalue()[:4] == b'%PDF'


def test_orcamento_route_gera_pdf(client):
    token = _token(client)
    _insert_touro(client, brinco="A1", vendido=0)
    _insert_touro(client, brinco="A2", vendido=0)
    _set_arroba(client, 300)
    r = client.post(f"/c/{token}/orcamento.pdf",
                     json={"bull_ids": [1, 2], "cliente_nome": "Fulano"})
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert r.data[:4] == b"%PDF"


def test_orcamento_route_selecao_vazia_400(client):
    token = _token(client)
    r = client.post(f"/c/{token}/orcamento.pdf", json={"bull_ids": []})
    assert r.status_code == 400


def test_orcamento_route_touro_vendido_400(client):
    token = _token(client)
    _insert_touro(client, brinco="V1", preco=10000, vendido=1)
    r = client.post(f"/c/{token}/orcamento.pdf", json={"bull_ids": [1]})
    assert r.status_code == 400


def test_orcamento_route_sem_preco_400(client):
    token = _token(client)
    _insert_touro(client, brinco="SP", iciagen=None, vendido=0)
    _set_arroba(client, 300)
    r = client.post(f"/c/{token}/orcamento.pdf", json={"bull_ids": [1]})
    assert r.status_code == 400


def test_orcamento_route_token_invalido_404(client):
    r = client.post("/c/tokenfalso/orcamento.pdf", json={"bull_ids": [1]})
    assert r.status_code == 404


def test_catalogo_pagina_valida_200(client):
    token = _token(client)
    r = client.get(f"/c/{token}")
    assert r.status_code == 200
    assert b'Cat' in r.data


def test_catalogo_pagina_invalida_404(client):
    r = client.get("/c/tokenfalso")
    assert r.status_code == 404


def test_catalogo_config_tem_coluna_valor_arroba(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        cols = [r[1] for r in
                db.execute("PRAGMA table_info(catalogo_config)").fetchall()]
        assert 'valor_arroba' in cols


def test_catalogo_config_salva_e_devolve_valor_arroba(client):
    r = client.post("/api/catalogo/config", json={"valor_arroba": "325.50"})
    assert r.status_code == 200
    cfg = client.get("/api/catalogo/config").json
    assert cfg["valor_arroba"] == 325.50


def _set_arroba(client, valor):
    """Define o valor da arroba via o endpoint de config."""
    return client.post("/api/catalogo/config", json={"valor_arroba": valor})


def test_catalogo_dados_preco_calculado(client):
    token = _token(client)
    _insert_touro(client, brinco="CALC", iciagen=0.5, vendido=0)
    # Sem arroba definida → preço é null
    sem = client.get(f"/c/{token}/dados").json["touros"]
    assert sem[0]["preco"] is None
    # Com arroba definida → preço calculado: ((3.6*0.5)+20)*300 = 6540.0
    _set_arroba(client, 300)
    com = client.get(f"/c/{token}/dados").json["touros"]
    assert com[0]["preco"] == 6540.0


def test_schema_tem_coluna_video_url(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        cols = [r[1] for r in
                db.execute("PRAGMA table_info(estoque_touros)").fetchall()]
        assert 'video_url' in cols


def test_set_video_url_valida_youtube(client):
    _insert_touro(client, brinco="V1")
    r = client.post("/api/estoque/1/video",
                    json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert r.status_code == 200
    assert r.json["ok"] is True
    assert r.json["kind"] == "youtube"
    assert r.json["embed_url"].startswith("https://www.youtube-nocookie.com/embed/")
    with client.application.app_context():
        db = flask_app_module.get_db()
        row = db.execute("SELECT video_url FROM estoque_touros WHERE id=1").fetchone()
        assert row["video_url"] == "https://youtu.be/dQw4w9WgXcQ"


def test_set_video_url_invalida_javascript(client):
    _insert_touro(client, brinco="V2")
    r = client.post("/api/estoque/1/video",
                    json={"url": "javascript:alert(1)"})
    assert r.status_code == 400
    assert "url" in r.json["erro"].lower() or "inválid" in r.json["erro"].lower()


def test_set_video_url_remover(client):
    _insert_touro(client, brinco="V3", video_url="https://youtu.be/ABC")
    r = client.post("/api/estoque/1/video", json={"url": None})
    assert r.status_code == 200
    assert r.json["kind"] == "none"
    with client.application.app_context():
        db = flask_app_module.get_db()
        row = db.execute("SELECT video_url FROM estoque_touros WHERE id=1").fetchone()
        assert row["video_url"] is None


def test_set_video_url_sem_login(client):
    _insert_touro(client, brinco="V4")
    with client.session_transaction() as s:
        s.clear()
    r = client.post("/api/estoque/1/video",
                    json={"url": "https://youtu.be/X"})
    assert r.status_code == 401


def test_set_video_url_touro_inexistente(client):
    r = client.post("/api/estoque/999/video",
                    json={"url": "https://youtu.be/X"})
    assert r.status_code == 404


def test_catalogo_dados_inclui_campos_video_youtube(client):
    token = _token(client)
    _insert_touro(client, brinco="YT",
                  video_url="https://youtu.be/dQw4w9WgXcQ")
    r = client.get(f"/c/{token}/dados").json["touros"][0]
    assert r["video_kind"] == "youtube"
    assert r["video_embed"].startswith("https://www.youtube-nocookie.com/embed/")
    assert r["video_thumb"].startswith("https://img.youtube.com/vi/")
    assert r["video_external"] == "https://youtu.be/dQw4w9WgXcQ"


def test_catalogo_dados_sem_video(client):
    token = _token(client)
    _insert_touro(client, brinco="SV", video_url=None)
    r = client.get(f"/c/{token}/dados").json["touros"][0]
    assert r["video_kind"] == "none"
    assert r["video_embed"] is None
    assert r["video_thumb"] is None
    assert r["video_external"] is None
