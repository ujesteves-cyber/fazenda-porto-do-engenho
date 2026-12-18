from datetime import date

import pytest

from estacao import calculo

HOJE = date(2026, 12, 17)

PROTOCOLO = [
    {"produto": "IMPLANTE", "conteudo": 1, "preco_emb": 50, "dose_vaca": 1, "dose_novilha": 1, "dose_receptora": 1, "usos": 1},
    {"produto": "BENZOATO", "conteudo": 100, "preco_emb": 27, "dose_vaca": 2, "dose_novilha": 2, "dose_receptora": 2, "usos": 1},
    {"produto": "CRONIBEN", "conteudo": 100, "preco_emb": 120, "dose_vaca": 2, "dose_novilha": 2, "dose_receptora": 4, "usos": 1},
    {"produto": "OVULACAO", "conteudo": 100, "preco_emb": 32, "dose_vaca": 2, "dose_novilha": 2, "dose_receptora": 2, "usos": 1},
    {"produto": "ECEGON", "conteudo": 100, "preco_emb": 448, "dose_vaca": 1.5, "dose_novilha": 1, "dose_receptora": 1.5, "usos": 1},
    {"produto": "FERTAGYL", "conteudo": 50, "preco_emb": 295, "dose_vaca": 1, "dose_novilha": 1, "dose_receptora": 0, "usos": 1},
]


def ia(data, touro="TOURO A", dg=None, inseminador=None):
    return {"data_ia": data, "touro": touro, "dg": dg, "inseminador": inseminador}


def matriz(brinco, ias=None, **kw):
    base = {"id": hash(brinco) % 10000, "brinco": brinco, "categoria": "MULTIPARA",
            "lote": "PARIDAS", "situacao": "Apta", "semen_principal": "TOURO A",
            "ias": ias or {}}
    base.update(kw)
    return base


def estacao(matrizes, **kw):
    est = {
        "estacao": {"id": 1, "nome": "2026/2027"}, "params": {},
        "lotes": [{"id": 1, "nome": "PARIDAS", "d0_r1": None}],
        "matrizes": matrizes, "protocolo": PROTOCOLO,
        "semen": [{"id": 1, "touro": "TOURO A", "estoque_inicial": 0, "preco_dose": 30},
                  {"id": 2, "touro": "TOURO B", "estoque_inicial": 10, "preco_dose": None}],
        "lancamentos": [], "receptoras": [], "aspiracoes": [], "tes": [],
        "estoque_embrioes": 0,
    }
    est.update(kw)
    return est


@pytest.mark.parametrize("dgs,tem,final,perda,esperado", [
    ({}, {}, None, False, "Não inseminada"),
    ({}, {1: True}, None, False, "Aguardando DG R1"),
    ({1: "P"}, {1: True}, None, False, "Prenhez R1"),
    ({1: "V"}, {1: True}, None, False, "Vazia R1"),
    ({1: "V"}, {1: True, 2: True}, None, False, "Aguardando DG R2"),
    ({1: "V", 2: "P"}, {1: True, 2: True}, None, False, "Prenhez R2"),
    ({1: "V", 2: "V"}, {1: True, 2: True}, None, False, "Vazia R2"),
    ({1: "V", 2: "V", 3: "P"}, {1: True, 2: True, 3: True}, None, False, "Prenhez R3"),
    ({1: "V", 2: "V", 3: "V"}, {1: True, 2: True, 3: True}, None, False, "Vazia R3"),
    ({1: "V", 2: "V", 3: "V"}, {1: True, 2: True, 3: True}, "P", False, "Prenhez repasse"),
    ({1: "V"}, {1: True}, "V", False, "Vazia final"),
    ({1: "P"}, {1: True}, None, True, "Perda gestacional"),
    ({1: "P"}, {1: True}, "V", False, "Perda gestacional"),
    ({1: "P"}, {1: True}, "P", True, "Prenhez repasse"),
])
def test_resultado_segue_a_cascata_da_planilha(dgs, tem, final, perda, esperado):
    assert calculo.resultado_matriz("Apta", dgs, tem, final, perda) == esperado


