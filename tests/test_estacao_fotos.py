"""Lançamento por foto: leitura, conferência contra o banco e gravação."""
import io
import json
import os

import pytest
from PIL import Image

import app as flask_app_module
from estacao import fotos
from tests.estacao_util import cliente
from tests.test_estacao_routes import _sql

TOUROS = ["CIA GALLARDO AJ", "CIA LANDI", "CIA LANDI SEXADO F", "CIA LORD DA MATA",
          "CIA LORD DA MATA SEXADO F", "CIA MASERATI AJ", "CIA MOGNO DA MATA",
          "CIA PHENOM AJ", "QLT TARZAN", "VINHATICO 3BA"]


# ── funções puras ───────────────────────────────────────────────────

@pytest.mark.parametrize("escrito", ["102-17", "10217", "102/17", " 102 17 ", "102.17"])
def test_brinco_escrito_de_varios_jeitos_e_o_mesmo(escrito):
    assert fotos.chave_brinco(escrito) == "10217"


def test_chave_do_brinco_ignora_caixa_e_ponto_final():
    assert fotos.chave_brinco("k212") == "K212"
    assert fotos.chave_brinco("N029.") == "N029"


@pytest.mark.parametrize("lido, esperado, certo", [
    ("Lord", "CIA LORD DA MATA", True),
    ("CIA LORD DA MATA", "CIA LORD DA MATA", True),
    ("Tazan", "QLT TARZAN", True),
    ("CIA MASSERATI AJ", "CIA MASERATI AJ", True),
    ("Vinhatico", "VINHATICO 3BA", True),
    ("CIA LANDI SF4M [Sexado Fêmea]", "CIA LANDI SEXADO F", True),
    ("Landi", "CIA LANDI", True),
    ("Galhado", "CIA GALLARDO AJ", False),      # parecido, mas merece conferência
    ("Phenon AJ", "CIA PHENOM AJ", False),
    ("Mata", "CIA LORD DA MATA", False),        # serve a dois touros
    ("Zebu", "ZEBU", False),                    # não está na lista: fica como escrito
])
def test_touro_da_folha_casa_com_a_lista_de_semen(lido, esperado, certo):
    assert fotos.casar_touro(lido, TOUROS) == (esperado, certo)


def test_sugere_brinco_parecido():
    catalogo = {fotos.chave_brinco(b): {"brinco": b}
                for b in ("K085", "K164", "D262", "I032", "O032", "J072", "102/17")}
    assert fotos.sugerir_brincos("K086", catalogo) == ["K085"]
    # "J" e "I" se confundem na letra de mão: vem antes das outras trocas
    assert fotos.sugerir_brincos("J032", catalogo) == ["I032", "J072", "O032"]
    assert fotos.sugerir_brincos("1021", catalogo) == ["102/17"]   # faltou um número
    assert fotos.sugerir_brincos("Z999", catalogo) == []
    assert fotos.sugerir_brincos("K0", catalogo) == []             # curto demais para sugerir


TEXTO_ESTEIO = """Esteio Gestão - Relatório Manejo
Fazenda Exemplo
Data do Manejo: 30/10/2026
Brinco Nome Brinco Eletrônico Inseminação Hormônio
01717 FPE017 982000444555666 CIA LORD DA MATA [Convencional] Fertagyl
k212 FPEK212 982000444555667 CIA LANDI SF4M [Sexado Fêmea] Fertagyl
N029. FPEN029 982000444555668 TARZAN [Convencional] Fertagyl
Total de animais manejados: 3
"""


def test_relatorio_do_esteio_e_lido_do_texto():
    folha = fotos.ler_texto_esteio(TEXTO_ESTEIO)
    assert folha["tipo"] == "iatf" and folha["data"] == "2026-10-30"
    assert folha["total_informado"] == 3
    assert [l["brinco"] for l in folha["linhas"]] == ["01717", "K212", "N029"]
    pronta = fotos.folha_da_leitura(folha, TOUROS)
    assert [l["touro"] for l in pronta["linhas"]] == [
        "CIA LORD DA MATA", "CIA LANDI SEXADO F", "QLT TARZAN"]
    assert not any(l["duvida"] for l in pronta["linhas"])


def test_texto_que_nao_e_do_esteio_nao_e_lido():
    assert fotos.ler_texto_esteio("Relatório qualquer\n01717 X 982000444555666 A [B] C") is None


