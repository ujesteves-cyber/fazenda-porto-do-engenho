import io
import sqlite3

import pytest

from tests.estacao_util import cliente, planilha_minima


@pytest.fixture
def ambiente():
    with cliente() as (c, db_path):
        yield c, db_path


@pytest.fixture
def client(ambiente):
    return ambiente[0]


@pytest.fixture
def estacao(client):
    """Estação com 4 matrizes, 2 touros e um protocolo de R$ 50."""
    assert client.post("/estacao/api/estacoes", json={"nome": "2026/2027"}).status_code == 200
    ids = []
    for brinco in ("A1", "A2", "A3", "A4"):
        r = client.post("/estacao/api/matrizes", json={
            "brinco": brinco, "categoria": "multipara", "lote": "paridas",
            "semen_principal": "touro a", "semen_reserva": "touro b"})
        assert r.status_code == 200, r.json
        ids.append(r.json["id"])
    client.post("/estacao/api/semen", json={"touro": "Touro A", "preco_dose": "30", "estoque_inicial": 3})
    client.post("/estacao/api/protocolo", json={
        "produto": "IMPLANTE", "conteudo": 1, "preco_emb": 50, "dose_vaca": 1,
        "dose_novilha": 1, "dose_receptora": 1, "usos": 1})
    return ids