def test_situacao_diferente_de_apta_vira_o_resultado():
    assert calculo.resultado_matriz("Doadora (FIV)", {1: "P"}, {1: True}, None, False) == "Doadora (FIV)"


def test_custo_do_protocolo_por_animal():
    prot = calculo.custo_protocolo(PROTOCOLO)
    assert prot["vaca"] == pytest.approx(66.20)
    assert prot["novilha"] == pytest.approx(63.96)
    assert prot["receptora"] == pytest.approx(62.70)
    assert prot["sem_preco"] == 0


def test_implante_reaproveitado_divide_o_custo():
    itens = [dict(PROTOCOLO[0], usos=2)]
    assert calculo.custo_protocolo(itens)["vaca"] == pytest.approx(25)


def test_matriz_prenhe_na_r2_tem_parto_custo_e_touro():
    m = matriz("A1", {1: ia("2026-10-30", dg="V"), 2: ia("2026-11-30", "TOURO B", dg="P")},
               data_nasc="2020-09-15", data_parto="2026-09-01")
    est = estacao([m], params={"custo_dg": "10"})
    av = calculo.avaliar(est, HOJE)["pares"][0][1]
    assert av["resultado"] == "Prenhez R2"
    assert av["touro_prenhez"] == "TOURO B"
    assert av["concepcao"] == "2026-11-30"
    assert av["parto_previsto"] == "2027-09-19"   # 30/11/2026 + 293 dias
    assert av["n_ias"] == 2 and av["n_dgs"] == 2
    assert av["dpp"] == 49                       # IA 30/10 − 10 dias − parto 01/09
    assert av["idade_meses"] == 73
    assert av["custo_protocolo"] == pytest.approx(132.40)
    # 2 protocolos + 2 DGs + 1 dose de TOURO A (TOURO B está sem preço)
    assert av["custo"] == pytest.approx(132.40 + 20 + 30)
    assert av["alerta"] is None


def test_novilha_usa_o_protocolo_de_novilha():
    m = matriz("N1", {1: ia("2026-12-04")}, categoria="NOVILHA DESAFIO")
    av = calculo.avaliar(estacao([m]), HOJE)["pares"][0][1]
    assert av["custo_protocolo"] == pytest.approx(63.96)


def test_alertas():
    atrasada = matriz("A1", {1: ia("2026-10-30")})
    em_dia = matriz("A2", {1: ia("2026-12-04")})
    sem_touro = matriz("A3", {1: ia("2026-12-04", touro=None)})
    dpp = matriz("A4", {1: ia("2026-12-04", dg="P")}, data_parto="2026-11-10")
    avs = [av for _, av in calculo.avaliar(estacao([atrasada, em_dia, sem_touro, dpp]), HOJE)["pares"]]
    assert [av["alerta"] for av in avs] == ["DG atrasado", None, "IA sem touro", "DPP baixo"]