def test_leitura_da_ia_vira_folha_arrumada():
    folha = fotos.folha_da_leitura({
        "tipo": "cio", "titulo": "Retorno 2026", "data": "", "total_informado": "2",
        "linhas": [
            {"brinco": "d262", "touro_lido": "Fenix", "touro": "", "data": "2026-11-20", "dg": "",
             "doadora": "", "sexo": "", "obs": "", "duvida": False},
            {"brinco": "F042", "touro_lido": "Lord", "touro": "CIA LORD DA MATA", "data": "",
             "dg": "X", "doadora": "", "sexo": "", "obs": "", "duvida": False},
            {"brinco": "B009", "touro_lido": "Galhado", "touro": "CIA GALLARDO AJ",
             "data": "31/02/2026", "dg": "", "doadora": "", "sexo": "", "obs": "", "duvida": False},
            "lixo",
        ]}, TOUROS)
    l1, l2, l3 = folha["linhas"]
    assert (l1["brinco"], l1["touro"], l1["duvida"]) == ("D262", "FENIX", True)   # fora da lista
    assert (l2["touro"], l2["dg"], l2["duvida"]) == ("CIA LORD DA MATA", "", False)
    assert l2["data"] == "2026-11-20"           # a data da primeira linha do dia vale para a de baixo
    assert l3["duvida"] is True and l3["data"] == "2026-11-20"   # data inválida não entra
    assert folha["total_informado"] == 2


# ── chamada à IA (transporte simulado: nenhuma rede) ────────────────

def _sse(texto, stop_reason="end_turn"):
    eventos = [
        ("message_start", {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": fotos.MODELO,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 1}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0,
                                 "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "text_delta", "text": texto}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta",
                           "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                           "usage": {"output_tokens": 5}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    return "".join(f"event: {nome}\ndata: {json.dumps(d)}\n\n" for nome, d in eventos).encode()


@pytest.fixture
def ia(monkeypatch):
    """Troca a rede do SDK por respostas combinadas; devolve os pedidos recebidos."""
    httpx2 = pytest.importorskip("httpx2")
    import anthropic

    pedidos, respostas = [], []

    def responder(request):
        pedidos.append(request)
        status, corpo = respostas.pop(0)
        if status == 200:
            return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=corpo)
        return httpx2.Response(status, json={"type": "error", "error": {
            "type": "invalid_request_error", "message": corpo}})

    real = anthropic.Anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: real(
        **kw, max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(responder))))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-de-teste")
    return pedidos, respostas


LEITURA = {"tipo": "iatf", "titulo": "IATF", "data": "2026-10-30", "data_opu": "", "d0": "",
           "d10": "", "total_informado": 1, "observacoes": "", "linhas": [
               {"brinco": "A1", "touro_lido": "Touro A", "touro": "TOURO A", "data": "", "dg": "",
                "doadora": "", "sexo": "", "obs": "", "duvida": False}]}
ARQUIVOS = [{"mime": "image/jpeg", "dados": b"\xff\xd8\xff\xe0foto"}]
CONTEXTO = {"touros": ["TOURO A"], "brincos": ["A1"], "receptoras": []}


def test_pedido_a_ia_tem_o_formato_esperado(ia):
    pedidos, respostas = ia
    respostas.append((200, _sse(json.dumps(LEITURA))))
    assert fotos.ler_com_ia(ARQUIVOS, CONTEXTO) == LEITURA

    pedido = pedidos[0]
    corpo = json.loads(pedido.content)
    assert pedido.url.path == "/v1/messages"
    assert "server-side-fallback-2026-07-01" in pedido.headers["anthropic-beta"]
    assert corpo["model"] == "claude-opus-5-5" and corpo["stream"] is True
    assert corpo["fallbacks"] == "default"
    assert corpo["output_config"]["effort"] == "high"
    assert corpo["output_config"]["format"]["type"] == "json_schema"
    assert corpo["output_config"]["format"]["schema"]["additionalProperties"] is False
    # parâmetros que o modelo recusa não podem ir
    assert not {"thinking", "temperature", "top_p", "tool_choice"} & set(corpo)
    imagem, texto = corpo["messages"][0]["content"]
    assert imagem["type"] == "image" and imagem["source"]["media_type"] == "image/jpeg"
    assert "TOURO A" in texto["text"] and "A1" in texto["text"]


def test_sem_modelo_reserva_a_leitura_segue_sem_ele(ia):
    pedidos, respostas = ia
    respostas.extend([(400, "fallbacks: Extra inputs are not permitted"),
                      (200, _sse(json.dumps(LEITURA)))])
    assert fotos.ler_com_ia(ARQUIVOS, CONTEXTO) == LEITURA
    segundo = json.loads(pedidos[1].content)
    assert "fallbacks" not in segundo and segundo["model"] == "claude-opus-5-5"
    assert "server-side-fallback" not in pedidos[1].headers.get("anthropic-beta", "")


