import sqlite3

import pytest

from estacao import importador
from estacao.dados import ErroDados
from tests.estacao_util import RAIZ, planilha_minima


@pytest.fixture
def planilha(tmp_path):
    return importador.ler_planilha(planilha_minima(tmp_path / "estacao.xlsx"))


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((RAIZ / "schema.sql").read_text(encoding="utf-8"))
    yield conn
    conn.close()


def _avisos(planilha, trecho):
    return [a for a in planilha["avisos"] if trecho in a["msg"]]


def test_le_estacao_matrizes_e_ias(planilha):
    assert planilha["nome"] == "2026/2027"
    por_brinco = {m["brinco"]: m for m in planilha["matrizes"]}
    assert list(por_brinco) == ["A001", "A002", "A003", "A004", "A005", "D001"]
    a1 = por_brinco["A001"]
    assert a1["categoria"] == "MULTIPARA" and a1["lote"] == "PARIDAS"
    assert a1["data_nasc"] == "2020-09-01"
    assert a1["ias"] == {1: {"data_ia": "2026-10-30", "touro": "TOURO A",
                             "inseminador": None, "dg": "P"}}
    assert por_brinco["A002"]["ias"][2]["touro"] == "TOURO B"
    assert por_brinco["D001"]["doadora"] == 1
    assert por_brinco["D001"]["situacao"] == "Doadora (FIV)"


def test_touro_sem_data_de_ia_vira_touro_previsto(planilha):
    a4 = next(m for m in planilha["matrizes"] if m["brinco"] == "A004")
    assert a4["ias"] == {} and a4["touro_previsto"] == "TOURO B"
    a1 = next(m for m in planilha["matrizes"] if m["brinco"] == "A001")
    assert a1["touro_previsto"] is None


def test_avisa_data_em_texto_fora_da_estacao_e_brinco_repetido(planilha):
    a2 = next(m for m in planilha["matrizes"] if m["brinco"] == "A002")
    assert a2["ias"][1]["data_ia"] == "2026-10-30"
    texto = _avisos(planilha, "estava como texto")
    assert len(texto) == 1 and texto[0]["ref"] == "A002" and "30/10/2026" in texto[0]["msg"]
    fora = _avisos(planilha, "fora da estação")
    assert len(fora) == 1 and fora[0]["ref"] == "A005"
    assert len(_avisos(planilha, "Brinco repetido")) == 1
    semen = _avisos(planilha, "ausente da aba Sêmen")
    assert [a["ref"] for a in semen] == ["TOURO C"]
    assert len(_avisos(planilha, "não está na aba Receptoras")) == 1


def test_le_as_demais_abas(planilha):
    assert planilha["parametros"] == {
        "meta_rodada": 0.5, "dias_iatf": 10, "dias_dg": 30, "gestacao": 293,
        "custo_dg": 12, "desc_d0": "implante + benzoato"}
    assert planilha["lotes"] == [{"nome": "PARIDAS", "d0_r1": "2026-10-20"},
                                 {"nome": "NOVILHAS", "d0_r1": None},
                                 {"nome": "DOADORAS", "d0_r1": None}]
    assert [(s["touro"], s["estoque_inicial"], s["preco_dose"]) for s in planilha["semen"]] == [
        ("TOURO A", 5, 30), ("TOURO B", 0, 40)]
    assert [p["produto"] for p in planilha["protocolo"]] == ["IMPLANTE", "ECG 100 ML"]
    assert planilha["protocolo"][1]["dose_novilha"] == 1
    assert [(l["categoria"], l["descricao"], l["total"]) for l in planilha["lancamentos"]] == [
        ("Hormônios e implantes", "IMPLANTE", 5500), ("Sêmen", "TOURO A", 3000)]
    assert planilha["receptoras"][0]["d0_protocolo"] == "2026-12-01"
    assert len(planilha["aspiracoes"]) == 1     # sessão sem doadora é ignorada
    asp = planilha["aspiracoes"][0]
    assert (asp["sessao"], asp["doadora"], asp["embrioes"], asp["congelados"]) == ("OPU-001", "D001", 6, 2)
    assert len(planilha["tes"]) == 1            # receptora desconhecida é ignorada
    te = planilha["tes"][0]
    assert (te["receptora"], te["sessao"], te["doadora"], te["touro"], te["tipo"]) == (
        "R001", "OPU-001", "D001", "TOURO A", "Fresco")
    assert importador.contagens(planilha)["ias"] == 5


def test_gravar_cria_a_estacao_e_reimportar_substitui(db, planilha):
    eid = importador.gravar(db, planilha)
    db.commit()

    def conta(tabela):
        return db.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]

    assert db.execute("SELECT nome, ativa FROM estacoes").fetchone()["nome"] == "2026/2027"
    assert conta("estacao_matrizes") == 6 and conta("estacao_ias") == 5
    assert conta("estacao_tes") == 1 and conta("estacao_lancamentos") == 2

    assert importador.gravar(db, planilha) == eid       # mesma estação, sem duplicar
    db.commit()
    assert conta("estacoes") == 1
    assert conta("estacao_matrizes") == 6 and conta("estacao_ias") == 5
    assert conta("estacao_semen") == 2 and conta("estacao_parametros") == 6