def test_resumo_taxas_e_prenhez_acumulada():
    matrizes = [
        matriz("A1", {1: ia("2026-10-30", dg="P", inseminador="João")}),
        matriz("A2", {1: ia("2026-10-30", dg="P", inseminador="João")}),
        matriz("A3", {1: ia("2026-10-30", dg="V", inseminador="João"), 2: ia("2026-11-30")}),
        matriz("A4", {1: ia("2026-12-04")}),
        matriz("A5"),
        matriz("D1", situacao="Doadora (FIV)", doadora=1),
    ]
    r = calculo.resumo(estacao(matrizes), HOJE)
    k = r["kpis"]
    assert k["matrizes"] == 6 and k["aptas"] == 5
    assert k["inseminadas_r1"] == 4
    assert k["taxa_r1"] == pytest.approx(2 / 3)       # sem DG fica fora da taxa
    assert k["taxa_r2"] is None
    assert k["acumulada"] == pytest.approx(2 / 5)     # prenhes / aptas
    assert k["total_ias"] == 5
    assert k["servicos_por_concepcao"] == pytest.approx(2.5)
    assert k["aguardando_dg"] == 2
    assert k["nao_inseminadas"] == 1
    situacao = {l["nome"]: l["matrizes"] for l in r["situacao"]}
    assert situacao["Prenhez R1"] == 2 and situacao["Aguardando DG"] == 2
    assert sum(situacao.values()) == k["aptas"]
    assert r["acumulada"][-1]["matrizes"] == 2
    joao = r["por_inseminador"][0]
    assert (joao["nome"], joao["ias"], joao["prenhes"]) == ("João", 3, 2)
    assert r["partos"] == [{"mes": "2027-08", "iatf": 2, "repasse": 0, "te": 0,
                            "total": 2, "acumulado": 2, "pct": 1.0}]


def test_semen_saldo_compra_e_custo_por_prenhez():
    matrizes = [
        matriz("A1", {1: ia("2026-10-30", dg="P")}),
        matriz("A2", {1: ia("2026-10-30", dg="V")}),
        matriz("A3"),                                    # ainda vai usar TOURO A na R1
        matriz("A4", touro_previsto="TOURO B"),
    ]
    lanc = [{"categoria": "Sêmen", "descricao": "touro a", "quantidade": 2, "total": 60}]
    ctx = calculo.avaliar(estacao(matrizes, lancamentos=lanc), HOJE)
    a, b = ctx["semen"][0], ctx["semen"][1]
    assert (a["compradas"], a["usadas_iatf"], a["saldo"]) == (2, 2, 0)
    assert a["previsto"] == 1 and a["comprar"] == 1 and a["alertas"] == ["Comprar"]
    assert a["custo_usado"] == 60 and a["custo_prenhez"] == 60
    assert a["taxa_iatf"] == 0.5
    assert (b["saldo"], b["previsto"], b["comprar"], b["alertas"]) == (10, 1, 0, [])


def test_touro_usado_sem_cadastro_aparece_na_tabela():
    ctx = calculo.avaliar(estacao([matriz("A1", {1: ia("2026-10-30", "TOURO Z")})]), HOJE)
    z = ctx["semen"][-1]
    assert z["touro"] == "TOURO Z" and z["sem_cadastro"] and z["saldo"] == -1
    assert z["alertas"] == ["Saldo negativo", "Sem preço"]


def test_custos_previsto_apropriado_lancado():
    matrizes = [
        matriz("A1", {1: ia("2026-10-30", dg="P")}),
        matriz("A2", {1: ia("2026-10-30", dg="V"), 2: ia("2026-11-30")}),
    ]
    lanc = [{"categoria": "Hormônios e implantes", "total": 500},
            {"categoria": "Frete e outros", "total": 80}]
    est = estacao(matrizes, lancamentos=lanc, params={"custo_dg": "10", "custo_mao_obra_ia": "5"})
    c = calculo.resumo(est, HOJE)["custos"]
    cat = {l["categoria"]: l for l in c["categorias"]}
    assert cat["Hormônios e implantes"]["apropriado"] == pytest.approx(3 * 66.2)
    assert cat["Hormônios e implantes"]["previsto"] == pytest.approx(2 * 66.2 * 1.75)
    assert cat["Hormônios e implantes"]["lancado"] == 500
    assert cat["Sêmen"]["apropriado"] == 90
    assert cat["Ultrassom (DG)"]["apropriado"] == 20
    assert cat["Mão de obra e veterinário"]["apropriado"] == 15
    assert cat["Frete e outros"]["apropriado"] == 80          # igual ao lançado
    total = 3 * 66.2 + 90 + 20 + 15 + 80
    assert c["total"]["apropriado"] == pytest.approx(total)
    assert c["total"]["lancado"] == 580
    ind = c["indicadores"]
    assert ind["prenhezes"] == 1
    assert ind["custo_prenhez_apropriado"] == pytest.approx(total)
    assert ind["custo_por_ia"] == pytest.approx((total - 80) / 3)
    assert ind["custo_semen_por_ia"] == 30