def test_pdf_vai_como_documento(ia):
    pedidos, respostas = ia
    respostas.append((200, _sse(json.dumps(LEITURA))))
    fotos.ler_com_ia([{"mime": "application/pdf", "dados": b"%PDF-1.4"}], CONTEXTO)
    bloco = json.loads(pedidos[0].content)["messages"][0]["content"][0]
    assert bloco["type"] == "document" and bloco["source"]["media_type"] == "application/pdf"


@pytest.mark.parametrize("respostas_, trecho", [
    ([(200, _sse("", stop_reason="refusal"))], "não leu esta folha"),
    ([(200, _sse('{"tipo": "iatf", "lin', stop_reason="max_tokens"))], "grande demais"),
    ([(200, _sse("isto não é JSON"))], "não deu para entender"),
    ([(401, "invalid x-api-key")], "chave da IA"),
])
def test_falhas_da_ia_viram_mensagem_para_a_tela(ia, respostas_, trecho):
    ia[1].extend(respostas_)
    with pytest.raises(fotos.ErroLeitura, match=trecho):
        fotos.ler_com_ia(ARQUIVOS, CONTEXTO)


def test_sem_chave_a_leitura_avisa(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(fotos.ErroLeitura, match="ANTHROPIC_API_KEY"):
        fotos.ler_com_ia(ARQUIVOS, CONTEXTO)


# ── rotas ───────────────────────────────────────────────────────────

@pytest.fixture
def ambiente(tmp_path):
    flask_app_module.app.config["ESTACAO_FOTOS_DIR"] = str(tmp_path / "fotos")
    try:
        with cliente() as (c, db_path):
            yield c, db_path
    finally:
        flask_app_module.app.config.pop("ESTACAO_FOTOS_DIR", None)


@pytest.fixture
def client(ambiente):
    return ambiente[0]


@pytest.fixture
def db_path(ambiente):
    return ambiente[1]


@pytest.fixture
def matrizes(client):
    """Estação com as matrizes A1 a A4 e os touros TOURO A e TOURO B."""
    assert client.post("/estacao/api/estacoes", json={"nome": "2026/2027"}).status_code == 200
    ids = {}
    for brinco in ("A1", "A2", "A3", "A4"):
        r = client.post("/estacao/api/matrizes", json={
            "brinco": brinco, "categoria": "multipara", "lote": "paridas",
            "semen_principal": "touro a", "semen_reserva": "touro b"})
        ids[brinco] = r.json["id"]
    return ids


def _foto():
    saida = io.BytesIO()
    Image.new("RGB", (3000, 1500), "white").save(saida, "PNG")
    return saida.getvalue()


def _linha(brinco, touro="", **extra):
    return {"brinco": brinco, "touro_lido": touro, "touro": "", "data": "", "dg": "",
            "doadora": "", "sexo": "", "obs": "", "duvida": False, **extra}


def _leitura(tipo, linhas, **cabecalho):
    return {"tipo": tipo, "titulo": "", "data": "", "data_opu": "", "d0": "", "d10": "",
            "total_informado": 0, "observacoes": "", "linhas": linhas, **cabecalho}


def _enviar(client, monkeypatch, leitura, arquivos=None, **form):
    """Envia a folha com um leitor de mentira; devolve o id e o detalhe."""
    def leitor(arquivos_, contexto):
        if isinstance(leitura, Exception):
            raise leitura
        return leitura
    monkeypatch.setattr(fotos, "LEITOR_IA", leitor)
    dados_ = {"arquivos": arquivos or [(io.BytesIO(_foto()), "folha.png")], **form}
    r = client.post("/estacao/api/fotos", data=dados_, content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    fid = r.json["ids"][0]
    return fid, client.get(f"/estacao/api/fotos/{fid}").json


def _lancar(client, fid, folha):
    return client.post(f"/estacao/api/fotos/{fid}/lancar", json={"folha": folha})


def _ia(db_path, matriz_id, rodada=1, data="2026-10-30", dg=None, tipo="IATF", data_dg=None):
    _sql(db_path, """INSERT INTO estacao_ias (matriz_id, rodada, data_ia, touro, dg, data_dg, tipo)
                     VALUES (?,?,?,?,?,?,?)""",
         (matriz_id, rodada, data, "TOURO A", dg, data_dg, tipo))


def _ias(db_path, matriz_id):
    return {r["rodada"]: dict(r) for r in _sql(
        db_path, "SELECT * FROM estacao_ias WHERE matriz_id=? ORDER BY rodada", (matriz_id,))}


def _estados(folha):
    return [l["estado"]["codigo"] for l in folha["linhas"]]


def test_exige_login(client):
    with client.session_transaction() as sess:
        sess.clear()
    assert client.get("/estacao/api/fotos").status_code == 401
    assert client.get("/estacao/fotos").status_code == 302
    assert client.get("/estacao/api/fotos/1/arquivo/0").status_code == 302


def test_envio_recusa_o_que_nao_e_foto_nem_pdf(client, db_path, matrizes):
    def enviar(arquivos):
        return client.post("/estacao/api/fotos", data={"arquivos": arquivos},
                           content_type="multipart/form-data")
    assert enviar([]).status_code == 400
    r = enviar([(io.BytesIO(b"isto nao e imagem"), "nota.jpg")])
    assert r.status_code == 400 and "não deu para abrir" in r.json["erro"]
    assert _sql(db_path, "SELECT COUNT(*) n FROM estacao_fotos")[0]["n"] == 0


def test_iatf_so_entra_depois_de_confirmar(client, db_path, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, _leitura("iatf", [
        _linha("a1", "Touro A"), _linha("A-2", "touro b"), _linha("A3", "Touro A"),
        _linha("A9", "Touro A"), _linha("A1", "Touro A"),
    ], data="2026-10-30", total_informado=6))
    assert det["foto"]["status"] == "conferir"
    folha = det["folha"]
    assert _estados(folha) == ["nova", "nova", "nova", "erro", "erro"]
    assert folha["linhas"][1]["estado"]["brinco_cadastro"] == "A2"
    assert "não encontrado" in folha["linhas"][3]["estado"]["msg"]
    assert "Repetida" in folha["linhas"][4]["estado"]["msg"]
    assert any("declara 6" in a for a in folha["avisos"])
    assert folha["resumo"]["a_lancar"] == 3
    # até aqui nada foi gravado na estação
    assert _sql(db_path, "SELECT COUNT(*) n FROM estacao_ias")[0]["n"] == 0

    r = _lancar(client, fid, folha)
    assert r.status_code == 200 and r.json["resumo"] == {"ias": 3, "linhas": 3}
    ia = _ias(db_path, matrizes["A2"])[1]
    assert (ia["data_ia"], ia["touro"], ia["tipo"], ia["inseminador"]) == (
        "2026-10-30", "TOURO B", "IATF", "Melriques")

    det = client.get(f"/estacao/api/fotos/{fid}").json
    assert det["foto"]["status"] == "lancada" and det["foto"]["resumo"]["ias"] == 3
    assert _lancar(client, fid, folha).status_code == 409        # não lança duas vezes
    assert client.delete(f"/estacao/api/fotos/{fid}").status_code == 409
    lista = client.get("/estacao/api/fotos").json
    assert [f["id"] for f in lista["lancadas"]] == [fid] and lista["abertas"] == []


def test_mesma_folha_enviada_de_novo_aparece_como_ja_lancada(client, db_path, matrizes, monkeypatch):
    leitura = _leitura("iatf", [_linha("A1", "Touro A"), _linha("A2", "Touro A")], data="2026-10-30")
    fid, det = _enviar(client, monkeypatch, leitura)
    assert _lancar(client, fid, det["folha"]).status_code == 200
    _sql(db_path, "UPDATE estacao_ias SET touro='TOURO B' WHERE matriz_id=?", (matrizes["A2"],))

    fid2, det2 = _enviar(client, monkeypatch, leitura)
    assert _estados(det2["folha"]) == ["igual", "difere"]
    assert "TOURO B → TOURO A" in det2["folha"]["linhas"][1]["estado"]["msg"]
    assert det2["folha"]["linhas"][0]["incluir"] is False
    assert _lancar(client, fid2, det2["folha"]).json["resumo"] == {"ias_corrigidas": 1, "linhas": 1}
    assert _ias(db_path, matrizes["A2"])[1]["touro"] == "TOURO A"


def test_linha_desmarcada_fica_de_fora(client, db_path, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, _leitura(
        "iatf", [_linha("A1", "Touro A"), _linha("A2", "Touro A")], data="2026-10-30"))
    folha = det["folha"]
    folha["linhas"][0]["fora"] = True
    conferida = client.post(f"/estacao/api/fotos/{fid}/conferir", json={"folha": folha}).json["folha"]
    assert [l["incluir"] for l in conferida["linhas"]] == [False, True]
    assert _lancar(client, fid, folha).json["resumo"]["ias"] == 1
    assert _ias(db_path, matrizes["A1"]) == {}


def test_cio_de_retorno_esvazia_a_rodada_anterior(client, db_path, matrizes, monkeypatch):
    _ia(db_path, matrizes["A1"])
    _ia(db_path, matrizes["A2"])
    _ia(db_path, matrizes["A4"], dg="P", data_dg="2026-11-29")
    fid, det = _enviar(client, monkeypatch, _leitura("cio", [
        _linha("A1", "Touro B", data="2026-11-20"),
        _linha("A2", "Touro B", data="2026-12-20"),
        _linha("A3", "Touro B"),                    # sem data própria: herda a de cima
        _linha("A4", "Touro B", data="2026-12-21"),
    ]))
    folha = det["folha"]
    assert _estados(folha) == ["nova", "nova", "nova", "erro"]
    assert "R1 fica Vazia" in folha["linhas"][0]["estado"]["msg"]
    assert folha["linhas"][0]["estado"]["avisos"] == []
    assert any("51 dias" in a for a in folha["linhas"][1]["estado"]["avisos"])
    assert folha["linhas"][2]["data"] == "2026-12-20"
    assert any("primeira IA" in a for a in folha["linhas"][2]["estado"]["avisos"])
    assert "prenha" in folha["linhas"][3]["estado"]["msg"]

    assert _lancar(client, fid, folha).json["resumo"] == {"ias": 3, "vazias": 2, "linhas": 3}
    ias = _ias(db_path, matrizes["A1"])
    assert (ias[1]["dg"], ias[1]["data_dg"], ias[1]["dg_cio"]) == ("V", "2026-11-20", 1)
    assert (ias[2]["data_ia"], ias[2]["tipo"], ias[2]["touro"]) == ("2026-11-20", "Cio", "TOURO B")
    assert _ias(db_path, matrizes["A3"])[1]["tipo"] == "Cio"
    assert _ias(db_path, matrizes["A4"])[1]["dg"] == "P"


def test_ano_digitado_errado_na_ia_e_corrigido_em_vez_de_abrir_outra_rodada(
        client, db_path, matrizes, monkeypatch):
    _ia(db_path, matrizes["A1"])
    _ia(db_path, matrizes["A1"], rodada=2, data="2023-11-22")     # era 2026
    fid, det = _enviar(client, monkeypatch, _leitura(
        "cio", [_linha("A1", "Touro A", data="2026-11-22")]))
    estado = det["folha"]["linhas"][0]["estado"]
    assert estado["codigo"] == "difere" and "22/11/2023 para 22/11/2026" in estado["msg"]
    assert _lancar(client, fid, det["folha"]).status_code == 200
    ias = _ias(db_path, matrizes["A1"])
    assert sorted(ias) == [1, 2] and ias[2]["data_ia"] == "2026-11-22" and ias[1]["dg"] == "V"


def test_folha_com_data_anterior_as_ias_da_vaca_e_erro(client, db_path, matrizes, monkeypatch):
    _ia(db_path, matrizes["A1"], data="2026-10-31")
    _ia(db_path, matrizes["A1"], rodada=2, data="2026-11-22")
    _, det = _enviar(client, monkeypatch, _leitura(
        "iatf", [_linha("A1", "Touro A")], data="2026-10-30"))
    estado = det["folha"]["linhas"][0]["estado"]
    assert estado["codigo"] == "erro"
    assert "R1 em 31/10, R2 em 22/11" in estado["msg"]


def test_cio_ja_lancado_como_iatf_muda_so_o_tipo(client, db_path, matrizes, monkeypatch):
    _ia(db_path, matrizes["A1"])
    _ia(db_path, matrizes["A1"], rodada=2, data="2026-11-20")
    fid, det = _enviar(client, monkeypatch, _leitura(
        "cio", [_linha("A1", "Touro A", data="2026-11-20")]))
    estado = det["folha"]["linhas"][0]["estado"]
    assert estado["codigo"] == "difere" and "cio de retorno" in estado["msg"]
    assert _lancar(client, fid, det["folha"]).status_code == 200
    ias = _ias(db_path, matrizes["A1"])
    assert (ias[1]["dg"], ias[1]["dg_cio"], ias[2]["tipo"]) == ("V", 1, "Cio")


def test_protocolo_vazia_no_d0_e_iatf_no_d10(client, db_path, matrizes, monkeypatch):
    _ia(db_path, matrizes["A1"])
    # como veio da planilha: R1 vazia e a R2 anotada na data do D0
    _ia(db_path, matrizes["A2"], dg="V", data_dg="2026-11-29")
    _ia(db_path, matrizes["A2"], rodada=2, data="2026-11-30")
    fid, det = _enviar(client, monkeypatch, _leitura("protocolo", [
        _linha("A1", "Touro B"), _linha("A2", "Touro A"), _linha("A3", "Touro A"),
    ], d0="2026-11-30"))
    folha = det["folha"]
    assert any("10/12/2026" in a for a in folha["avisos"])      # D10 = D0 + 10 dias
    assert _estados(folha) == ["nova", "difere", "nova"]
    assert "D0" in folha["linhas"][1]["estado"]["msg"]

    assert _lancar(client, fid, folha).json["resumo"] == {
        "ias": 2, "vazias": 1, "ias_corrigidas": 1, "linhas": 3}
    a1 = _ias(db_path, matrizes["A1"])
    assert (a1[1]["dg"], a1[1]["data_dg"], a1[1]["dg_cio"]) == ("V", "2026-11-30", 0)
    assert (a1[2]["data_ia"], a1[2]["tipo"], a1[2]["touro"]) == ("2026-12-10", "IATF", "TOURO B")
    a2 = _ias(db_path, matrizes["A2"])
    assert (a2[1]["data_dg"], a2[2]["data_ia"]) == ("2026-11-29", "2026-12-10")
    assert _ias(db_path, matrizes["A3"])[1]["data_ia"] == "2026-12-10"


def test_dg_vai_para_a_ultima_ia(client, db_path, matrizes, monkeypatch):
    _ia(db_path, matrizes["A1"])
    _ia(db_path, matrizes["A3"], dg="P", data_dg="2026-11-29")
    _ia(db_path, matrizes["A4"])
    fid, det = _enviar(client, monkeypatch, _leitura("dg", [
        _linha("A1", dg="P"), _linha("A2", dg="V"), _linha("A3", dg="P"), _linha("A4"),
    ], data="2026-11-30"))
    assert _estados(det["folha"]) == ["nova", "erro", "igual", "erro"]
    assert _lancar(client, fid, det["folha"]).json["resumo"] == {"dgs": 1, "linhas": 1}
    ia = _ias(db_path, matrizes["A1"])[1]
    assert (ia["dg"], ia["data_dg"]) == ("P", "2026-11-30")


def test_dg_nao_cai_na_ia_que_ainda_nao_tem_idade(client, db_path, matrizes, monkeypatch):
    # A1: IATF em 30/10 e cio de retorno em 20/11; A2: só uma IA de 20/11
    _ia(db_path, matrizes["A1"], dg="V", data_dg="2026-11-20")
    _ia(db_path, matrizes["A1"], rodada=2, data="2026-11-20", tipo="Cio")
    _ia(db_path, matrizes["A2"], data="2026-11-20")
    fid, det = _enviar(client, monkeypatch, _leitura(
        "dg", [_linha("A1", dg="P"), _linha("A2", dg="V")], data="2026-11-30"))
    a1, a2 = (l["estado"] for l in det["folha"]["linhas"])
    # o DG de 30/11 é o da IATF de 30/10, não o do cio de dez dias antes
    assert a1["codigo"] == "difere" and a1["rodada"] == 1
    assert any("R2 em 20/11" in a for a in a1["avisos"])
    assert a2["codigo"] == "erro" and "menos de 21 dias" in a2["msg"]
    assert _lancar(client, fid, det["folha"]).status_code == 200
    ias = _ias(db_path, matrizes["A1"])
    assert (ias[1]["dg"], ias[2]["dg"]) == ("P", None)


def test_erro_no_lancamento_desfaz_tudo_e_a_folha_continua_aberta(
        client, db_path, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, _leitura(
        "iatf", [_linha("A1", "Touro A"), _linha("A2", "Touro A")], data="2026-10-30"))

    def gravar_e_falhar(db, estacao, folha, usuario_id=None):
        db.execute("INSERT INTO estacao_ias (matriz_id, rodada, data_ia) VALUES (?,1,'2026-10-30')",
                   (matrizes["A1"],))
        raise fotos.ErroDados("falhou no meio")
    monkeypatch.setattr(fotos, "lancar", gravar_e_falhar)
    r = _lancar(client, fid, det["folha"])
    assert r.status_code == 400 and r.json["erro"] == "falhou no meio"
    assert _sql(db_path, "SELECT COUNT(*) n FROM estacao_ias")[0]["n"] == 0
    assert client.get(f"/estacao/api/fotos/{fid}").json["foto"]["status"] == "conferir"


def test_te_cadastra_receptora_e_aspiracao(client, db_path, matrizes, monkeypatch):
    leitura = _leitura("te", [
        _linha("R100", "Touro A", doadora="a4", dg="P", sexo="F"),
        _linha("R101", "touro b", doadora="A4", dg="V"),
        _linha("R102", "Touro A", doadora="A4"),
    ], data="2026-11-13", data_opu="2026-11-05")
    fid, det = _enviar(client, monkeypatch, leitura)
    folha = det["folha"]
    assert _estados(folha) == ["nova", "nova", "nova"]
    assert any("receptora nova" in a for a in folha["linhas"][0]["estado"]["avisos"])
    assert _sql(db_path, "SELECT COUNT(*) n FROM estacao_receptoras")[0]["n"] == 0

    assert _lancar(client, fid, folha).json["resumo"] == {
        "receptoras_novas": 3, "tes": 3, "linhas": 3}
    sessoes = _sql(db_path, "SELECT * FROM estacao_aspiracoes")
    assert len(sessoes) == 1
    assert (sessoes[0]["doadora"], sessoes[0]["data"], sessoes[0]["touro1"], sessoes[0]["touro2"]) == (
        "A4", "2026-11-05", "TOURO A", "TOURO B")
    tes = {r["brinco"]: dict(r) for r in _sql(db_path, """
        SELECT t.*, r.brinco FROM estacao_tes t JOIN estacao_receptoras r ON r.id=t.receptora_id""")}
    assert (tes["R100"]["tipo"], tes["R100"]["doadora"], tes["R100"]["touro"], tes["R100"]["dg"],
            tes["R100"]["sexagem"], tes["R100"]["veterinario"]) == (
        "Fresco", "A4", "TOURO A", "P", "F", "Thiago Bicardi")
    assert (tes["R101"]["touro"], tes["R101"]["dg"]) == ("TOURO B", "V")
    assert tes["R102"]["dg"] is None

    # o relatório volta depois com o diagnóstico da que estava sem resultado
    leitura["linhas"][2]["dg"] = "P"
    leitura["linhas"][2]["sexo"] = "M"
    fid2, det2 = _enviar(client, monkeypatch, leitura)
    assert _estados(det2["folha"]) == ["igual", "igual", "difere"]
    assert _lancar(client, fid2, det2["folha"]).json["resumo"] == {"tes_corrigidas": 1, "linhas": 1}
    te = _sql(db_path, """SELECT t.dg, t.sexagem FROM estacao_tes t
                          JOIN estacao_receptoras r ON r.id=t.receptora_id WHERE r.brinco='R102'""")[0]
    assert (te["dg"], te["sexagem"]) == ("P", "M")
    assert _sql(db_path, "SELECT COUNT(*) n FROM estacao_tes")[0]["n"] == 3


def test_te_aproveita_a_aspiracao_planejada(client, db_path, matrizes, monkeypatch):
    # sessão planejada (sem data) da doadora A4, com outro touro previsto
    r = client.post("/estacao/api/aspiracoes", json={"doadora": "A4", "touro1": "Touro B"})
    assert r.status_code == 200, r.json
    fid, det = _enviar(client, monkeypatch, _leitura("te", [
        _linha("R100", "Touro A", doadora="A4"), _linha("R101", "Touro A", doadora="A3"),
    ], data="2026-11-13", data_opu="2026-11-05"))
    avisos = " ".join(det["folha"]["avisos"])
    assert "A4 (OPU-001)" in avisos and "serão criadas para as doadoras: A3" in avisos
    assert _lancar(client, fid, det["folha"]).status_code == 200
    sessoes = {r["doadora"]: dict(r) for r in _sql(db_path, "SELECT * FROM estacao_aspiracoes")}
    assert len(sessoes) == 2
    # a planejada vira a feita: data da OPU e o touro que foi usado de verdade
    assert (sessoes["A4"]["sessao"], sessoes["A4"]["data"], sessoes["A4"]["touro1"],
            sessoes["A4"]["touro2"]) == ("OPU-001", "2026-11-05", "TOURO A", None)
    assert sessoes["A3"]["touro1"] == "TOURO A"


def test_te_sem_data_da_opu_nao_lanca(client, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, _leitura(
        "te", [_linha("R100", "Touro A", doadora="A4")], data="2026-11-13"))
    assert "OPU" in det["folha"]["linhas"][0]["estado"]["msg"]
    r = _lancar(client, fid, det["folha"])
    assert r.status_code == 400 and "Nenhuma linha" in r.json["erro"]


def test_cabecalho_invalido_impede_o_lancamento(client, db_path, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, _leitura("iatf", [_linha("A1", "Touro A")]))
    assert any("data da IATF" in e for e in det["folha"]["erros"])
    assert det["folha"]["resumo"]["a_lancar"] == 0
    assert _lancar(client, fid, det["folha"]).status_code == 400
    assert _sql(db_path, "SELECT COUNT(*) n FROM estacao_ias")[0]["n"] == 0


def test_leitura_que_falha_pode_ser_digitada_a_mao(client, db_path, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, fotos.ErroLeitura("A IA não leu esta folha."))
    assert det["foto"]["status"] == "erro" and "não leu" in det["foto"]["erro"]
    assert det["folha"]["linhas"] == []

    folha = {"tipo": "dg", "data": "2026-11-30", "linhas": [{"brinco": "a1", "dg": "p"}]}
    _ia(db_path, matrizes["A1"])
    conferida = client.post(f"/estacao/api/fotos/{fid}/conferir", json={"folha": folha}).json["folha"]
    assert _estados(conferida) == ["nova"]
    assert client.get(f"/estacao/api/fotos/{fid}").json["foto"]["status"] == "conferir"
    assert _lancar(client, fid, folha).status_code == 200
    assert _ias(db_path, matrizes["A1"])[1]["dg"] == "P"


def test_folha_sem_linhas_vira_erro_de_leitura(client, matrizes, monkeypatch):
    _, det = _enviar(client, monkeypatch, _leitura("iatf", [], data="2026-10-30"))
    assert det["foto"]["status"] == "erro" and "nenhuma linha" in det["foto"]["erro"]


def test_ler_de_novo_refaz_a_leitura(client, matrizes, monkeypatch):
    fid, det = _enviar(client, monkeypatch, fotos.ErroLeitura("Sem conexão."))
    assert det["foto"]["status"] == "erro"
    monkeypatch.setattr(fotos, "LEITOR_IA", lambda a, c: _leitura(
        "iatf", [_linha("A1", "Touro A")], data="2026-10-30"))
    assert client.post(f"/estacao/api/fotos/{fid}/reler").status_code == 200
    det = client.get(f"/estacao/api/fotos/{fid}").json
    assert det["foto"]["status"] == "conferir" and _estados(det["folha"]) == ["nova"]


def test_fotos_separadas_ou_paginas_da_mesma_folha(client, matrizes, monkeypatch):
    vistos = []

    def leitor(arquivos, contexto):
        vistos.append(len(arquivos))
        return _leitura("iatf", [_linha("A1", "Touro A")], data="2026-10-30")
    monkeypatch.setattr(fotos, "LEITOR_IA", leitor)

    def enviar(**form):
        return client.post("/estacao/api/fotos", content_type="multipart/form-data", data={
            "arquivos": [(io.BytesIO(_foto()), "1.png"), (io.BytesIO(_foto()), "2.png")], **form})
    assert len(enviar().json["ids"]) == 2
    assert len(enviar(mesma_folha="1").json["ids"]) == 1
    assert vistos == [1, 1, 2]


def test_foto_e_reduzida_servida_e_apagada_ao_descartar(client, matrizes, monkeypatch, tmp_path):
    fid, det = _enviar(client, monkeypatch, _leitura(
        "iatf", [_linha("A1", "Touro A")], data="2026-10-30"))
    r = client.get(f"/estacao/api/fotos/{fid}/arquivo/0")
    assert r.status_code == 200 and r.mimetype == "image/jpeg"
    assert max(Image.open(io.BytesIO(r.data)).size) == 2400
    assert client.get(f"/estacao/api/fotos/{fid}/arquivo/5").status_code == 404
    pasta = tmp_path / "fotos"
    assert len(os.listdir(pasta)) == 1
    assert client.delete(f"/estacao/api/fotos/{fid}").status_code == 200
    assert os.listdir(pasta) == []
    assert client.get(f"/estacao/api/fotos/{fid}").status_code == 404


def test_pdf_do_esteio_dispensa_a_ia(client, db_path, matrizes, monkeypatch):
    def leitor(arquivos, contexto):
        raise AssertionError("PDF do Esteio não deve ir para a IA")
    monkeypatch.setattr(fotos, "LEITOR_IA", leitor)
    monkeypatch.setattr(fotos, "ler_pdf_esteio", lambda conteudo: fotos.ler_texto_esteio(
        TEXTO_ESTEIO.replace("01717", "A1").replace("k212", "A2").replace("N029.", "A3")))
    r = client.post("/estacao/api/fotos", content_type="multipart/form-data",
                    data={"arquivos": [(io.BytesIO(b"%PDF-1.4 relatorio"), "esteio.pdf")]})
    det = client.get(f"/estacao/api/fotos/{r.json['ids'][0]}").json
    assert det["foto"]["arquivos"][0]["pdf"] is True
    assert det["folha"]["tipo"] == "iatf" and _estados(det["folha"]) == ["nova", "nova", "nova"]
    # touros do relatório que não estão na lista de sêmen entram com aviso
    assert any("fora da lista" in a for a in det["folha"]["linhas"][0]["estado"]["avisos"])
