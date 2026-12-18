"""Regras de cálculo da estação de monta e da TE.

Funções puras: recebem dicts (como os que `estacao.dados.carregar` devolve)
e devolvem dicts prontos para JSON. Sem Flask nem SQL.

As regras espelham as fórmulas da planilha de controle da estação
(abas IATF, Dashboard, Sêmen, Custos, Rodadas, TE), para os números do
app baterem com os dela.
"""
import math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")
ANO_MINIMO, ANO_MAXIMO = 1990, 2100   # fora disso é erro de digitação
DIAS_MAXIMO = 1000                    # teto dos parâmetros em dias

RODADAS = (1, 2, 3)

SITUACOES_MATRIZ = [
    "Apta", "Doadora (FIV)", "Não protocolada", "Descarte", "Vendida", "Morta",
]
SITUACOES_RECEPTORA = ["Apta", "Descarte", "Vendida", "Morta", "Volta para IATF"]

CATEGORIAS_CUSTO = [
    "Sêmen",
    "Hormônios e implantes",
    "Mão de obra e veterinário",
    "Material de IA",
    "Ultrassom (DG)",
    "Aspiração (OPU)",
    "Laboratório FIV",
    "Receptoras",
    "Touros de repasse",
    "Frete e outros",
]
ETAPAS = ["IATF R1", "IATF R2", "IATF R3", "Repasse", "TE", "Geral"]

BASE_APROPRIADO = {
    "Sêmen": "Doses usadas (IATF e FIV) × preço por dose",
    "Hormônios e implantes": "IAs de cada rodada × custo do protocolo (vaca ou novilha)",
    "Mão de obra e veterinário": "Total de IAs × mão de obra por IA",
    "Material de IA": "Total de IAs × material por IA",
    "Ultrassom (DG)": "DGs feitos (IATF, DG final e receptoras) × preço do DG",
    "Aspiração (OPU)": "Aspirações com data × preço da sessão",
    "Laboratório FIV": "Embriões produzidos × preço + congelados × congelamento",
    "Receptoras": "TEs feitas × (protocolo da receptora + inovulação)",
    "Touros de repasse": "Valor dos parâmetros quando há matriz no repasse",
    "Frete e outros": "Igual ao lançado",
}

TIPOS_IA = ("IATF", "Cio")    # Cio = IA em cio de retorno observado, sem protocolo
ROTULO_TIPO_IA = {"IATF": "IATF", "Cio": "Cio de retorno"}

# chave -> (padrão, rótulo, grupo, tipo)
PARAMETROS = {
    "inseminador_padrao": ("Melriques", "Inseminador (entra sozinho em toda IA lançada sem nome)", "Equipe", "txt"),
    "veterinario_te":     ("Thiago Bicardi", "Veterinário da TE (entra sozinho em toda transferência)", "Equipe", "txt"),
    "meta_rodada":        (0.5,  "Meta de prenhez por rodada de IATF", "Metas", "pct"),
    "meta_iatf":          (0.8,  "Meta de prenhez acumulada nas 3 rodadas de IATF", "Metas", "pct"),
    "meta_final":         (0.9,  "Meta de prenhez final da estação (com repasse)", "Metas", "pct"),
    "meta_te":            (0.4,  "Meta de prenhez na TE (receptoras)", "Metas", "pct"),
    "dias_d8":            (8,    "Do D0 até a retirada do implante (D8)", "Calendário do protocolo (dias)", "int"),
    "dias_iatf":          (10,   "Do D0 até a IATF", "Calendário do protocolo (dias)", "int"),
    "dias_ressinc":       (22,   "Da IATF até o D0 da ressincronização", "Calendário do protocolo (dias)", "int"),
    "dias_dg":            (30,   "Da IATF até o DG (ultrassom)", "Calendário do protocolo (dias)", "int"),
    "dias_cio_ini":       (18,   "Cio de retorno: começa a observar quantos dias após a IA", "Calendário do protocolo (dias)", "int"),
    "dias_cio_fim":       (24,   "Cio de retorno: observa até quantos dias após a IA", "Calendário do protocolo (dias)", "int"),
    "gestacao":           (293,  "Gestação (dias)", "Calendário do protocolo (dias)", "int"),
    "idade_embriao":      (7,    "Idade do embrião na TE (dias)", "Calendário do protocolo (dias)", "int"),
    "dias_d0_te":         (17,   "Do D0 da receptora até a TE", "Calendário do protocolo (dias)", "int"),
    "dias_te_dg":         (23,   "Da TE até o DG da receptora", "Calendário do protocolo (dias)", "int"),
    "dpp_minimo":         (30,   "DPP mínimo para entrar no protocolo", "Calendário do protocolo (dias)", "int"),
    "doses_ia":           (1,    "Doses de sêmen por IA", "Sêmen", "num"),
    "doses_fiv":          (1,    "Doses de sêmen por touro em cada aspiração", "Sêmen", "num"),
    "margem_doses":       (0,    "Margem de doses para ressincronização", "Sêmen", "pct"),
    "asp_por_doadora":    (2,    "Aspirações planejadas por doadora na estação", "Premissas da TE (orçamento)", "num"),
    "embrioes_por_asp":   (6,    "Embriões esperados por aspiração", "Premissas da TE (orçamento)", "num"),
    "custo_mao_obra_ia":  (0,    "Mão de obra / inseminação por IA", "Custos unitários (R$)", "brl"),
    "custo_material_ia":  (0,    "Material de IA por IA", "Custos unitários (R$)", "brl"),
    "custo_dg":           (0,    "Ultrassom (DG) por animal", "Custos unitários (R$)", "brl"),
    "custo_opu":          (0,    "Aspiração (OPU) por sessão", "Custos unitários (R$)", "brl"),
    "custo_fiv_embriao":  (0,    "Produção FIV por embrião", "Custos unitários (R$)", "brl"),
    "custo_congelamento": (0,    "Congelamento por embrião", "Custos unitários (R$)", "brl"),
    "custo_inovulacao":   (0,    "Inovulação (TE) por embrião transferido", "Custos unitários (R$)", "brl"),
    "custo_repasse":      (0,    "Touros de repasse (valor total na estação)", "Custos unitários (R$)", "brl"),
    "custo_outros":       (0,    "Outros custos previstos (total)", "Custos unitários (R$)", "brl"),
    "desc_d0":   ("implante + benzoato", "Manejo do D0", "Descrição do protocolo (aparece na Agenda)", "txt"),
    "desc_d8":   ("retira implante + hormônios", "Manejo do D8", "Descrição do protocolo (aparece na Agenda)", "txt"),
    "desc_iatf": ("IA", "Manejo da IATF", "Descrição do protocolo (aparece na Agenda)", "txt"),
    "desc_dg":   ("ultrassom", "Manejo do DG", "Descrição do protocolo (aparece na Agenda)", "txt"),
}

ORDEM_CATEGORIAS = ["MULTIPARA", "PRIMIPARA", "PRIMIPARA PRECOCE", "NOVILHA DESAFIO", "NOVILHA"]


# ── utilitários ─────────────────────────────────────────────────────