def test_te_status_parto_e_custo_da_receptora():
    p = calculo.params_completos({"custo_inovulacao": "100"})
    prot = calculo.custo_protocolo(PROTOCOLO)
    prenhe = calculo.avaliar_te({"data_te": "2026-11-20", "dg": "P"}, p, prot, HOJE)
    assert prenhe["status"] == "Prenha"
    assert prenhe["concepcao"] == "2026-11-13"
    assert prenhe["parto_previsto"] == "2027-09-02"
    assert prenhe["custo_receptora"] == pytest.approx(162.70)
    assert calculo.avaliar_te({"data_te": "2026-11-20"}, p, prot, HOJE)["status"] == "DG atrasado"
    aguardando = calculo.avaliar_te({"data_te": "2026-12-10"}, p, prot, HOJE)
    assert aguardando["status"] == "Aguardando DG" and aguardando["dg_previsto"] == "2027-01-02"
    assert calculo.avaliar_te({"data_te": "2026-11-20", "dg": "P", "perda": 1}, p, prot, HOJE)["status"] == "Perda"


def test_te_entra_no_resumo_e_no_sêmen():
    est = estacao(
        [matriz("D1", situacao="Doadora (FIV)", doadora=1)],
        receptoras=[{"id": 7, "brinco": "R1", "situacao": "Apta", "d0_protocolo": None}],
        aspiracoes=[{"id": 3, "sessao": "OPU-001", "data": "2026-11-13", "doadora": "D1",
                     "touro1": "TOURO A", "touro2": None, "touro3": None,
                     "oocitos_viaveis": 12, "embrioes": 6, "congelados": 4}],
        tes=[{"id": 1, "data_te": "2026-11-20", "receptora_id": 7, "tipo": "Fresco",
              "aspiracao_id": 3, "doadora": "D1", "touro": "TOURO A", "dg": "P"},
             {"id": 2, "data_te": "2026-11-20", "receptora_id": 7, "tipo": "Fresco",
              "aspiracao_id": 3, "doadora": "D1", "touro": "TOURO A", "dg": "V"}],
        params={"custo_opu": "200", "custo_fiv_embriao": "50"},
    )
    r = calculo.resumo(est, HOJE)
    assert r["kpis"]["taxa_te"] == 0.5 and r["kpis"]["prenhes_te"] == 1
    assert r["kpis"]["aspiracoes"] == 1 and r["kpis"]["embrioes"] == 6
    doadora = r["te_doadoras"][0]
    assert (doadora["aspiracoes"], doadora["embrioes"], doadora["transferidos"],
            doadora["prenhezes"], doadora["congelados"]) == (1, 6, 2, 1, 4)
    touro_a = r["semen"][0]
    assert touro_a["usadas_fiv"] == 1 and touro_a["prenhezes_te"] == 1
    ind = r["custos"]["indicadores"]
    # sêmen FIV 30 + OPU 200 + 6 embriões × 50 + 2 receptoras × 62,70
    assert ind["custo_te"] == pytest.approx(30 + 200 + 300 + 2 * 62.70)
    assert ind["custo_prenhez_te"] == pytest.approx(ind["custo_te"])
    ctx = calculo.avaliar(est, HOJE)
    asp = calculo.avaliar_aspiracoes(est, ctx["p"], ctx["prot"], ctx["precos"], ctx["tes_av"])[0]
    assert asp["transferidos_fresco"] == 2 and asp["sobra"] == 0
    assert asp["taxa_embrioes"] == 0.5 and asp["custo_sessao"] == pytest.approx(530)
    rec = calculo.avaliar_receptoras(est, ctx["tes_av"])[0]
    assert rec["status"] == "Prenha TE" and rec["n_tes"] == 2