def _sql(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        linhas = conn.execute(sql, params).fetchall()
        conn.commit()
        return linhas
    finally:
        conn.close()


def test_api_exige_login():
    with cliente() as (c, _):
        with c.session_transaction() as sess:
            sess.clear()
        assert c.get("/estacao/api/dashboard").status_code == 401
        assert c.get("/estacao/").status_code == 302


def test_sem_estacao_a_api_avisa_e_as_paginas_abrem(client):
    r = client.get("/estacao/api/dashboard")
    assert r.status_code == 404 and r.json["sem_estacao"] is True
    for pagina in ("", "iatf", "te", "fotos", "semen", "custos", "agenda", "config"):
        assert client.get(f"/estacao/{pagina}").status_code == 200
    assert client.get("/estacao/api/config").json["estacao"] is None


def test_paginas_abrem_com_estacao(client, estacao):
    for pagina in ("", "iatf", "te", "fotos", "semen", "custos", "agenda", "config"):
        r = client.get(f"/estacao/{pagina}")
        assert r.status_code == 200
        assert "2026/2027" in r.get_data(as_text=True)


def test_lancamento_de_ia_e_dg_em_massa(client, estacao):
    r = client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": estacao[:3], "rodada": 1, "data_ia": "2026-10-30", "inseminador": "João"})
    assert r.json == {"ok": True, "lancadas": 3, "sem_touro": [], "fora": []}
    r = client.post("/estacao/api/iatf/dg-em-massa", json={
        "ids": estacao[:2], "rodada": 1, "dg": "P", "data_dg": "2026-11-29"})
    assert r.json == {"ok": True, "atualizadas": 2, "sem_ia": 0}
    r = client.post("/estacao/api/iatf/dg-em-massa", json={"ids": estacao[2:], "rodada": 1, "dg": "V"})
    assert r.json["atualizadas"] == 1 and r.json["sem_ia"] == 1     # A4 não tem IA

    # vazia da R1 volta na R2 com o sêmen reserva
    r = client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": [estacao[2]], "rodada": 2, "data_ia": "2026-11-30", "touro_modo": "reserva"})
    assert r.json["lancadas"] == 1

    iatf = client.get("/estacao/api/iatf").json
    por_brinco = {m["brinco"]: m for m in iatf["matrizes"]}
    assert por_brinco["A1"]["resultado"] == "Prenhez R1"
    assert por_brinco["A1"]["ias"]["1"]["touro"] == "TOURO A"
    assert por_brinco["A1"]["ias"]["1"]["inseminador"] == "João"
    assert por_brinco["A1"]["parto_previsto"] == "2027-08-19"
    assert por_brinco["A3"]["resultado"] == "Aguardando DG R2"
    assert por_brinco["A3"]["ias"]["2"]["touro"] == "TOURO B"
    assert por_brinco["A4"]["resultado"] == "Não inseminada"
    assert iatf["opcoes"]["lotes"] == ["PARIDAS"]
    assert iatf["opcoes"]["inseminadores"] == ["João", "Melriques"]     # R2 sem nome: padrão

    k = client.get("/estacao/api/dashboard").json["kpis"]
    assert k["aptas"] == 4 and k["total_ias"] == 4 and k["prenhes"] == 2
    assert k["taxa_r1"] == pytest.approx(2 / 3)
    assert k["acumulada"] == 0.5
    # 4 protocolos de R$ 50 + 3 doses de TOURO A a R$ 30 (TOURO B sem preço)
    assert k["custo_apropriado"] == pytest.approx(290)
    assert k["custo_prenhez"] == pytest.approx(145)


def test_ia_em_massa_valida_entrada(client, estacao):
    base = {"ids": estacao, "rodada": 1, "data_ia": "2026-10-30"}
    assert client.post("/estacao/api/iatf/ia-em-massa", json={**base, "rodada": 4}).status_code == 400
    assert client.post("/estacao/api/iatf/ia-em-massa", json={**base, "data_ia": "30/10/2026"}).status_code == 400
    assert client.post("/estacao/api/iatf/ia-em-massa", json={**base, "ids": []}).status_code == 400
    assert client.post("/estacao/api/iatf/ia-em-massa", json={**base, "ids": [9999]}).status_code == 404
    assert client.post("/estacao/api/iatf/dg-em-massa", json={"ids": estacao, "rodada": 1, "dg": "X"}).status_code == 400
    assert client.get("/estacao/api/dashboard").json["kpis"]["total_ias"] == 0


def test_edicao_completa_da_matriz(client, estacao):
    mid = estacao[0]
    r = client.put(f"/estacao/api/matrizes/{mid}", json={
        "brinco": "A1", "categoria": "MULTIPARA", "lote": "PARIDAS", "situacao": "Apta",
        "semen_principal": "TOURO A", "data_parto": "2026-09-01",
        "touro_repasse": "touro x", "dg_final": "P", "concepcao_repasse": "2027-01-10",
        "ias": {"1": {"data_ia": "2026-10-30", "touro": "TOURO A", "dg": "V"},
                "2": {"data_ia": "2026-11-30", "touro": "TOURO B", "dg": "V"},
                "3": {"data_ia": ""}}})
    assert r.status_code == 200, r.json
    m = next(x for x in client.get("/estacao/api/iatf").json["matrizes"] if x["id"] == mid)
    assert m["resultado"] == "Prenhez repasse" and m["touro_prenhez"] == "TOURO X"
    assert m["parto_previsto"] == "2027-10-30" and m["dpp"] == 49 and m["n_ias"] == 2

    # tirar a data apaga a IA; DG sem data é recusado
    r = client.put(f"/estacao/api/matrizes/{mid}", json={
        "brinco": "A1", "ias": {"2": {"data_ia": ""}}})
    assert r.status_code == 200
    m = next(x for x in client.get("/estacao/api/iatf").json["matrizes"] if x["id"] == mid)
    assert "2" not in m["ias"] and m["n_ias"] == 1
    r = client.put(f"/estacao/api/matrizes/{mid}", json={"brinco": "A1", "ias": {"3": {"dg": "P"}}})
    assert r.status_code == 400

    assert client.put(f"/estacao/api/matrizes/{mid}", json={"brinco": "A2"}).status_code == 409
    assert client.post("/estacao/api/matrizes", json={"brinco": ""}).status_code == 400
    assert client.put("/estacao/api/matrizes/9999", json={"brinco": "ZZ"}).status_code == 404
    assert client.delete(f"/estacao/api/matrizes/{mid}").status_code == 200
    assert len(client.get("/estacao/api/iatf").json["matrizes"]) == 3


def test_notas_semen_e_protocolo_alimentam_os_custos(client, estacao):
    r = client.post("/estacao/api/lancamentos", json={
        "data": "2026-10-08", "categoria": "Sêmen", "descricao": "touro a",
        "fornecedor": "ST Repro", "nota": "17310", "quantidade": 100, "valor_unit": 30})
    assert r.status_code == 200, r.json
    r = client.post("/estacao/api/lancamentos", json={
        "categoria": "Hormônios e implantes", "descricao": "IMPLANTE", "total": "5500"})
    lid = r.json["id"]
    assert client.post("/estacao/api/lancamentos", json={"categoria": "Outra", "total": 1}).status_code == 400
    assert client.post("/estacao/api/lancamentos", json={"categoria": "Sêmen", "total": 1}).status_code == 400

    custos = client.get("/estacao/api/custos").json
    assert custos["custos"]["total"]["lancado"] == 8500
    assert [l["total"] for l in custos["lancamentos"]] == [3000, 5500]
    assert custos["protocolo"]["vaca"] == 50

    semen = client.get("/estacao/api/semen").json["touros"]
    touro_a = next(t for t in semen if t["touro"] == "TOURO A")
    assert touro_a["compradas"] == 100 and touro_a["saldo"] == 103
    assert touro_a["previsto"] == 4 and touro_a["comprar"] == 0

    client.put(f"/estacao/api/lancamentos/{lid}", json={
        "categoria": "Hormônios e implantes", "quantidade": 10, "valor_unit": 55})
    assert client.get("/estacao/api/custos").json["custos"]["total"]["lancado"] == 3550
    assert client.delete(f"/estacao/api/lancamentos/{lid}").status_code == 200
    assert client.delete(f"/estacao/api/lancamentos/{lid}").status_code == 404
    assert client.post("/estacao/api/semen", json={"touro": "touro a"}).status_code == 409

    item = custos["protocolo"]["itens"][0]
    client.put(f"/estacao/api/protocolo/{item['id']}", json={**item, "usos": 2})
    assert client.get("/estacao/api/custos").json["protocolo"]["vaca"] == 25


def test_parametros_e_calendario(client, estacao):
    r = client.put("/estacao/api/parametros", json={"meta_rodada": 0.6, "custo_dg": "12,5", "desc_dg": "US"})
    assert r.status_code == 200, r.json
    cfg = client.get("/estacao/api/config").json
    valores = {p["chave"]: p["valor"] for p in cfg["parametros"]}
    assert valores["meta_rodada"] == 0.6 and valores["custo_dg"] == 12.5 and valores["desc_dg"] == "US"
    assert valores["gestacao"] == 293                    # padrão
    assert client.put("/estacao/api/parametros", json={"meta_rodada": 60}).status_code == 400
    assert client.put("/estacao/api/parametros", json={"inventado": 1}).status_code == 400
    client.put("/estacao/api/parametros", json={"custo_dg": ""})   # vazio volta ao padrão
    assert {p["chave"]: p["valor"] for p in client.get("/estacao/api/config").json["parametros"]}["custo_dg"] == 0

    agenda = client.get("/estacao/api/agenda").json
    lote = agenda["lotes"][0]
    assert lote["nome"] == "PARIDAS" and lote["aptas"] == 4 and agenda["eventos"] == []
    assert client.put(f"/estacao/api/lotes/{lote['id']}", json={"d0_r1": "2026-12-20"}).status_code == 200
    eventos = client.get("/estacao/api/agenda").json["eventos"]
    assert [(e["data"], e["animais"]) for e in eventos] == [
        ("2026-12-20", 4), ("2026-12-28", 4), ("2026-12-30", 4)]
    assert "US" not in eventos[0]["manejo"]


def test_te_a_fresco(client, estacao):
    rec = client.post("/estacao/api/receptoras", json={"brinco": "R1", "d0_protocolo": "2026-11-03"}).json["id"]
    asp = client.post("/estacao/api/aspiracoes", json={
        "doadora": "A4", "data": "2026-11-13", "touro1": "touro a", "touro2": "touro b",
        "oocitos_totais": 20, "oocitos_viaveis": 15, "embrioes": 6, "congelados": 2}).json["id"]
    base = {"data_te": "2026-11-20", "receptora_id": rec, "tipo": "Fresco", "aspiracao_id": asp}
    r = client.post("/estacao/api/tes", json=base)
    assert r.status_code == 400 and "touro" in r.json["erro"]      # sessão com 2 touros
    r = client.post("/estacao/api/tes", json={**base, "touro": "TOURO B", "grau": "1", "cl": "Bom"})
    assert r.status_code == 200, r.json
    tid = r.json["id"]
    client.put(f"/estacao/api/tes/{tid}", json={**base, "touro": "TOURO B", "dg": "P", "sexagem": "f"})

    te = client.get("/estacao/api/te").json
    assert te["opcoes"]["proxima_sessao"] == "OPU-002"
    t = te["tes"][0]
    assert (t["receptora"], t["sessao"], t["doadora"], t["touro"], t["status"], t["sexagem"]) == (
        "R1", "OPU-001", "A4", "TOURO B", "Prenha", "F")
    assert t["parto_previsto"] == "2027-09-02"
    a = te["aspiracoes"][0]
    assert (a["transferidos_fresco"], a["sobra"], a["prenhezes"]) == (1, 3, 1)
    assert te["receptoras"][0]["status"] == "Prenha TE"
    assert te["receptoras"][0]["te_prevista"] == "2026-11-20"

    assert client.delete(f"/estacao/api/receptoras/{rec}").status_code == 409   # tem TE
    assert client.delete(f"/estacao/api/aspiracoes/{asp}").status_code == 409
    assert client.delete(f"/estacao/api/tes/{tid}").status_code == 200
    assert client.delete(f"/estacao/api/aspiracoes/{asp}").status_code == 200
    assert client.delete(f"/estacao/api/receptoras/{rec}").status_code == 200
    r = client.post("/estacao/api/aspiracoes", json={"doadora": "A4", "embrioes": 2, "congelados": 3})
    assert r.status_code == 400


def test_te_congelado_da_baixa_e_devolve_no_estoque_de_embrioes(ambiente, estacao):
    client, db_path = ambiente
    lote = client.post("/api/embrioes", json={
        "doadora": "144/16", "touro": "cia landi", "tipo_semen": "Conv.", "qtd": 2}).json["id"]
    outro = client.post("/api/embrioes", json={
        "doadora": "R3529", "touro": "qlt tarzan", "tipo_semen": "Sex F", "qtd": 1}).json["id"]
    rec = client.post("/estacao/api/receptoras", json={"brinco": "R1"}).json["id"]

    def saldo(lote_id):
        return _sql(db_path, "SELECT qtd_atual FROM embriao_lote WHERE id=?", (lote_id,))[0]["qtd_atual"]

    base = {"data_te": "2026-12-10", "receptora_id": rec, "tipo": "Congelado"}
    assert client.post("/estacao/api/tes", json=base).status_code == 400          # sem lote
    r = client.post("/estacao/api/tes", json={**base, "embriao_lote_id": lote})
    assert r.status_code == 200, r.json
    tid = r.json["id"]
    assert saldo(lote) == 1
    mov = _sql(db_path, "SELECT * FROM embriao_movimento")
    assert len(mov) == 1
    assert (mov[0]["tipo"], mov[0]["qtd"], mov[0]["data"], mov[0]["receptora"]) == (
        "te_interna", 1, "10/12/2026", "R1")
    te = client.get("/estacao/api/te").json
    assert (te["tes"][0]["doadora"], te["tes"][0]["touro"]) == ("144/16", "CIA LANDI")
    assert [e["id"] for e in te["estoque"]] == [lote, outro]

    # editar só o DG não mexe no estoque
    client.put(f"/estacao/api/tes/{tid}", json={**base, "embriao_lote_id": lote, "dg": "P"})
    assert saldo(lote) == 1 and len(_sql(db_path, "SELECT id FROM embriao_movimento")) == 1

    # trocar de lote devolve um e baixa o outro
    client.put(f"/estacao/api/tes/{tid}", json={**base, "embriao_lote_id": outro})
    assert saldo(lote) == 2 and saldo(outro) == 0
    assert [e["id"] for e in client.get("/estacao/api/te").json["estoque"]] == [lote]

    # lote zerado não aceita outra TE, e nada fica gravado pela metade
    r = client.post("/estacao/api/tes", json={**base, "embriao_lote_id": outro})
    assert r.status_code == 400 and "sem saldo" in r.json["erro"]
    assert len(client.get("/estacao/api/te").json["tes"]) == 1

    assert client.delete(f"/estacao/api/tes/{tid}").status_code == 200
    assert saldo(outro) == 1 and _sql(db_path, "SELECT id FROM embriao_movimento") == []


def test_importar_planilha_previa_e_confirmacao(client, tmp_path):
    conteudo = planilha_minima(tmp_path / "estacao.xlsx").read_bytes()

    def enviar(**extra):
        return client.post("/estacao/api/importar", content_type="multipart/form-data", data={
            "arquivo": (io.BytesIO(conteudo), "Estacao_2026-2027.xlsx"), **extra})

    previa = enviar()
    assert previa.status_code == 200, previa.json
    assert previa.json["gravado"] is False and previa.json["nome"] == "2026/2027"
    assert previa.json["contagens"]["matrizes"] == 6 and previa.json["existente"] is None
    assert len(previa.json["avisos"]) == 6      # inclui o lote PARIDAD corrigido para PARIDAS
    assert client.get("/estacao/api/dashboard").status_code == 404      # prévia não grava

    final = enviar(confirmar="1")
    assert final.json["gravado"] is True
    k = client.get("/estacao/api/dashboard").json["kpis"]
    assert k["matrizes"] == 6 and k["aptas"] == 5 and k["total_ias"] == 5 and k["tes"] == 1
    assert enviar().json["existente"]["matrizes"] == 6

    r = client.post("/estacao/api/importar", content_type="multipart/form-data",
                    data={"arquivo": (io.BytesIO(b"x"), "dados.csv")})
    assert r.status_code == 400


def test_usuario_comum_lanca_mas_nao_importa_nem_exclui_matriz(tmp_path):
    with cliente() as (c, _):
        c.post("/estacao/api/estacoes", json={"nome": "2026/2027"})
        mid = c.post("/estacao/api/matrizes", json={"brinco": "A1"}).json["id"]
        with c.session_transaction() as sess:
            sess["papel"] = "usuario"
        import app as flask_app_module
        original = flask_app_module.is_master
        flask_app_module.is_master = lambda user=None: False
        try:
            r = c.post("/estacao/api/iatf/ia-em-massa", json={"ids": [mid], "rodada": 1, "data_ia": "2026-10-30"})
            assert r.status_code == 200
            assert c.get("/estacao/api/custos").status_code == 200      # custos: todos veem
            assert c.delete(f"/estacao/api/matrizes/{mid}").status_code == 403
            assert c.post("/estacao/api/estacoes", json={"nome": "2027/2028"}).status_code == 403
            conteudo = planilha_minima(tmp_path / "e.xlsx").read_bytes()
            r = c.post("/estacao/api/importar", content_type="multipart/form-data",
                       data={"arquivo": (io.BytesIO(conteudo), "e.xlsx")})
            assert r.status_code == 403
        finally:
            flask_app_module.is_master = original


def test_nova_estacao_vira_a_ativa(client, estacao):
    r = client.post("/estacao/api/estacoes", json={"nome": "2027/2028"})
    assert r.status_code == 200
    assert client.post("/estacao/api/estacoes", json={"nome": "2027/2028"}).status_code == 409
    assert client.get("/estacao/api/iatf").json["matrizes"] == []
    cfg = client.get("/estacao/api/config").json
    assert cfg["estacao"]["nome"] == "2027/2028"
    antiga = next(e for e in cfg["estacoes"] if e["nome"] == "2026/2027")
    assert antiga["n_matrizes"] == 4
    client.post(f"/estacao/api/estacoes/{antiga['id']}/ativar")
    assert len(client.get("/estacao/api/iatf").json["matrizes"]) == 4


# ── achados da revisão ──────────────────────────────────────────────

def test_ficha_com_rodadas_parciais_nao_apaga_as_outras(client, estacao):
    """A ficha só manda as rodadas que o usuário mexeu; as demais ficam como estão."""
    mid = estacao[0]
    base = {"brinco": "A1", "categoria": "MULTIPARA", "lote": "PARIDAS"}
    client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": [mid], "rodada": 1, "data_ia": "2026-10-30"})
    client.post("/estacao/api/iatf/dg-em-massa", json={
        "ids": [mid], "rodada": 1, "dg": "V", "data_dg": "2026-11-29"})
    r = client.put(f"/estacao/api/matrizes/{mid}", json={
        **base, "ias": {"2": {"data_ia": "2026-11-30", "touro": "TOURO B"}}})
    assert r.status_code == 200, r.json
    m = next(x for x in client.get("/estacao/api/iatf").json["matrizes"] if x["id"] == mid)
    assert m["ias"]["1"]["dg"] == "V" and m["ias"]["2"]["touro"] == "TOURO B"

    # sem a chave `ias` nada muda nas rodadas
    assert client.put(f"/estacao/api/matrizes/{mid}", json=base).status_code == 200
    m = next(x for x in client.get("/estacao/api/iatf").json["matrizes"] if x["id"] == mid)
    assert set(m["ias"]) == {"1", "2"}


@pytest.mark.parametrize("data", ["0026-10-30", "1026-10-30", "2206-10-30", "9999-12-31"])
def test_data_com_ano_absurdo_e_recusada(client, estacao, data):
    r = client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": estacao[:1], "rodada": 1, "data_ia": data})
    assert r.status_code == 400 and "ano" in r.json["erro"].lower()
    assert client.get("/estacao/api/dashboard").status_code == 200


@pytest.mark.parametrize("valor", ["nan", "inf", "-inf", "1e999"])
def test_numero_nao_finito_e_recusado(client, estacao, valor):
    r = client.post("/estacao/api/semen", json={"touro": "Touro Z", "preco_dose": valor})
    assert r.status_code == 400
    r = client.put("/estacao/api/parametros", json={"custo_dg": valor})
    assert r.status_code == 400
    assert client.get("/estacao/api/dashboard").status_code == 200


def test_parametros_de_dias_tem_limite(client, estacao):
    r = client.put("/estacao/api/parametros", json={"gestacao": "99999999"})
    assert r.status_code == 400 and "Gestação" in r.json["erro"]
    assert client.put("/estacao/api/parametros", json={"dias_dg": "2,5"}).status_code == 400
    assert client.put("/estacao/api/parametros", json={"gestacao": "290"}).status_code == 200
    client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": estacao[:1], "rodada": 1, "data_ia": "2026-10-30"})
    assert client.get("/estacao/api/dashboard").status_code == 200


def test_te_congelado_importado_sem_lote_pode_ser_editado(ambiente, estacao):
    """TE congelado vindo da planilha não tem lote do estoque; editar não exige um."""
    client, db_path = ambiente
    rec = client.post("/estacao/api/receptoras", json={"brinco": "R1"}).json["id"]
    eid = _sql(db_path, "SELECT id FROM estacoes")[0]["id"]
    _sql(db_path, """INSERT INTO estacao_tes (estacao_id, data_te, receptora_id, tipo, doadora, touro)
                     VALUES (?, '2026-12-10', ?, 'Congelado', '144/16', 'CIA LANDI')""", (eid, rec))
    te = client.get("/estacao/api/te").json["tes"][0]
    base = {"data_te": "2026-12-10", "receptora_id": rec, "tipo": "Congelado"}

    r = client.put(f"/estacao/api/tes/{te['id']}", json={**base, "dg": "P"})
    assert r.status_code == 200, r.json
    te = client.get("/estacao/api/te").json["tes"][0]
    assert (te["dg"], te["doadora"], te["touro"]) == ("P", "144/16", "CIA LANDI")
    assert _sql(db_path, "SELECT id FROM embriao_movimento") == []

    # ao escolher um lote, a baixa passa a existir
    lote = client.post("/api/embrioes", json={
        "doadora": "144/16", "touro": "cia landi", "tipo_semen": "Conv.", "qtd": 2}).json["id"]
    r = client.put(f"/estacao/api/tes/{te['id']}", json={**base, "embriao_lote_id": lote})
    assert r.status_code == 200, r.json
    assert _sql(db_path, "SELECT qtd_atual FROM embriao_lote WHERE id=?", (lote,))[0]["qtd_atual"] == 1
    # e TE nova continua exigindo o lote
    assert client.post("/estacao/api/tes", json=base).status_code == 400


def test_excluir_lote_de_embrioes_usado_em_te_avisa_em_vez_de_quebrar(ambiente, estacao):
    client, db_path = ambiente
    lote = client.post("/api/embrioes", json={
        "doadora": "144/16", "touro": "cia landi", "tipo_semen": "Conv.", "qtd": 2}).json["id"]
    rec = client.post("/estacao/api/receptoras", json={"brinco": "R1"}).json["id"]
    assert client.post("/estacao/api/tes", json={
        "data_te": "2026-12-10", "receptora_id": rec, "tipo": "Congelado",
        "embriao_lote_id": lote}).status_code == 200
    r = client.delete(f"/api/embrioes/{lote}")
    assert r.status_code == 409 and "Estação" in r.get_json()["erro"]
    assert len(_sql(db_path, "SELECT id FROM embriao_lote")) == 1


def test_importacao_recusa_arquivo_grande_demais(client, monkeypatch):
    from estacao import routes
    monkeypatch.setattr(routes, "TAMANHO_MAXIMO_PLANILHA", 10)
    r = client.post("/estacao/api/importar", data={
        "arquivo": (io.BytesIO(b"x" * 11), "estacao.xlsx")}, content_type="multipart/form-data")
    assert r.status_code == 400 and "grande" in r.json["erro"]


# ── cio de retorno, equipe padrão e lotes ───────────────────────────

def _matriz(client, mid):
    return next(x for x in client.get("/estacao/api/iatf").json["matrizes"] if x["id"] == mid)


def test_ia_em_cio_de_retorno_marca_a_rodada_anterior_como_vazia(client, estacao):
    a1, a2, a3, a4 = estacao
    client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": [a1, a2, a3], "rodada": 1, "data_ia": "2026-10-30"})
    client.post("/estacao/api/iatf/dg-em-massa", json={
        "ids": [a3], "rodada": 1, "dg": "P", "data_dg": "2026-11-29"})

    r = client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": [a1, a2, a3, a4], "tipo": "cio", "data_ia": "2026-11-20", "touro_modo": "reserva"})
    assert r.status_code == 200, r.json
    assert r.json["lancadas"] == 3
    assert [(f["brinco"], "prenhe" in f["motivo"].lower()) for f in r.json["fora"]] == [("A3", True)]

    m = _matriz(client, a1)
    assert (m["ias"]["1"]["dg"], m["ias"]["1"]["data_dg"], m["ias"]["1"]["dg_cio"]) == ("V", "2026-11-20", 1)
    assert (m["ias"]["2"]["tipo"], m["ias"]["2"]["data_ia"], m["ias"]["2"]["touro"]) == (
        "Cio", "2026-11-20", "TOURO B")
    assert m["ias"]["2"]["inseminador"] == "Melriques"          # padrão da fazenda
    assert m["resultado"] == "Aguardando DG R2"
    # sem IA anterior: é só uma IA em cio na R1
    m4 = _matriz(client, a4)
    assert m4["ias"]["1"]["tipo"] == "Cio" and set(m4["ias"]) == {"1"}
    # a prenhe não foi tocada
    assert set(_matriz(client, a3)["ias"]) == {"1"}

    # cio antes (ou no dia) da IA anterior não faz sentido
    r = client.post("/estacao/api/iatf/ia-em-massa", json={
        "ids": [a1], "tipo": "cio", "data_ia": "2026-11-20"})
    assert r.json["lancadas"] == 0 and "anterior" in r.json["fora"][0]["motivo"]
    # depois de 3 rodadas não há onde lançar
    client.post("/estacao/api/iatf/ia-em-massa", json={"ids": [a1], "tipo": "cio", "data_ia": "2026-12-11"})
    r = client.post("/estacao/api/iatf/ia-em-massa", json={"ids": [a1], "tipo": "cio", "data_ia": "2026-12-30"})
    assert r.json["lancadas"] == 0 and "3" in r.json["fora"][0]["motivo"]


def test_dg_lancado_depois_tira_a_marca_de_cio(client, estacao):
    a1 = estacao[0]
    client.post("/estacao/api/iatf/ia-em-massa", json={"ids": [a1], "rodada": 1, "data_ia": "2026-10-30"})
    client.post("/estacao/api/iatf/ia-em-massa", json={"ids": [a1], "tipo": "cio", "data_ia": "2026-11-20"})
    assert _matriz(client, a1)["ias"]["1"]["dg_cio"] == 1
    client.post("/estacao/api/iatf/dg-em-massa", json={
        "ids": [a1], "rodada": 1, "dg": "V", "data_dg": "2026-11-29"})          # mesmo V: mantém
    assert _matriz(client, a1)["ias"]["1"]["dg_cio"] == 1
    client.post("/estacao/api/iatf/dg-em-massa", json={
        "ids": [a1], "rodada": 1, "dg": "P", "data_dg": "2026-11-29"})
    assert _matriz(client, a1)["ias"]["1"]["dg_cio"] == 0


def test_ficha_grava_o_tipo_da_ia(client, estacao):
    a1 = estacao[0]
    base = {"brinco": "A1", "categoria": "MULTIPARA", "lote": "PARIDAS"}
    r = client.put(f"/estacao/api/matrizes/{a1}", json={**base, "ias": {
        "1": {"data_ia": "2026-10-30", "touro": "TOURO A", "tipo": "Cio"}}})
    assert r.status_code == 200, r.json
    assert _matriz(client, a1)["ias"]["1"]["tipo"] == "Cio"
    r = client.put(f"/estacao/api/matrizes/{a1}", json={**base, "ias": {
        "1": {"data_ia": "2026-10-30", "touro": "TOURO A", "tipo": "monta"}}})
    assert r.status_code == 400


def test_inseminador_padrao_preenche_e_trocar_o_padrao_nao_muda_o_passado(ambiente, estacao):
    client, db_path = ambiente
    a1, a2 = estacao[:2]
    client.post("/estacao/api/iatf/ia-em-massa", json={"ids": [a1], "rodada": 1, "data_ia": "2026-10-30"})
    # IA antiga (importada) sem inseminador gravado
    _sql(db_path, "INSERT INTO estacao_ias (matriz_id, rodada, data_ia, touro) VALUES (?, 1, '2026-10-30', 'TOURO A')", (a2,))
    assert _matriz(client, a1)["ias"]["1"]["inseminador"] == "Melriques"
    assert _matriz(client, a2)["ias"]["1"]["inseminador"] == "Melriques"
    cfg = client.get("/estacao/api/config").json
    assert {p["chave"]: p["valor"] for p in cfg["parametros"]}["inseminador_padrao"] == "Melriques"

    assert client.put("/estacao/api/parametros", json={"inseminador_padrao": "Zé"}).status_code == 200
    assert _matriz(client, a2)["ias"]["1"]["inseminador"] == "Melriques"     # o passado fica com quem fez
    client.post("/estacao/api/iatf/ia-em-massa", json={"ids": [estacao[2]], "rodada": 1, "data_ia": "2026-12-01"})
    assert _matriz(client, estacao[2])["ias"]["1"]["inseminador"] == "Zé"
    assert client.get("/estacao/api/iatf").json["opcoes"]["inseminador_padrao"] == "Zé"


def test_te_guarda_o_veterinario_com_o_padrao_da_fazenda(client, estacao):
    rec = client.post("/estacao/api/receptoras", json={"brinco": "R1"}).json["id"]
    asp = client.post("/estacao/api/aspiracoes", json={
        "sessao": "OPU-001", "doadora": "D1", "touro1": "Touro A", "data": "2026-12-03"}).json["id"]
    base = {"data_te": "2026-12-10", "receptora_id": rec, "tipo": "Fresco", "aspiracao_id": asp}
    tid = client.post("/estacao/api/tes", json=base).json["id"]
    te = client.get("/estacao/api/te").json
    assert te["tes"][0]["veterinario"] == te["opcoes"]["veterinario_padrao"] != ""
    client.put(f"/estacao/api/tes/{tid}", json={**base, "veterinario": "Dra. Ana"})
    assert client.get("/estacao/api/te").json["tes"][0]["veterinario"] == "Dra. Ana"


def test_renomear_lote_leva_matrizes_e_receptoras_junto(client, estacao):
    client.post("/estacao/api/receptoras", json={"brinco": "R1", "lote": "paridas"})
    client.post("/estacao/api/matrizes", json={"brinco": "N1", "lote": "novilhas"})
    lotes = {l["nome"]: l["id"] for l in client.get("/estacao/api/agenda").json["lotes"]}
    r = client.put(f"/estacao/api/lotes/{lotes['PARIDAS']}", json={"nome": "paridas 2026"})
    assert r.status_code == 200, r.json
    iatf = client.get("/estacao/api/iatf").json
    assert iatf["opcoes"]["lotes"] == ["PARIDAS 2026", "NOVILHAS"]
    assert {m["lote"] for m in iatf["matrizes"]} == {"PARIDAS 2026", "NOVILHAS"}
    assert client.get("/estacao/api/te").json["receptoras"][0]["lote"] == "PARIDAS 2026"
    # nome que já existe é recusado (não mistura dois lotes sem querer)
    r = client.put(f"/estacao/api/lotes/{lotes['PARIDAS']}", json={"nome": "Novilhas"})
    assert r.status_code == 409
    # só o D0 continua funcionando
    r = client.put(f"/estacao/api/lotes/{lotes['PARIDAS']}", json={"d0_r1": "2026-10-20"})
    assert r.status_code == 200
    assert client.get("/estacao/api/agenda").json["lotes"][0]["d0_r1"] == "2026-10-20"


def test_migracao_de_banco_antigo_cria_colunas_e_corrige_paridad(tmp_path):
    from estacao import dados
    from tests.estacao_util import RAIZ
    db = sqlite3.connect(tmp_path / "antigo.db")
    db.row_factory = sqlite3.Row
    schema = (RAIZ / "schema.sql").read_text(encoding="utf-8")
    for coluna in ("    tipo         TEXT NOT NULL DEFAULT 'IATF' CHECK (tipo IN ('IATF', 'Cio')),\n",
                   "    dg_cio       INTEGER NOT NULL DEFAULT 0,\n",
                   "    veterinario           TEXT,\n"):
        assert coluna in schema
        schema = schema.replace(coluna, "")
    db.executescript(schema)
    db.execute("INSERT INTO estacoes (nome, ativa) VALUES ('2026/2027', 1)")
    db.execute("INSERT INTO estacao_lotes (estacao_id, nome) VALUES (1, 'PARIDAD')")
    db.execute("INSERT INTO estacao_matrizes (estacao_id, brinco, lote) VALUES (1, 'A1', 'PARIDAD')")
    db.execute("INSERT INTO estacao_receptoras (estacao_id, brinco, lote) VALUES (1, 'R1', 'PARIDAD')")
    db.execute("INSERT INTO estacao_ias (matriz_id, rodada, data_ia) VALUES (1, 1, '2026-10-30')")
    dados.migrar(db)
    dados.migrar(db)      # rodar de novo não muda nada
    ia = db.execute("SELECT tipo, dg_cio FROM estacao_ias").fetchone()
    assert (ia["tipo"], ia["dg_cio"]) == ("IATF", 0)
    assert "veterinario" in [r[1] for r in db.execute("PRAGMA table_info(estacao_tes)")]
    for tabela, col in (("estacao_lotes", "nome"), ("estacao_matrizes", "lote"), ("estacao_receptoras", "lote")):
        assert db.execute(f"SELECT {col} FROM {tabela}").fetchone()[0] == "PARIDAS"