def test_reimportar_e_recusado_se_ha_te_com_baixa_no_estoque(db, planilha):
    importador.gravar(db, planilha)
    db.execute("UPDATE estacao_tes SET embriao_movimento_id=99")
    with pytest.raises(ErroDados) as erro:
        importador.gravar(db, planilha)
    assert erro.value.status == 409
    assert "Estoque de Embriões" in erro.value.mensagem


def test_arquivo_invalido(tmp_path):
    ruim = tmp_path / "x.xlsx"
    ruim.write_bytes(b"nao e planilha")
    with pytest.raises(ErroDados):
        importador.ler_planilha(ruim)


# ── achados da revisão ──────────────────────────────────────────────

def _com_ajuste(tmp_path, ajuste):
    return importador.ler_planilha(planilha_minima(tmp_path / "ajustada.xlsx", ajuste))


def test_celula_de_data_em_coluna_numerica_nao_derruba_a_importacao(tmp_path):
    from datetime import datetime

    def ajuste(wb):
        wb["IATF"].cell(row=5, column=12, value=datetime(2026, 10, 30))      # ECC no D0
        wb["Protocolo"].cell(row=3, column=5, value=datetime(2026, 10, 30))  # preço
        wb["Lançamentos"].cell(row=3, column=7, value=datetime(2026, 10, 30))  # quantidade

    p = _com_ajuste(tmp_path, ajuste)
    assert p["matrizes"][0]["ecc_d0"] is None
    assert p["protocolo"][0]["preco_emb"] is None
    assert p["lancamentos"][0]["quantidade"] is None and p["lancamentos"][0]["total"] == 5500


def test_data_em_texto_iso_e_ano_absurdo(tmp_path):
    def ajuste(wb):
        ws = wb["IATF"]
        ws.cell(row=5, column=3, value="2012-03-15")   # nascimento em texto ISO
        ws.cell(row=6, column=3, value="15/03/0012")   # ano 12
        ws.cell(row=7, column=11, value="01/08/3026")  # parto no ano 3026

    p = _com_ajuste(tmp_path, ajuste)
    por_brinco = {m["brinco"]: m for m in p["matrizes"]}
    assert por_brinco["A001"]["data_nasc"] == "2012-03-15"
    assert por_brinco["A002"]["data_nasc"] is None
    assert por_brinco["A003"]["data_parto"] is None
    assert len(_avisos(p, "não é uma data")) == 2


def test_sessao_de_aspiracao_repetida_e_ignorada_com_aviso(tmp_path, db):
    from datetime import datetime

    def ajuste(wb):
        wb["TE Aspirações"].append(
            ["OPU-001", datetime(2026, 12, 12), "D001", None, "TOURO B", None, None, "FIVET", 9, 9, 9])

    p = _com_ajuste(tmp_path, ajuste)
    assert [a["sessao"] for a in p["aspiracoes"]] == ["OPU-001"]
    assert p["aspiracoes"][0]["embrioes"] == 6
    assert len(_avisos(p, "Sessão repetida")) == 1
    importador.gravar(db, p)            # não estoura a chave única
    assert db.execute("SELECT COUNT(*) FROM estacao_aspiracoes").fetchone()[0] == 1


def test_lancamento_sem_categoria_nao_entra_em_frete_e_outros(tmp_path):
    def ajuste(wb):
        ws = wb["Lançamentos"]
        ws.append([None, None, None, None, None, None, None, None, 8500, None])   # linha de total
        ws.append([None, "Brindes", "Geral", "BONÉS", None, None, 1, 100, 100, None])

    p = _com_ajuste(tmp_path, ajuste)
    assert [l["total"] for l in p["lancamentos"]] == [5500, 3000, 100]
    assert p["lancamentos"][2]["categoria"] == "Brindes"      # aparece como "fora das categorias"
    assert len(_avisos(p, "sem categoria")) == 1
    assert len(_avisos(p, "\"Brindes\"")) == 1


def test_te_congelado_importado_avisa_que_nao_deu_baixa_e_sexagem_vira_m_ou_f(tmp_path):
    from datetime import datetime

    def ajuste(wb):
        ws = wb["TE Transferências"]
        ws.append([datetime(2026, 12, 19), "R001", None, "144/16", None, "CIA LANDI",
                   "Congelado", "1", "Bom", None, "fêmea"])
        ws.cell(row=3, column=11, value="Macho")

    p = _com_ajuste(tmp_path, ajuste)
    assert [t["tipo"] for t in p["tes"]] == ["Fresco", "Congelado"]
    assert [t["sexagem"] for t in p["tes"]] == ["M", "F"]
    assert (p["tes"][1]["doadora"], p["tes"][1]["touro"]) == ("144/16", "CIA LANDI")
    aviso = _avisos(p, "sem baixa")
    assert len(aviso) == 1 and aviso[0]["msg"].startswith("1 TE")


def test_nome_de_lote_com_erro_de_digitacao_conhecido_e_corrigido(planilha):
    """A planilha traz "PARIDAD"; o lote certo é PARIDAS."""
    assert {m["lote"] for m in planilha["matrizes"]} == {"PARIDAS", "NOVILHAS", "DOADORAS"}
    assert planilha["lotes"][0]["nome"] == "PARIDAS"
    assert planilha["receptoras"][0]["lote"] == "PARIDAS"
    assert len(_avisos(planilha, "PARIDAD")) == 1