def test_agenda_sai_das_ias_reais_e_do_d0_planejado():
    matrizes = [
        matriz("A1", {1: ia("2026-12-04")}),
        matriz("A2", {1: ia("2026-12-04")}),
        matriz("A3", {1: ia("2026-10-30", dg="P")}),       # prenhe: nada a fazer
        matriz("A4", lote="NOVILHAS"),
    ]
    est = estacao(matrizes, lotes=[{"id": 1, "nome": "PARIDAS", "d0_r1": None},
                                   {"id": 2, "nome": "NOVILHAS", "d0_r1": "2026-12-20"}])
    ctx = calculo.avaliar(est, HOJE)
    eventos = calculo.agenda(est, ctx["p"], ctx["tes_av"], HOJE)
    resumo = [(e["data"], e["lote"], e["manejo"].split(":")[0], e["animais"]) for e in eventos]
    assert resumo == [
        ("2026-12-20", "NOVILHAS", "R1 D0", 1),
        ("2026-12-22", "PARIDAS", "R1 cio de retorno", 2),          # IA + 18 dias (até IA + 24)
        ("2026-12-26", "PARIDAS", "R2 D0 (ressincronização)", 2),   # IA + 22 dias
        ("2026-12-28", "NOVILHAS", "R1 D8", 1),
        ("2026-12-30", "NOVILHAS", "R1 IATF", 1),
        ("2027-01-03", "PARIDAS", "R1 DG", 2),                      # IA + 30 dias
        ("2027-01-03", "PARIDAS", "R2 D8", 2),
        ("2027-01-05", "PARIDAS", "R2 IATF", 2),
    ]
    assert eventos[0]["quando"] == "Em 3 dias"


def test_calendario_do_lote_planeja_as_tres_rodadas():
    est = estacao([matriz("A1", {1: ia("2026-10-30", dg="P")})],
                  lotes=[{"id": 1, "nome": "PARIDAS", "d0_r1": "2026-10-20"}])
    ctx = calculo.avaliar(est, HOJE)
    lote = calculo.calendario_lotes(est, ctx["p"], ctx["pares"])[0]
    r1, r2 = lote["rodadas"][0], lote["rodadas"][1]
    assert r1["plano"] == {"d0": "2026-10-20", "d8": "2026-10-28", "iatf": "2026-10-30", "dg": "2026-11-29"}
    assert r2["plano"]["d0"] == "2026-11-21"            # IATF da R1 + 22 dias
    assert (r1["inseminadas"], r1["prenhes"], r1["taxa"]) == (1, 1, 1.0)
    assert lote["acumulada_iatf"] == 1.0


def test_situacao_em_texto_livre_que_comeca_com_prenhe_nao_quebra():
    """A situação é texto livre na planilha: "Prenhe monta natural" não é rodada."""
    matrizes = [matriz("A1", {1: ia("2026-10-30", dg="P")}),
                matriz("A2", situacao="Prenhe monta natural"),
                matriz("A3", situacao="Prenha")]
    est = estacao(matrizes)
    por_brinco = {m["brinco"]: av for m, av in calculo.avaliar(est, HOJE)["pares"]}
    assert por_brinco["A2"]["resultado"] == "Prenhe monta natural"
    assert por_brinco["A2"]["parto_previsto"] is None
    assert por_brinco["A2"]["prenhe_final"] == 0
    k = calculo.resumo(est, HOJE)["kpis"]
    assert (k["matrizes"], k["aptas"], k["prenhes"]) == (3, 1, 1)


def test_doses_previstas_nao_arredondam_para_cima_por_erro_de_ponto_flutuante():
    # 50 × 1 × 1,1 dá 55,00000000000001 em ponto flutuante; o previsto é 55, não 56
    matrizes = [matriz(f"A{i}") for i in range(50)]
    ctx = calculo.avaliar(estacao(matrizes, params={"margem_doses": 0.1}), HOJE)
    assert ctx["semen"][0]["previsto"] == 55