def para_data(v):
    """ISO (AAAA-MM-DD) ou date -> date; qualquer outra coisa -> None."""
    if not v:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def iso(d):
    return d.isoformat() if d else None


def hoje_local(agora=None):
    """Data de hoje na fazenda (o servidor roda em UTC)."""
    agora = agora or datetime.now(FUSO)
    return agora.astimezone(FUSO).date()


def ano_plausivel(d):
    return ANO_MINIMO <= d.year <= ANO_MAXIMO


def norm(nome):
    """Chave de comparação de nomes (touro, brinco, lote)."""
    return " ".join(str(nome or "").upper().split())


def taxa(p, total):
    return (p / total) if total else None


def _num(v, padrao=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return padrao


def params_completos(params):
    """Junta os parâmetros gravados com os padrões, já convertidos."""
    out = {}
    params = params or {}
    for chave, (padrao, _rot, _grupo, tipo) in PARAMETROS.items():
        bruto = params.get(chave)
        if tipo == "txt":
            out[chave] = padrao if bruto in (None, "") else str(bruto)
        else:
            valor = padrao if bruto in (None, "") else _num(bruto, padrao)
            if not math.isfinite(valor) or (tipo == "int" and not 0 <= valor <= DIAS_MAXIMO):
                valor = padrao      # valor gravado fora do limite não pode derrubar as telas
            out[chave] = valor
    return out


def _meses_completos(inicio, fim):
    meses = (fim.year - inicio.year) * 12 + (fim.month - inicio.month)
    if fim.day < inicio.day:
        meses -= 1
    return meses


def _eh_novilha(categoria):
    return norm(categoria).startswith("NOVILHA")


def _ia(m, rodada):
    ias = m.get("ias") or {}
    return ias.get(rodada) or ias.get(str(rodada))


# ── protocolo ───────────────────────────────────────────────────────

def custo_protocolo(itens):
    """Custo do protocolo por animal (vaca, novilha, receptora).

    Cada produto: preço da embalagem ÷ conteúdo ÷ usos × dose.
    """
    linhas = []
    tot = {"vaca": 0.0, "novilha": 0.0, "receptora": 0.0}
    sem_preco = 0
    for it in itens or []:
        conteudo = _num(it.get("conteudo")) or 1.0
        usos = _num(it.get("usos")) or 1.0
        preco = it.get("preco_emb")
        tem_preco = preco not in (None, "")
        if not tem_preco:
            sem_preco += 1
        por_medida = _num(preco) / conteudo
        custos = {
            alvo: por_medida * _num(it.get("dose_" + alvo)) / usos
            for alvo in tot
        }
        for alvo in tot:
            tot[alvo] += custos[alvo]
        linhas.append({
            **it,
            "preco_medida": por_medida if tem_preco else None,
            "custo_vaca": custos["vaca"],
            "custo_novilha": custos["novilha"],
            "custo_receptora": custos["receptora"],
        })
    return {**tot, "itens": linhas, "sem_preco": sem_preco}


# ── matriz ──────────────────────────────────────────────────────────

def resultado_matriz(situacao, dgs, tem_ia, dg_final, perda):
    """Resultado da matriz na estação (mesma cascata da coluna Resultado)."""
    if (situacao or "Apta") != "Apta":
        return situacao
    p1, p2, p3 = dgs.get(1), dgs.get(2), dgs.get(3)
    teve_p = "P" in (p1, p2, p3)
    if perda or (dg_final == "V" and teve_p):
        return "Prenhez repasse" if dg_final == "P" else "Perda gestacional"
    if p1 == "P":
        return "Prenhez R1"
    if p2 == "P":
        return "Prenhez R2"
    if p3 == "P":
        return "Prenhez R3"
    if dg_final == "P":
        return "Prenhez repasse"
    if dg_final == "V":
        return "Vazia final"
    if p3 == "V":
        return "Vazia R3"
    if tem_ia.get(3):
        return "Aguardando DG R3"
    if p2 == "V":
        return "Vazia R2"
    if tem_ia.get(2):
        return "Aguardando DG R2"
    if p1 == "V":
        return "Vazia R1"
    if tem_ia.get(1):
        return "Aguardando DG R1"
    return "Não inseminada"


def tipo_ia(ia):
    return "Cio" if (ia or {}).get("tipo") == "Cio" else "IATF"


def touro_r1(m):
    """Touro da R1: o da IA, se já feita; senão o previsto no plano."""
    ia1 = _ia(m, 1)
    if ia1:
        return ia1.get("touro")
    return m.get("touro_previsto") or m.get("semen_principal")


def avaliar_matriz(m, p, precos, prot, hoje):
    """Campos calculados de uma matriz."""
    ias = {r: _ia(m, r) for r in RODADAS}
    tem = {r: bool(ias[r]) for r in RODADAS}
    dgs = {r: (ias[r] or {}).get("dg") for r in RODADAS}
    dg_final = m.get("dg_final") or None
    situacao = m.get("situacao") or "Apta"
    resultado = resultado_matriz(situacao, dgs, tem, dg_final,
                                 bool(m.get("perda_gestacional")))

    rodada_prenhez = touro_prenhez = None
    concepcao = None
    # só matriz apta tem resultado calculado; nas demais ele é a situação (texto livre)
    if situacao == "Apta" and resultado.startswith("Prenhez "):
        rodada_prenhez = resultado.split(" ", 1)[1]
        if rodada_prenhez == "repasse":
            touro_prenhez = m.get("touro_repasse")
            concepcao = para_data(m.get("concepcao_repasse"))
        else:
            ia = ias[int(rodada_prenhez[1])]
            touro_prenhez = ia.get("touro")
            concepcao = para_data(ia.get("data_ia"))
    parto = concepcao + timedelta(days=int(p["gestacao"])) if concepcao else None

    n_ias = sum(tem.values())
    n_dgs = sum(1 for d in dgs.values() if d in ("P", "V"))
    # IA em cio de retorno não usa protocolo; V por retorno ao cio não teve ultrassom
    n_iatf = sum(1 for r in RODADAS if tem[r] and tipo_ia(ias[r]) == "IATF")
    n_ultrassons = sum(1 for r in RODADAS
                       if dgs[r] in ("P", "V") and not (ias[r] or {}).get("dg_cio"))
    n_p = sum(1 for d in dgs.values() if d == "P")

    data_ia1 = para_data((ias[1] or {}).get("data_ia"))
    data_parto = para_data(m.get("data_parto"))
    dpp = None
    if data_ia1 and data_parto:
        dpp = (data_ia1 - timedelta(days=int(p["dias_iatf"])) - data_parto).days
    nasc = para_data(m.get("data_nasc"))
    idade = _meses_completos(nasc, data_ia1) if (nasc and data_ia1) else None

    base = prot["novilha"] if _eh_novilha(m.get("categoria")) else prot["vaca"]
    custo_prot = base * n_iatf
    custo_semen = sum(
        _num(precos.get(norm(ias[r].get("touro")))) for r in RODADAS if tem[r]
    ) * p["doses_ia"]
    custo = (
        custo_prot
        + n_ias * (p["custo_mao_obra_ia"] + p["custo_material_ia"])
        + (n_ultrassons + (1 if dg_final else 0)) * p["custo_dg"]
        + custo_semen
    )

    atrasado = sem_touro = False
    for r in RODADAS:
        if not tem[r]:
            continue
        d = para_data(ias[r].get("data_ia"))
        if not dgs[r] and d and hoje > d + timedelta(days=int(p["dias_dg"])):
            atrasado = True
        if not (ias[r].get("touro") or "").strip():
            sem_touro = True
    alerta = None
    if atrasado:
        alerta = "DG atrasado"
    elif sem_touro:
        alerta = "IA sem touro"
    elif situacao == "Apta" and dpp is not None and dpp < p["dpp_minimo"]:
        alerta = "DPP baixo"

    return {
        "resultado": resultado,
        "rodada_prenhez": rodada_prenhez,
        "touro_prenhez": touro_prenhez,
        "concepcao": iso(concepcao),
        "parto_previsto": iso(parto),
        "n_ias": n_ias,
        "doses": n_ias * p["doses_ia"],
        "n_dgs": n_dgs,
        "n_ultrassons": n_ultrassons,
        "n_p": n_p,
        "dpp": dpp,
        "idade_meses": idade,
        "custo_protocolo": custo_prot,
        "custo": custo,
        "alerta": alerta,
        "apta": situacao == "Apta",
        "prenhe_iatf": rodada_prenhez in ("R1", "R2", "R3"),
        "prenhe_final": rodada_prenhez is not None,
    }


# ── TE ──────────────────────────────────────────────────────────────

def avaliar_te(te, p, prot, hoje):
    data_te = para_data(te.get("data_te"))
    dg = te.get("dg") or None
    perda = bool(te.get("perda"))
    limite = data_te + timedelta(days=int(p["dias_te_dg"])) if data_te else None
    if perda:
        status = "Perda"
    elif dg == "P":
        status = "Prenha"
    elif dg == "V":
        status = "Vazia"
    elif limite and hoje > limite:
        status = "DG atrasado"
    else:
        status = "Aguardando DG"
    concepcao = data_te - timedelta(days=int(p["idade_embriao"])) if data_te else None
    parto = None
    if dg == "P" and not perda and concepcao:
        parto = concepcao + timedelta(days=int(p["gestacao"]))
    return {
        "status": status,
        "concepcao": iso(concepcao),
        "parto_previsto": iso(parto),
        "dg_previsto": iso(limite) if not dg else None,
        "custo_receptora": prot["receptora"] + p["custo_inovulacao"],
    }


def _touros_aspiracao(a):
    return [t for t in (a.get("touro1"), a.get("touro2"), a.get("touro3"))
            if (t or "").strip()]


def avaliar_aspiracoes(est, p, prot, precos, tes_av):
    por_sessao = defaultdict(list)
    for te, av in tes_av:
        if te.get("aspiracao_id"):
            por_sessao[te["aspiracao_id"]].append((te, av))
    out = []
    for a in est.get("aspiracoes") or []:
        ligadas = por_sessao.get(a.get("id"), [])
        feita = bool(para_data(a.get("data")))
        emb = a.get("embrioes")
        cong = a.get("congelados")
        viaveis = a.get("oocitos_viaveis")
        fresco = sum(1 for te, _ in ligadas if te.get("tipo") == "Fresco")
        prenhezes = sum(1 for _, av in ligadas if av["status"] == "Prenha")
        n_p = sum(1 for te, _ in ligadas if te.get("dg") == "P")
        n_v = sum(1 for te, _ in ligadas if te.get("dg") == "V")
        custo = None
        if feita:
            custo = (
                p["custo_opu"]
                + _num(emb) * p["custo_fiv_embriao"]
                + _num(cong) * p["custo_congelamento"]
                + sum(_num(precos.get(norm(t))) for t in _touros_aspiracao(a)) * p["doses_fiv"]
            )
        custo_receptoras = sum(av["custo_receptora"] for _, av in ligadas)
        out.append({
            **a,
            "feita": feita,
            "taxa_embrioes": taxa(_num(emb), _num(viaveis)) if (emb is not None and viaveis) else None,
            "transferidos_fresco": fresco,
            "sobra": (_num(emb) - fresco - _num(cong)) if emb is not None else None,
            "transferidos": len(ligadas),
            "prenhezes": prenhezes,
            "taxa_prenhez": taxa(n_p, n_p + n_v),
            "custo_sessao": custo,
            "custo_prenhez": ((_num(custo) + custo_receptoras) / prenhezes) if prenhezes else None,
        })
    return out


def avaliar_receptoras(est, tes_av):
    por_rec = defaultdict(list)
    for te, av in tes_av:
        por_rec[te.get("receptora_id")].append(av)
    out = []
    for r in est.get("receptoras") or []:
        avs = por_rec.get(r.get("id"), [])
        prenhezes = sum(1 for av in avs if av["status"] == "Prenha")
        aguardando = sum(1 for av in avs if av["status"] in ("Aguardando DG", "DG atrasado"))
        situacao = r.get("situacao") or "Apta"
        if situacao != "Apta":
            status = situacao
        elif prenhezes:
            status = "Prenha TE"
        elif aguardando:
            status = "Aguardando DG"
        elif avs:
            status = "Vazia, pode repetir"
        elif r.get("d0_protocolo"):
            status = "Em protocolo"
        else:
            status = "Disponível"
        out.append({
            **r,
            "n_tes": len(avs),
            "prenhezes": prenhezes,
            "status": status,
            "custo": sum(av["custo_receptora"] for av in avs),
        })
    return out


def te_por_doadora(asp_av, tes_av):
    """Produção e resultado por doadora (aspirações + transferências)."""
    linhas = {}

    def linha(brinco, animal=None):
        chave = norm(brinco)
        if chave not in linhas:
            linhas[chave] = {
                "doadora": brinco, "animal": animal, "aspiracoes": 0,
                "oocitos_viaveis": 0, "embrioes": 0, "congelados": 0,
                "transferidos": 0, "prenhezes": 0, "_p": 0, "_v": 0,
                "custo": 0.0, "touros": [],
            }
        if animal and not linhas[chave]["animal"]:
            linhas[chave]["animal"] = animal
        return linhas[chave]

    for a in asp_av:
        ln = linha(a.get("doadora"), a.get("animal"))
        for t in _touros_aspiracao(a):
            if t not in ln["touros"]:
                ln["touros"].append(t)
        if a["feita"]:
            ln["aspiracoes"] += 1
            ln["oocitos_viaveis"] += int(_num(a.get("oocitos_viaveis")))
            ln["embrioes"] += int(_num(a.get("embrioes")))
            ln["congelados"] += int(_num(a.get("congelados")))
            ln["custo"] += _num(a.get("custo_sessao"))
    for te, av in tes_av:
        if not (te.get("doadora") or "").strip():
            continue
        ln = linha(te["doadora"])
        ln["transferidos"] += 1
        ln["custo"] += av["custo_receptora"]
        if av["status"] == "Prenha":
            ln["prenhezes"] += 1
        if te.get("dg") == "P":
            ln["_p"] += 1
        elif te.get("dg") == "V":
            ln["_v"] += 1
    out = []
    for ln in linhas.values():
        p_, v_ = ln.pop("_p"), ln.pop("_v")
        ln["embrioes_por_aspiracao"] = taxa(ln["embrioes"], ln["aspiracoes"])
        ln["taxa_embrioes"] = taxa(ln["embrioes"], ln["oocitos_viaveis"])
        ln["taxa_prenhez"] = taxa(p_, p_ + v_)
        ln["custo_prenhez"] = taxa(ln["custo"], ln["prenhezes"])
        out.append(ln)
    return out


# ── sêmen ───────────────────────────────────────────────────────────

def tabela_semen(est, p, tes_av):
    """Estoque, uso, saldo, compra e resultado de cada touro."""
    matrizes = est.get("matrizes") or []
    aspiracoes = est.get("aspiracoes") or []
    cadastro = est.get("semen") or []

    compradas = Counter()
    for l in est.get("lancamentos") or []:
        if l.get("categoria") == "Sêmen":
            compradas[norm(l.get("descricao"))] += _num(l.get("quantidade"))

    c = defaultdict(Counter)
    for m in matrizes:
        apta = (m.get("situacao") or "Apta") == "Apta"
        c["principal"][norm(m.get("semen_principal"))] += 1
        c["reserva"][norm(m.get("semen_reserva"))] += 1
        ia1 = _ia(m, 1)
        if apta:
            c["r1_planejada"][norm(touro_r1(m))] += 1
            if not ia1:
                c["r1_pendente"][norm(touro_r1(m))] += 1
        for r in RODADAS:
            ia = _ia(m, r)
            if not ia:
                continue
            t = norm(ia.get("touro"))
            c["ias"][t] += 1
            if ia.get("dg") in ("P", "V"):
                c["diag"][t] += 1
            if ia.get("dg") == "P":
                c["prenhes"][t] += 1
    for a in aspiracoes:
        feita = bool(para_data(a.get("data")))
        for t in _touros_aspiracao(a):
            c["fiv_planejada"][norm(t)] += 1
            if feita:
                c["fiv_feita"][norm(t)] += 1
    for te, av in tes_av:
        if av["status"] == "Prenha":
            c["prenhes_te"][norm(te.get("touro"))] += 1

    nomes = {}
    ordem = []
    for s in cadastro:
        k = norm(s.get("touro"))
        if k and k not in nomes:
            nomes[k] = s
            ordem.append(k)
    usados = set()
    for chave in ("ias", "fiv_planejada", "prenhes_te", "r1_planejada"):
        usados |= set(c[chave])
    extras = sorted(k for k in usados if k and k not in nomes)

    linhas = []
    for k in ordem + extras:
        s = nomes.get(k) or {"touro": k, "sem_cadastro": True}
        preco = s.get("preco_dose")
        tem_preco = preco not in (None, "")
        usadas_iatf = c["ias"][k] * p["doses_ia"]
        usadas_fiv = c["fiv_feita"][k] * p["doses_fiv"]
        estoque = _num(s.get("estoque_inicial"))
        saldo = estoque + compradas[k] - usadas_iatf - usadas_fiv
        previsto = (
            math.ceil(round(c["r1_pendente"][k] * p["doses_ia"] * (1 + p["margem_doses"]), 6))
            + (c["fiv_planejada"][k] - c["fiv_feita"][k]) * p["doses_fiv"]
        )
        comprar = max(0, previsto - saldo)
        custo = (usadas_iatf + usadas_fiv) * _num(preco)
        prenhezes = c["prenhes"][k] + c["prenhes_te"][k]
        alertas = []
        if saldo < 0:
            alertas.append("Saldo negativo")
        elif comprar > 0:
            alertas.append("Comprar")
        if not tem_preco and (usadas_iatf + usadas_fiv) > 0:
            alertas.append("Sem preço")
        linhas.append({
            "id": s.get("id"),
            "touro": s.get("touro"),
            "origem": s.get("origem"),
            "sem_cadastro": bool(s.get("sem_cadastro")),
            "plano_principal": c["principal"][k],
            "plano_reserva": c["reserva"][k],
            "r1_planejada": c["r1_planejada"][k],
            "fiv_planejada": c["fiv_planejada"][k],
            "estoque_inicial": estoque,
            "compradas": compradas[k],
            "usadas_iatf": usadas_iatf,
            "usadas_fiv": usadas_fiv,
            "saldo": saldo,
            "previsto": previsto,
            "comprar": comprar,
            "preco_dose": _num(preco) if tem_preco else None,
            "fonte_preco": s.get("fonte_preco"),
            "custo_usado": custo,
            "ias_diagnosticadas": c["diag"][k],
            "prenhes_iatf": c["prenhes"][k],
            "taxa_iatf": taxa(c["prenhes"][k], c["diag"][k]),
            "prenhezes_te": c["prenhes_te"][k],
            "custo_prenhez": (custo / prenhezes) if prenhezes else None,
            "alertas": alertas,
        })
    return linhas


def totais_semen(linhas):
    campos = ["plano_principal", "plano_reserva", "r1_planejada", "fiv_planejada",
              "estoque_inicial", "compradas", "usadas_iatf", "usadas_fiv", "saldo",
              "previsto", "comprar", "custo_usado", "ias_diagnosticadas",
              "prenhes_iatf", "prenhezes_te"]
    tot = {k: sum(l[k] for l in linhas) for k in campos}
    tot["taxa_iatf"] = taxa(tot["prenhes_iatf"], tot["ias_diagnosticadas"])
    tot["com_preco"] = sum(1 for l in linhas if l["preco_dose"] is not None)
    tot["touros"] = len(linhas)
    return tot


# ── agregações da IATF ──────────────────────────────────────────────

def _rodadas(matrizes, tes, p):
    linhas = []
    for r in RODADAS:
        ias = [_ia(m, r) for m in matrizes]
        ias = [i for i in ias if i]
        n_p = sum(1 for i in ias if i.get("dg") == "P")
        n_v = sum(1 for i in ias if i.get("dg") == "V")
        linhas.append({
            "rodada": f"IATF R{r}", "chave": f"r{r}", "expostas": len(ias),
            "diagnosticadas": n_p + n_v, "prenhes": n_p, "vazias": n_v,
            "aguardando": len(ias) - n_p - n_v,
            "taxa": taxa(n_p, n_p + n_v), "meta": p["meta_rodada"],
        })
    tot = {k: sum(l[k] for l in linhas)
           for k in ("expostas", "diagnosticadas", "prenhes", "vazias", "aguardando")}
    total = {"rodada": "Total IATF", "chave": "iatf", **tot,
             "taxa": taxa(tot["prenhes"], tot["diagnosticadas"]), "meta": None}

    rep = [m for m in matrizes if (m.get("touro_repasse") or "").strip()]
    rp = sum(1 for m in rep if m.get("dg_final") == "P")
    rv = sum(1 for m in rep if m.get("dg_final") == "V")
    repasse = {"rodada": "Repasse", "chave": "repasse", "expostas": len(rep),
               "diagnosticadas": rp + rv, "prenhes": rp, "vazias": rv,
               "aguardando": max(0, len(rep) - rp - rv),
               "taxa": taxa(rp, rp + rv), "meta": None}

    tp = sum(1 for t in tes if t.get("dg") == "P")
    tv = sum(1 for t in tes if t.get("dg") == "V")
    te = {"rodada": "TE (receptoras)", "chave": "te", "expostas": len(tes),
          "diagnosticadas": tp + tv, "prenhes": tp, "vazias": tv,
          "aguardando": len(tes) - tp - tv,
          "taxa": taxa(tp, tp + tv), "meta": p["meta_te"]}
    return linhas + [total, repasse, te]


def _por_grupo(pares, campo, ordem):
    """Aptas, IAs e prenhez por categoria ou por lote."""
    g = defaultdict(lambda: Counter())
    for m, av in pares:
        k = (m.get(campo) or "").strip() or "(sem " + campo + ")"
        c = g[k]
        c["aptas"] += av["apta"]
        ia1 = _ia(m, 1)
        if ia1:
            c["ias_r1"] += 1
            c["p_r1"] += ia1.get("dg") == "P"
            c["v_r1"] += ia1.get("dg") == "V"
        c["dgs"] += av["n_dgs"]
        c["p"] += av["n_p"]
        c["prenhes"] += av["prenhe_final"]
        c["prenhes_iatf"] += av["prenhe_iatf"]
    posicao = {norm(n): i for i, n in enumerate(ordem)}
    nomes = sorted(g, key=lambda n: (posicao.get(norm(n), len(posicao)), n))
    linhas = []
    for n in nomes:
        c = g[n]
        linhas.append({
            "nome": n, "aptas": c["aptas"], "ias_r1": c["ias_r1"],
            "taxa_r1": taxa(c["p_r1"], c["p_r1"] + c["v_r1"]),
            "taxa_iatf": taxa(c["p"], c["dgs"]),
            "prenhes": c["prenhes"],
            "acumulada": taxa(c["prenhes"], c["aptas"]),
        })
    tot = Counter()
    for c in g.values():
        tot.update(c)
    total = {
        "nome": "Total", "aptas": tot["aptas"], "ias_r1": tot["ias_r1"],
        "taxa_r1": taxa(tot["p_r1"], tot["p_r1"] + tot["v_r1"]),
        "taxa_iatf": taxa(tot["p"], tot["dgs"]),
        "prenhes": tot["prenhes"], "acumulada": taxa(tot["prenhes"], tot["aptas"]),
    }
    return linhas, total


def _por_tipo(matrizes):
    """IATF (protocolo) × IA em cio de retorno: IAs, diagnóstico e taxa de concepção."""
    g = {t: Counter() for t in TIPOS_IA}
    intervalos = []
    for m in matrizes:
        for r in RODADAS:
            ia = _ia(m, r)
            if not ia:
                continue
            c = g[tipo_ia(ia)]
            c["ias"] += 1
            c["p"] += ia.get("dg") == "P"
            c["v"] += ia.get("dg") == "V"
            anterior = _ia(m, r - 1) if r > 1 else None
            if tipo_ia(ia) == "Cio" and anterior:
                d0, d1 = para_data(anterior.get("data_ia")), para_data(ia.get("data_ia"))
                if d0 and d1:
                    intervalos.append((d1 - d0).days)
    total = sum(c["ias"] for c in g.values())
    return [{
        "tipo": ROTULO_TIPO_IA[t], "ias": c["ias"], "diagnosticadas": c["p"] + c["v"],
        "prenhes": c["p"], "taxa": taxa(c["p"], c["p"] + c["v"]), "pct_ias": taxa(c["ias"], total),
        "intervalo_medio": (sum(intervalos) / len(intervalos)
                            if t == "Cio" and intervalos else None),
    } for t, c in g.items()]


def _por_inseminador(matrizes, padrao=None):
    g = defaultdict(Counter)
    total = 0
    for m in matrizes:
        for r in RODADAS:
            ia = _ia(m, r)
            if not ia:
                continue
            nome = ((ia.get("inseminador") or "").strip() or (padrao or "").strip()
                    or "(não informado)")
            g[nome]["ias"] += 1
            g[nome]["p"] += ia.get("dg") == "P"
            g[nome]["v"] += ia.get("dg") == "V"
            total += 1
    linhas = []
    for nome in sorted(g, key=lambda n: (n.startswith("("), -g[n]["ias"], n)):
        c = g[nome]
        linhas.append({
            "nome": nome, "ias": c["ias"], "diagnosticadas": c["p"] + c["v"],
            "prenhes": c["p"], "taxa": taxa(c["p"], c["p"] + c["v"]),
            "pct_ias": taxa(c["ias"], total),
        })
    return linhas


def _situacao(avs):
    res = Counter(av["resultado"] for av in avs if av["apta"])
    aptas = sum(res.values())
    aguardando = sum(res[f"Aguardando DG R{r}"] for r in RODADAS)
    linhas = [
        ("Prenhez R1", res["Prenhez R1"], "prenhe"),
        ("Prenhez R2", res["Prenhez R2"], "prenhe"),
        ("Prenhez R3", res["Prenhez R3"], "prenhe"),
        ("Prenhez no repasse", res["Prenhez repasse"], "prenhe"),
        ("Aguardando DG", aguardando, "aguardando"),
        ("Vazia, segue para nova rodada", res["Vazia R1"] + res["Vazia R2"], "vazia"),
        ("Vazia após a R3", res["Vazia R3"], "vazia"),
        ("Vazia final", res["Vazia final"], "vazia"),
        ("Perda gestacional", res["Perda gestacional"], "perda"),
        ("Não inseminada", res["Não inseminada"], "pendente"),
    ]
    situacao = [{"nome": n, "matrizes": q, "pct": taxa(q, aptas), "grupo": g}
                for n, q, g in linhas]
    acum = 0
    acumulada = []
    for rotulo, chave in (("Após a R1", "Prenhez R1"), ("Após a R2", "Prenhez R2"),
                          ("Após a R3", "Prenhez R3"), ("Com o repasse", "Prenhez repasse")):
        acum += res[chave]
        acumulada.append({"nome": rotulo, "matrizes": acum, "pct": taxa(acum, aptas)})
    return situacao, acumulada


def _partos_por_mes(pares, tes_av):
    meses = defaultdict(Counter)
    for _m, av in pares:
        d = para_data(av["parto_previsto"])
        if d:
            origem = "repasse" if av["rodada_prenhez"] == "repasse" else "iatf"
            meses[(d.year, d.month)][origem] += 1
    for _te, av in tes_av:
        d = para_data(av["parto_previsto"])
        if d:
            meses[(d.year, d.month)]["te"] += 1
    if not meses:
        return []
    ano, mes = min(meses)
    fim = max(meses)
    total = sum(sum(c.values()) for c in meses.values())
    linhas = []
    acum = 0
    while (ano, mes) <= fim:
        c = meses.get((ano, mes), Counter())
        n = c["iatf"] + c["repasse"] + c["te"]
        acum += n
        linhas.append({
            "mes": f"{ano:04d}-{mes:02d}", "iatf": c["iatf"], "repasse": c["repasse"],
            "te": c["te"], "total": n, "acumulado": acum, "pct": taxa(n, total),
        })
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return linhas


# ── custos ──────────────────────────────────────────────────────────

def custos(est, p, prot, pares, tes_av, semen):
    """Previsto × apropriado × lançado por categoria e indicadores."""
    matrizes = [m for m, _ in pares]
    avs = [av for _, av in pares]
    aspiracoes = est.get("aspiracoes") or []
    precos = {norm(l["touro"]): l["preco_dose"] for l in semen}

    aptas = sum(av["apta"] for av in avs)
    aptas_novilhas = sum(1 for m, av in pares if av["apta"] and _eh_novilha(m.get("categoria")))
    falha = 1 - p["meta_rodada"]
    ias_por_matriz = 1 + falha + falha ** 2
    ias_previstas = aptas * ias_por_matriz
    doadoras = sum(1 for m in matrizes if m.get("doadora"))
    asp_previstas = max(len(aspiracoes), doadoras * p["asp_por_doadora"])
    embrioes_previstos = asp_previstas * p["embrioes_por_asp"]

    total_ias = sum(av["n_ias"] for av in avs)
    dgs_iatf = sum(av["n_ultrassons"] for av in avs) + sum(1 for m in matrizes if m.get("dg_final"))
    dgs_te = sum(1 for te, _ in tes_av if te.get("dg") in ("P", "V"))
    asp_feitas = [a for a in aspiracoes if para_data(a.get("data"))]
    embrioes = sum(_num(a.get("embrioes")) for a in aspiracoes)
    congelados = sum(_num(a.get("congelados")) for a in aspiracoes)
    tem_repasse = any((m.get("touro_repasse") or "").strip() for m in matrizes)

    semen_r1 = sum(l["r1_planejada"] * _num(l["preco_dose"]) for l in semen)
    semen_fiv = sum(l["fiv_planejada"] * _num(l["preco_dose"]) for l in semen)
    prev_semen = semen_r1 * p["doses_ia"] * ias_por_matriz
    if aspiracoes:
        prev_semen += semen_fiv * p["doses_fiv"] / len(aspiracoes) * asp_previstas
    fator_ressinc = falha + falha ** 2
    prev_hormonios = (
        (aptas - aptas_novilhas) * prot["vaca"] * (1 + fator_ressinc)
        + aptas_novilhas * prot["novilha"] * (1 + fator_ressinc)
    )

    ap_semen_iatf = sum(l["usadas_iatf"] * _num(l["preco_dose"]) for l in semen)
    ap_semen_fiv = sum(l["usadas_fiv"] * _num(l["preco_dose"]) for l in semen)
    ap_receptoras = sum(av["custo_receptora"] for _, av in tes_av)

    lancado = Counter()
    for l in est.get("lancamentos") or []:
        lancado[l.get("categoria")] += _num(l.get("total"))

    previsto = {
        "Sêmen": prev_semen,
        "Hormônios e implantes": prev_hormonios,
        "Mão de obra e veterinário": ias_previstas * p["custo_mao_obra_ia"],
        "Material de IA": ias_previstas * p["custo_material_ia"],
        "Ultrassom (DG)": (ias_previstas + embrioes_previstos) * p["custo_dg"],
        "Aspiração (OPU)": asp_previstas * p["custo_opu"],
        "Laboratório FIV": embrioes_previstos * p["custo_fiv_embriao"],
        "Receptoras": embrioes_previstos * (prot["receptora"] + p["custo_inovulacao"]),
        "Touros de repasse": p["custo_repasse"],
        "Frete e outros": p["custo_outros"],
    }
    apropriado = {
        "Sêmen": ap_semen_iatf + ap_semen_fiv,
        "Hormônios e implantes": sum(av["custo_protocolo"] for av in avs),
        "Mão de obra e veterinário": total_ias * p["custo_mao_obra_ia"],
        "Material de IA": total_ias * p["custo_material_ia"],
        "Ultrassom (DG)": (dgs_iatf + dgs_te) * p["custo_dg"],
        "Aspiração (OPU)": len(asp_feitas) * p["custo_opu"],
        "Laboratório FIV": embrioes * p["custo_fiv_embriao"] + congelados * p["custo_congelamento"],
        "Receptoras": ap_receptoras,
        "Touros de repasse": p["custo_repasse"] if tem_repasse else 0.0,
        "Frete e outros": lancado["Frete e outros"],
    }
    tot_ap = sum(apropriado.values())
    categorias = [{
        "categoria": c,
        "previsto": previsto[c],
        "apropriado": apropriado[c],
        "lancado": lancado[c],
        "diferenca": lancado[c] - apropriado[c],
        "pct_apropriado": taxa(apropriado[c], tot_ap),
        "base": BASE_APROPRIADO[c],
    } for c in CATEGORIAS_CUSTO]
    fora = sum(v for k, v in lancado.items() if k not in CATEGORIAS_CUSTO)
    total = {
        "categoria": "Total",
        "previsto": sum(previsto.values()),
        "apropriado": tot_ap,
        "lancado": sum(lancado.values()),
        "diferenca": sum(lancado.values()) - tot_ap,
    }

    prenhes_iatf = sum(av["prenhe_iatf"] for av in avs)
    prenhes_repasse = sum(1 for av in avs if av["resultado"] == "Prenhez repasse")
    prenhes_te = sum(1 for _, av in tes_av if av["status"] == "Prenha")
    prenhezes = prenhes_iatf + prenhes_repasse + prenhes_te
    custo_iatf = (
        ap_semen_iatf + apropriado["Hormônios e implantes"]
        + apropriado["Mão de obra e veterinário"] + apropriado["Material de IA"]
        + dgs_iatf * p["custo_dg"] + apropriado["Touros de repasse"]
    )
    custo_te = (
        ap_semen_fiv + apropriado["Aspiração (OPU)"] + apropriado["Laboratório FIV"]
        + ap_receptoras + dgs_te * p["custo_dg"]
    )
    precos_unitarios = ["custo_mao_obra_ia", "custo_material_ia", "custo_dg", "custo_opu",
                        "custo_fiv_embriao", "custo_congelamento", "custo_inovulacao",
                        "custo_repasse", "custo_outros"]
    return {
        "categorias": categorias,
        "total": total,
        "lancado_fora_das_categorias": fora,
        "premissas": {
            "aptas": aptas, "ias_por_matriz": ias_por_matriz,
            "ias_previstas": ias_previstas, "doadoras": doadoras,
            "aspiracoes_previstas": asp_previstas,
            "embrioes_previstos": embrioes_previstos,
        },
        "indicadores": {
            "total_ias": total_ias,
            "prenhes_iatf": prenhes_iatf,
            "prenhes_repasse": prenhes_repasse,
            "prenhes_te": prenhes_te,
            "prenhezes": prenhezes,
            "custo_iatf": custo_iatf,
            "custo_te": custo_te,
            "custo_por_ia": taxa(custo_iatf, total_ias),
            "custo_prenhez_iatf": taxa(custo_iatf, prenhes_iatf + prenhes_repasse),
            "custo_prenhez_te": taxa(custo_te, prenhes_te),
            "custo_prenhez_apropriado": taxa(tot_ap, prenhezes),
            "custo_prenhez_lancado": taxa(total["lancado"], prenhezes),
            "custo_semen_por_ia": taxa(ap_semen_iatf, total_ias),
            "custo_protocolo_por_ia": taxa(apropriado["Hormônios e implantes"], total_ias),
        },
        "precos_pendentes": {
            "unitarios_sem_valor": [PARAMETROS[k][1] for k in precos_unitarios if not p[k]],
            "touros_sem_preco": [l["touro"] for l in semen
                                 if l["preco_dose"] is None and (l["usadas_iatf"] + l["usadas_fiv"]) > 0],
            "protocolo_sem_preco": prot["sem_preco"],
        },
    }


# ── agenda ──────────────────────────────────────────────────────────

def _quando(d, hoje):
    dias = (d - hoje).days
    if dias < 0:
        return "Passou"
    if dias == 0:
        return "Hoje"
    if dias == 1:
        return "Amanhã"
    return f"Em {dias} dias"


def agenda(est, p, tes_av, hoje):
    """Todos os manejos em ordem de data.

    Sai das IAs já lançadas (ressincronização e DG contados a partir da
    data real da IA) e do D0 planejado dos lotes ainda não inseminados.
    """
    d8, d10 = int(p["dias_d8"]), int(p["dias_iatf"])
    ressinc, dg = int(p["dias_ressinc"]), int(p["dias_dg"])
    cio_ini, cio_fim = int(p["dias_cio_ini"]), int(p["dias_cio_fim"])
    eventos = []

    def add(d, lote, manejo, animais, tipo, ate=None):
        if d and animais:
            eventos.append({"data": d, "lote": lote, "manejo": manejo,
                            "animais": animais, "tipo": tipo, "ate": ate})

    aptas = [m for m in est.get("matrizes") or []
             if (m.get("situacao") or "Apta") == "Apta"]

    # Lotes com D0 planejado e fêmeas ainda sem IA na R1
    sem_r1 = Counter(norm(m.get("lote")) for m in aptas if not _ia(m, 1))
    for lote in est.get("lotes") or []:
        d0 = para_data(lote.get("d0_r1"))
        n = sem_r1[norm(lote.get("nome"))]
        add(d0, lote["nome"], f"R1 D0: {p['desc_d0']}", n, "d0")
        if d0:
            add(d0 + timedelta(days=d8), lote["nome"], f"R1 D8: {p['desc_d8']}", n, "d8")
            add(d0 + timedelta(days=d10), lote["nome"], f"R1 IATF: {p['desc_iatf']}", n, "ia")

    # A partir das IAs reais
    grupos = defaultdict(lambda: Counter())
    for m in aptas:
        for r in RODADAS:
            ia = _ia(m, r)
            d = para_data((ia or {}).get("data_ia"))
            if not d:
                continue
            c = grupos[(m.get("lote") or "(sem lote)", r, d)]
            if not ia.get("dg"):
                c["pendente"] += 1
            segue = (
                r < 3 and ia.get("dg") != "P" and not _ia(m, r + 1)
                and not m.get("dg_final") and not (m.get("touro_repasse") or "").strip()
            )
            if segue:
                c["ressinc"] += 1
    for (lote, r, d), c in grupos.items():
        add(d + timedelta(days=dg), lote, f"R{r} DG: {p['desc_dg']}", c["pendente"], "dg")
        if cio_fim >= cio_ini > 0:
            fim = d + timedelta(days=cio_fim)
            add(d + timedelta(days=cio_ini), lote,
                f"R{r} cio de retorno: observar até {fim.strftime('%d/%m')}; "
                "quem voltar ao cio está vazia",
                c["pendente"], "cio", ate=fim)
        if c["ressinc"]:
            d0 = d + timedelta(days=ressinc)
            add(d0, lote, f"R{r + 1} D0 (ressincronização): {p['desc_d0']}", c["ressinc"], "d0")
            add(d0 + timedelta(days=d8), lote,
                f"R{r + 1} D8: {p['desc_d8']} (só as vazias no DG)", c["ressinc"], "d8")
            add(d0 + timedelta(days=d10), lote,
                f"R{r + 1} IATF: {p['desc_iatf']} (só as vazias no DG)", c["ressinc"], "ia")

    # TE
    asp = Counter(para_data(a.get("data")) for a in est.get("aspiracoes") or [])
    for d, n in asp.items():
        add(d, "Doadoras", "Aspiração (OPU)", n, "opu")
    transferidas = defaultdict(list)
    for te, _ in tes_av:
        transferidas[te.get("receptora_id")].append(para_data(te.get("data_te")))
    rec_d0 = Counter()
    rec_te = Counter()
    for r in est.get("receptoras") or []:
        d0 = para_data(r.get("d0_protocolo"))
        if not d0 or (r.get("situacao") or "Apta") != "Apta":
            continue
        rec_d0[d0] += 1
        ja = any(d and d >= d0 for d in transferidas.get(r.get("id"), []))
        if not ja:
            rec_te[d0 + timedelta(days=int(p["dias_d0_te"]))] += 1
    for d, n in rec_d0.items():
        add(d, "Receptoras", "D0 do protocolo das receptoras", n, "d0")
    for d, n in rec_te.items():
        add(d, "Receptoras", "TE prevista (inovulação)", n, "te")
    dg_te = Counter(para_data(av["dg_previsto"]) for _, av in tes_av if av["dg_previsto"])
    for d, n in dg_te.items():
        add(d, "Receptoras", "DG das receptoras: ultrassom", n, "dg")

    eventos.sort(key=lambda e: (e["data"], e["lote"], e["manejo"]))
    for e in eventos:
        e["dias"] = (e["data"] - hoje).days
        e["quando"] = _quando(e["data"], hoje)
        ate = e.pop("ate")
        if ate and e["data"] < hoje <= ate:      # janela de observação já aberta
            e["dias"], e["quando"] = 0, "Em andamento"
        e["data"] = iso(e["data"])
    return eventos


def calendario_lotes(est, p, pares):
    """Calendário planejado por lote (a partir do D0 da R1) e o realizado."""
    d8, d10 = int(p["dias_d8"]), int(p["dias_iatf"])
    ressinc, dg = int(p["dias_ressinc"]), int(p["dias_dg"])
    por_lote = defaultdict(list)
    for m, av in pares:
        por_lote[norm(m.get("lote"))].append((m, av))
    cadastrados = list(est.get("lotes") or [])
    conhecidos = {norm(l["nome"]) for l in cadastrados}
    extras = sorted({(m.get("lote") or "").strip() for m, _ in pares
                     if (m.get("lote") or "").strip() and norm(m.get("lote")) not in conhecidos})
    linhas = []
    for lote in cadastrados + [{"id": None, "nome": n, "d0_r1": None} for n in extras]:
        membros = por_lote.get(norm(lote["nome"]), [])
        d0 = para_data(lote.get("d0_r1"))
        rodadas = []
        for r in RODADAS:
            plano = None
            if d0:
                ini = d0 + timedelta(days=(r - 1) * (d10 + ressinc))
                iatf = ini + timedelta(days=d10)
                plano = {"d0": iso(ini), "d8": iso(ini + timedelta(days=d8)),
                         "iatf": iso(iatf), "dg": iso(iatf + timedelta(days=dg))}
            ias = [_ia(m, r) for m, _ in membros]
            ias = [i for i in ias if i]
            n_p = sum(1 for i in ias if i.get("dg") == "P")
            n_v = sum(1 for i in ias if i.get("dg") == "V")
            datas = sorted({i["data_ia"] for i in ias if i.get("data_ia")})
            rodadas.append({
                "rodada": r, "plano": plano, "inseminadas": len(ias),
                "prenhes": n_p, "taxa": taxa(n_p, n_p + n_v),
                "datas_ia": datas,
            })
        aptas = sum(av["apta"] for _, av in membros)
        linhas.append({
            "id": lote.get("id"), "nome": lote["nome"], "d0_r1": lote.get("d0_r1"),
            "matrizes": len(membros), "aptas": aptas, "rodadas": rodadas,
            "acumulada_iatf": taxa(sum(av["prenhe_iatf"] for _, av in membros), aptas),
        })
    return linhas


# ── visão geral ─────────────────────────────────────────────────────

def avaliar(est, hoje=None):
    """Avalia a estação inteira uma vez; base de todas as telas."""
    hoje = hoje or hoje_local()
    p = params_completos(est.get("params"))
    prot = custo_protocolo(est.get("protocolo"))
    precos = {norm(s.get("touro")): s.get("preco_dose") for s in est.get("semen") or []}
    pares = [(m, avaliar_matriz(m, p, precos, prot, hoje))
             for m in est.get("matrizes") or []]
    tes_av = [(t, avaliar_te(t, p, prot, hoje)) for t in est.get("tes") or []]
    semen = tabela_semen(est, p, tes_av)
    return {"hoje": hoje, "p": p, "prot": prot, "precos": precos,
            "pares": pares, "tes_av": tes_av, "semen": semen}


def resumo(est, hoje=None):
    """Tudo o que o dashboard mostra."""
    ctx = avaliar(est, hoje)
    hoje, p, prot = ctx["hoje"], ctx["p"], ctx["prot"]
    pares, tes_av, semen = ctx["pares"], ctx["tes_av"], ctx["semen"]
    matrizes = [m for m, _ in pares]
    avs = [av for _, av in pares]
    tes = [t for t, _ in tes_av]

    rodadas = _rodadas(matrizes, tes, p)
    por_chave = {l["chave"]: l for l in rodadas}
    situacao, acumulada = _situacao(avs)
    custo = custos(est, p, prot, pares, tes_av, semen)
    asp_av = avaliar_aspiracoes(est, p, prot, ctx["precos"], tes_av)

    aptas = sum(av["apta"] for av in avs)
    prenhes = sum(av["prenhe_final"] for av in avs)
    prenhes_iatf = sum(av["prenhe_iatf"] for av in avs)
    total_ias = sum(av["n_ias"] for av in avs)
    resultados = Counter(av["resultado"] for av in avs)
    congelados = int(sum(_num(a.get("congelados")) for a in est.get("aspiracoes") or []))
    eventos = agenda(est, p, tes_av, hoje)

    kpis = {
        "matrizes": len(matrizes),
        "aptas": aptas,
        "inseminadas_r1": por_chave["r1"]["expostas"],
        "pct_inseminadas_r1": taxa(por_chave["r1"]["expostas"], aptas),
        "taxa_r1": por_chave["r1"]["taxa"],
        "taxa_r2": por_chave["r2"]["taxa"],
        "taxa_r3": por_chave["r3"]["taxa"],
        "taxa_iatf": por_chave["iatf"]["taxa"],
        "acumulada": taxa(prenhes, aptas),
        "prenhes": prenhes,
        "prenhes_iatf": prenhes_iatf,
        "vazias": sum(resultados[k] for k in ("Vazia R1", "Vazia R2", "Vazia R3", "Vazia final")),
        "aguardando_dg": sum(por_chave[k]["aguardando"] for k in ("r1", "r2", "r3", "repasse")),
        "dg_atrasados": sum(1 for av in avs if av["alerta"] == "DG atrasado"),
        "nao_inseminadas": resultados["Não inseminada"],
        "total_ias": total_ias,
        "doses": sum(av["doses"] for av in avs),
        "servicos_por_concepcao": taxa(total_ias, prenhes_iatf),
        "perdas": resultados["Perda gestacional"],
        "perdas_te": sum(1 for _, av in tes_av if av["status"] == "Perda"),
        "aspiracoes": sum(1 for a in asp_av if a["feita"]),
        "embrioes": int(sum(_num(a.get("embrioes")) for a in asp_av)),
        "tes": len(tes),
        "taxa_te": por_chave["te"]["taxa"],
        "prenhes_te": custo["indicadores"]["prenhes_te"],
        "dg_te_atrasados": sum(1 for _, av in tes_av if av["status"] == "DG atrasado"),
        "congelados_estacao": congelados,
        "estoque_embrioes": est.get("estoque_embrioes"),
        "custo_apropriado": custo["total"]["apropriado"],
        "custo_lancado": custo["total"]["lancado"],
        "custo_previsto": custo["total"]["previsto"],
        "custo_prenhez": custo["indicadores"]["custo_prenhez_apropriado"],
        "custo_prenhez_lancado": custo["indicadores"]["custo_prenhez_lancado"],
        "custo_por_ia": custo["indicadores"]["custo_por_ia"],
        "custo_protocolo_vaca": prot["vaca"],
        "custo_protocolo_novilha": prot["novilha"],
        "custo_protocolo_receptora": prot["receptora"],
        "custo_semen_por_ia": custo["indicadores"]["custo_semen_por_ia"],
    }
    lotes_ordem = [l["nome"] for l in est.get("lotes") or []]
    por_categoria, total_categoria = _por_grupo(pares, "categoria", ORDEM_CATEGORIAS)
    por_lote, total_lote = _por_grupo(pares, "lote", lotes_ordem)
    return {
        "hoje": iso(hoje),
        "estacao": est.get("estacao"),
        "metas": {k: p[k] for k in ("meta_rodada", "meta_iatf", "meta_final", "meta_te")},
        "kpis": kpis,
        "rodadas": rodadas,
        "situacao": situacao,
        "acumulada": acumulada,
        "por_categoria": por_categoria, "total_categoria": total_categoria,
        "por_lote": por_lote, "total_lote": total_lote,
        "por_inseminador": _por_inseminador(matrizes, p["inseminador_padrao"]),
        "por_tipo": _por_tipo(matrizes),
        "semen": [l for l in semen if l["usadas_iatf"] or l["usadas_fiv"] or l["compradas"]
                  or l["plano_principal"] or l["estoque_inicial"]],
        "semen_total": totais_semen(semen),
        "custos": custo,
        "partos": _partos_por_mes(pares, tes_av),
        "proximos": [e for e in eventos if e["dias"] >= 0][:10],
        "te_doadoras": te_por_doadora(asp_av, tes_av),
    }