def test_hoje_usa_o_fuso_da_fazenda():
    from datetime import datetime, timezone
    # 01:30 UTC do dia 18 ainda é dia 17 em São Paulo
    assert calculo.hoje_local(datetime(2026, 12, 18, 1, 30, tzinfo=timezone.utc)) == date(2026, 12, 17)
    assert calculo.hoje_local(datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)) == date(2026, 12, 18)


# ── IA em cio de retorno ────────────────────────────────────────────

def ia_cio(data, touro="TOURO A", dg=None):
    return {"data_ia": data, "touro": touro, "dg": dg, "inseminador": None, "tipo": "Cio"}


def test_ia_em_cio_de_retorno_nao_tem_custo_de_protocolo_nem_de_ultrassom_no_v_anterior():
    """Vaca pega no cio: a IATF anterior fica V (sem ultrassom) e a IA nova não usa hormônio."""
    r1 = {**ia("2026-10-30", dg="V"), "dg_cio": 1}
    matrizes = [matriz("A1", {1: r1, 2: ia_cio("2026-11-20", dg="P")}),
                matriz("A2", {1: ia("2026-10-30", dg="V"), 2: ia("2026-11-30", dg="P")})]
    est = estacao(matrizes, params={"custo_dg": 10, "custo_mao_obra_ia": 5})
    ctx = calculo.avaliar(est, HOJE)
    por_brinco = {m["brinco"]: av for m, av in ctx["pares"]}
    prot = ctx["prot"]["vaca"]
    assert por_brinco["A1"]["custo_protocolo"] == pytest.approx(prot)          # só a IATF da R1
    assert por_brinco["A2"]["custo_protocolo"] == pytest.approx(2 * prot)
    assert por_brinco["A1"]["resultado"] == "Prenhez R2"
    assert por_brinco["A1"]["n_ias"] == 2
    custos = {c["categoria"]: c for c in calculo.resumo(est, HOJE)["custos"]["categorias"]}
    assert custos["Hormônios e implantes"]["apropriado"] == pytest.approx(3 * prot)
    assert custos["Ultrassom (DG)"]["apropriado"] == 30                         # 3 ultrassons, não 4
    assert custos["Mão de obra e veterinário"]["apropriado"] == 20              # 4 IAs


def test_resumo_separa_iatf_de_ia_em_cio():
    matrizes = [matriz("A1", {1: ia("2026-10-30", dg="V"), 2: ia_cio("2026-11-20", dg="P")}),
                matriz("A2", {1: ia("2026-10-30", dg="P")}),
                matriz("A3", {1: ia("2026-10-30", dg="V"), 2: ia_cio("2026-11-19")})]
    tipos = {t["tipo"]: t for t in calculo.resumo(estacao(matrizes), HOJE)["por_tipo"]}
    assert (tipos["IATF"]["ias"], tipos["IATF"]["prenhes"], tipos["IATF"]["taxa"]) == (3, 1, pytest.approx(1 / 3))
    assert (tipos["Cio de retorno"]["ias"], tipos["Cio de retorno"]["diagnosticadas"],
            tipos["Cio de retorno"]["taxa"]) == (2, 1, 1.0)
    assert tipos["Cio de retorno"]["intervalo_medio"] == pytest.approx(20.5)    # 21 e 20 dias


def test_ia_sem_inseminador_conta_para_o_inseminador_padrao():
    matrizes = [matriz("A1", {1: ia("2026-10-30", dg="P")}),
                matriz("A2", {1: ia("2026-10-30", inseminador="João")})]
    r = calculo.resumo(estacao(matrizes, params={"inseminador_padrao": "Melriques"}), HOJE)
    assert {l["nome"]: l["ias"] for l in r["por_inseminador"]} == {"Melriques": 1, "João": 1}
