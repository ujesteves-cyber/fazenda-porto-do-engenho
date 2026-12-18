"""Importa a planilha de controle da estação (Estacao_AAAA-AAAA.xlsx).

`ler_planilha` devolve os dados em dicts mais uma lista de avisos sobre
o que foi interpretado ou parece errado; `gravar` substitui a estação no
banco. Só os campos digitados são lidos — tudo que é fórmula na planilha
é recalculado pelo app.
"""
import math
import re
import warnings
from datetime import date, datetime

import openpyxl

from estacao import calculo
from estacao.dados import CORRECOES_LOTE, ErroDados

ABAS_OBRIGATORIAS = ["IATF", "Parâmetros"]

# rótulo da aba Parâmetros (início do texto) -> chave do app
ROTULOS_PARAMETROS = [
    ("meta de prenhez por rodada", "meta_rodada"),
    ("meta de prenhez acumulada", "meta_iatf"),
    ("meta de prenhez final", "meta_final"),
    ("meta de prenhez na te", "meta_te"),
    ("do d0 até a retirada", "dias_d8"),
    ("do d0 até a iatf", "dias_iatf"),
    ("da iatf até o d0", "dias_ressinc"),
    ("da iatf até o dg", "dias_dg"),
    ("gestação", "gestacao"),
    ("idade do embrião", "idade_embriao"),
    ("do d0 da receptora", "dias_d0_te"),
    ("da te até o dg", "dias_te_dg"),
    ("dpp mínimo", "dpp_minimo"),
    ("doses de sêmen por ia", "doses_ia"),
    ("doses de sêmen por touro", "doses_fiv"),
    ("margem de doses", "margem_doses"),
    ("aspirações planejadas", "asp_por_doadora"),
    ("embriões esperados", "embrioes_por_asp"),
    ("mão de obra", "custo_mao_obra_ia"),
    ("material de ia", "custo_material_ia"),
    ("ultrassom", "custo_dg"),
    ("aspiração (opu)", "custo_opu"),
    ("produção fiv", "custo_fiv_embriao"),
    ("congelamento", "custo_congelamento"),
    ("inovulação", "custo_inovulacao"),
    ("touros de repasse", "custo_repasse"),
    ("outros custos", "custo_outros"),
]
ROTULOS_DESCRICAO = {"d0": "desc_d0", "d8": "desc_d8", "iatf": "desc_iatf", "dg": "desc_dg"}


def _txt(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s or s.startswith("#"):  # erro de fórmula do Excel (#VALUE!, #N/A)
        return None
    return s


def _maiusc(v):
    s = _txt(v)
    return " ".join(s.upper().split()) if s else None


def _num(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return v if math.isfinite(v) else None
    if not isinstance(v, str):      # data ou hora digitada numa coluna de número
        return None
    try:
        n = float(v.replace(".", "").replace(",", ".")) if "," in v else float(v)
    except ValueError:
        return None
    return n if math.isfinite(n) else None


def _data(v):
    """-> (iso | None, interpretada_de_texto: bool, ilegivel: bool)."""
    if v is None or v == "":
        return None, False, False
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        if not calculo.ano_plausivel(v):
            return None, False, True
        return v.isoformat(), False, False
    s = str(v).strip()
    if not s:
        return None, False, False
    digitos = re.sub(r"\D", "", s)
    iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ].*)?", s)
    m = re.fullmatch(r"(\d{1,2})\D+(\d{1,2})\D+(\d{2,4})", s)
    try:
        if iso:
            ano, mes, dia = int(iso.group(1)), int(iso.group(2)), int(iso.group(3))
        elif m:
            dia, mes, ano = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if len(m.group(3)) == 2:
                ano += 2000
        elif len(digitos) == 8:
            dia, mes, ano = int(digitos[:2]), int(digitos[2:4]), int(digitos[4:])
        else:
            return None, False, True
        d = date(ano, mes, dia)
    except ValueError:
        return None, False, True
    if not calculo.ano_plausivel(d):
        return None, False, True
    return d.isoformat(), True, False


def _linhas(ws, coluna_chave, rotulo):
    """Acha a linha de cabeçalho (rótulo na coluna-chave) e devolve as seguintes."""
    linhas = list(ws.iter_rows(values_only=True))
    for i, linha in enumerate(linhas[:15]):
        celula = linha[coluna_chave] if len(linha) > coluna_chave else None
        if _txt(celula) and _txt(celula).lower().startswith(rotulo.lower()):
            return [(i + 2 + j, l) for j, l in enumerate(linhas[i + 1:])]
    raise ErroDados(
        f"Aba \"{ws.title}\": não achei o cabeçalho \"{rotulo}\". "
        "A planilha está no formato da estação?")


def _col(linha, i):
    return linha[i] if len(linha) > i else None


class _Leitor:
    def __init__(self, wb):
        self.wb = wb
        self.avisos = []
        self.lotes_corrigidos = set()

    def lote(self, v):
        """Nome do lote, com os erros de digitação conhecidos corrigidos."""
        nome = _maiusc(v)
        if nome in CORRECOES_LOTE:
            self.lotes_corrigidos.add(nome)
            return CORRECOES_LOTE[nome]
        return nome

    def aviso(self, aba, ref, msg):
        self.avisos.append({"aba": aba, "ref": ref, "msg": msg})

    def data(self, v, aba, ref, campo):
        valor, de_texto, ilegivel = _data(v)
        if ilegivel:
            mostrado = v.strftime("%d/%m/%Y") if isinstance(v, (date, datetime)) else v
            self.aviso(aba, ref, f"{campo}: \"{mostrado}\" não é uma data válida e foi ignorada.")
        elif de_texto:
            d = calculo.para_data(valor)
            self.aviso(aba, ref, f"{campo}: \"{v}\" estava como texto e foi lida como "
                                 f"{d.strftime('%d/%m/%Y')}.")
        return valor

    def aba(self, nome):
        return self.wb[nome] if nome in self.wb.sheetnames else None


def _nome_estacao(wb):
    for aba in ("Parâmetros", "Dashboard", "Leia-me"):
        if aba not in wb.sheetnames:
            continue
        for linha in wb[aba].iter_rows(min_row=1, max_row=3, values_only=True):
            for celula in linha:
                m = re.search(r"(\d{4})\s*/\s*(\d{4})", str(celula or ""))
                if m:
                    return f"{m.group(1)}/{m.group(2)}"
    return None


def _ler_parametros(lt):
    ws = lt.aba("Parâmetros")
    params = {}
    for linha in ws.iter_rows(values_only=True):
        rotulo = (_txt(_col(linha, 0)) or "").lower()
        valor = _col(linha, 1)
        if not rotulo or valor in (None, ""):
            continue
        if rotulo in ROTULOS_DESCRICAO:
            params[ROTULOS_DESCRICAO[rotulo]] = str(valor).strip()
            continue
        for prefixo, chave in ROTULOS_PARAMETROS:
            if rotulo.startswith(prefixo):
                n = _num(valor)
                if n is not None:
                    params[chave] = n
                break
    return params


def _ler_iatf(lt, janela):
    ws = lt.aba("IATF")
    matrizes, vistos = [], set()
    for n_linha, l in _linhas(ws, 0, "Brinco"):
        brinco = _txt(_col(l, 0))
        if not brinco:
            continue
        if calculo.norm(brinco) in vistos:
            lt.aviso("IATF", brinco, f"Brinco repetido na linha {n_linha}; só a primeira foi importada.")
            continue
        vistos.add(calculo.norm(brinco))

        situacao = _txt(_col(l, 9)) or "Apta"
        if situacao not in calculo.SITUACOES_MATRIZ:
            lt.aviso("IATF", brinco, f"Situação \"{situacao}\" não está na lista padrão.")
        ias = {}
        anterior = None
        for rodada, base in ((1, 12), (2, 16), (3, 20)):
            data_ia = lt.data(_col(l, base), "IATF", brinco, f"Data IA R{rodada}")
            touro = _maiusc(_col(l, base + 1))
            dg = (_txt(_col(l, base + 3)) or "").upper() or None
            if dg not in (None, "P", "V"):
                lt.aviso("IATF", brinco, f"DG R{rodada} \"{dg}\" ignorado (use P ou V).")
                dg = None
            if not data_ia:
                if dg:
                    lt.aviso("IATF", brinco, f"DG R{rodada} sem data de IA: ignorado.")
                continue
            d = calculo.para_data(data_ia)
            if janela and not (janela[0] <= d <= janela[1]):
                lt.aviso("IATF", brinco, f"Data IA R{rodada} {d.strftime('%d/%m/%Y')} está fora "
                                         "da estação. Confira e corrija no app.")
            elif anterior and d <= anterior:
                lt.aviso("IATF", brinco, f"Data IA R{rodada} {d.strftime('%d/%m/%Y')} não é "
                                         "posterior à rodada anterior.")
            anterior = d
            if not touro:
                lt.aviso("IATF", brinco, f"IA R{rodada} sem touro.")
            ias[rodada] = {"data_ia": data_ia, "touro": touro,
                           "inseminador": _txt(_col(l, base + 2)), "dg": dg}

        dg_final = (_txt(_col(l, 25)) or "").upper() or None
        if dg_final not in (None, "P", "V"):
            dg_final = None
        matrizes.append({
            "brinco": brinco,
            "animal": _txt(_col(l, 1)),
            "data_nasc": lt.data(_col(l, 2), "IATF", brinco, "Nascimento"),
            "categoria": _maiusc(_col(l, 3)),
            "lote": lt.lote(_col(l, 4)),
            "doadora": 1 if (_txt(_col(l, 5)) or "").upper() == "S" or situacao == "Doadora (FIV)" else 0,
            "semen_principal": _maiusc(_col(l, 6)),
            "semen_reserva": _maiusc(_col(l, 7)),
            "semen_doadora2": _maiusc(_col(l, 8)),
            "touro_previsto": None if 1 in ias else _maiusc(_col(l, 13)),
            "situacao": situacao,
            "data_parto": lt.data(_col(l, 10), "IATF", brinco, "Data do parto"),
            "ecc_d0": _num(_col(l, 11)),
            "touro_repasse": _maiusc(_col(l, 24)),
            "dg_final": dg_final,
            "concepcao_repasse": lt.data(_col(l, 26), "IATF", brinco, "Concepção repasse"),
            "perda_gestacional": 1 if (_txt(_col(l, 27)) or "").upper() == "S" else 0,
            "ias": ias,
        })
    return matrizes


def _ler_lotes(lt, matrizes):
    lotes, vistos = [], set()
    ws = lt.aba("Rodadas")
    if ws is not None:
        for _n, l in _linhas(ws, 0, "Lote IATF"):
            nome = lt.lote(_col(l, 0))
            if nome and nome.startswith("TOTAL"):
                break  # abaixo do total só há linhas de conferência
            if not nome or nome in vistos:
                continue
            vistos.add(nome)
            lotes.append({"nome": nome,
                          "d0_r1": lt.data(_col(l, 2), "Rodadas", nome, "D0 da R1")})
    for m in matrizes:
        if m["lote"] and m["lote"] not in vistos:
            vistos.add(m["lote"])
            lotes.append({"nome": m["lote"], "d0_r1": None})
    return lotes


def _ler_semen(lt):
    ws = lt.aba("Sêmen")
    out, vistos = [], set()
    if ws is None:
        return out
    for _n, l in _linhas(ws, 0, "Touro"):
        touro = _maiusc(_col(l, 0))
        if not touro or touro == "TOTAL" or touro in vistos:
            continue
        vistos.add(touro)
        out.append({
            "touro": touro, "origem": _txt(_col(l, 1)),
            "estoque_inicial": _num(_col(l, 6)) or 0,
            "preco_dose": _num(_col(l, 13)),
            "fonte_preco": _txt(_col(l, 21)),
        })
    return out


def _ler_protocolo(lt):
    ws = lt.aba("Protocolo")
    out = []
    if ws is None:
        return out
    for _n, l in _linhas(ws, 0, "Produto"):
        produto = _txt(_col(l, 0))
        if not produto:
            continue
        if produto.lower().startswith(("custo por animal", "produtos sem", "protocolo")):
            break
        out.append({
            "produto": produto, "papel": _txt(_col(l, 1)),
            "conteudo": _num(_col(l, 2)) or 1, "medida": _txt(_col(l, 3)),
            "preco_emb": _num(_col(l, 4)),
            "dose_vaca": _num(_col(l, 6)) or 0, "dose_novilha": _num(_col(l, 7)) or 0,
            "dose_receptora": _num(_col(l, 8)) or 0, "usos": _num(_col(l, 9)) or 1,
        })
    return out


def _ler_lancamentos(lt):
    ws = lt.aba("Lançamentos")
    out = []
    if ws is None:
        return out
    for n_linha, l in _linhas(ws, 0, "Data"):
        categoria = _txt(_col(l, 1))
        qtd, unit, total = _num(_col(l, 6)), _num(_col(l, 7)), _num(_col(l, 8))
        if total is None and qtd is not None and unit is not None:
            total = qtd * unit
        ref = f"linha {n_linha}"
        if not categoria:
            if total:     # linha de total ou nota incompleta: não dá para saber onde lançar
                lt.aviso("Lançamentos", ref, f"Linha de R$ {total:,.2f} sem categoria: ignorada. "
                                             "Se for uma nota, lance no app.")
            continue
        if categoria not in calculo.CATEGORIAS_CUSTO:
            lt.aviso("Lançamentos", ref, f"Categoria \"{categoria}\" não está na lista; "
                                         "o valor não entra em nenhuma categoria de custo.")
        out.append({
            "data": lt.data(_col(l, 0), "Lançamentos", ref, "Data"),
            "categoria": categoria,
            "etapa": _txt(_col(l, 2)), "descricao": _txt(_col(l, 3)),
            "fornecedor": _txt(_col(l, 4)), "nota": _txt(_col(l, 5)),
            "quantidade": qtd, "valor_unit": unit, "total": total or 0,
            "pagamento": _txt(_col(l, 9)),
        })
    return out


def _ler_receptoras(lt):
    ws = lt.aba("Receptoras")
    out, vistos = [], set()
    if ws is None:
        return out
    for _n, l in _linhas(ws, 0, "Brinco"):
        brinco = _txt(_col(l, 0))
        if not brinco or calculo.norm(brinco) in vistos:
            continue
        vistos.add(calculo.norm(brinco))
        out.append({
            "brinco": brinco, "animal": _txt(_col(l, 1)),
            "categoria": _maiusc(_col(l, 2)), "lote": lt.lote(_col(l, 3)),
            "data_nasc": lt.data(_col(l, 4), "Receptoras", brinco, "Nascimento"),
            "situacao": _txt(_col(l, 5)) or "Apta",
            "d0_protocolo": lt.data(_col(l, 6), "Receptoras", brinco, "D0 do protocolo"),
            "obs": _txt(_col(l, 12)),
        })
    return out


def _ler_aspiracoes(lt):
    ws = lt.aba("TE Aspirações")
    out, vistas = [], set()
    if ws is None:
        return out
    for n_linha, l in _linhas(ws, 0, "Sessão"):
        sessao, doadora = _txt(_col(l, 0)), _txt(_col(l, 2))
        if not sessao or not doadora:
            continue
        if sessao in vistas:
            lt.aviso("TE Aspirações", sessao, f"Sessão repetida na linha {n_linha}; "
                                              "só a primeira foi importada.")
            continue
        vistas.add(sessao)

        def inteiro(i):
            n = _num(_col(l, i))
            return int(n) if n is not None else None

        out.append({
            "sessao": sessao,
            "data": lt.data(_col(l, 1), "TE Aspirações", sessao, "Data da aspiração"),
            "doadora": doadora, "animal": _txt(_col(l, 3)),
            "touro1": _maiusc(_col(l, 4)), "touro2": _maiusc(_col(l, 5)),
            "touro3": _maiusc(_col(l, 6)), "laboratorio": _txt(_col(l, 7)),
            "oocitos_totais": inteiro(8), "oocitos_viaveis": inteiro(9),
            "embrioes": inteiro(10), "congelados": inteiro(13),
            "obs": _txt(_col(l, 20)),
        })
    return out


def _ler_tes(lt, receptoras, aspiracoes):
    ws = lt.aba("TE Transferências")
    out = []
    if ws is None:
        return out
    brincos = {calculo.norm(r["brinco"]) for r in receptoras}
    sessoes = {a["sessao"]: a for a in aspiracoes}
    congelados = 0
    for n_linha, l in _linhas(ws, 0, "Data da TE"):
        ref = f"linha {n_linha}"
        receptora = _txt(_col(l, 1))
        data_te = lt.data(_col(l, 0), "TE Transferências", ref, "Data da TE")
        if not data_te or not receptora:
            continue
        if calculo.norm(receptora) not in brincos:
            lt.aviso("TE Transferências", ref,
                     f"Receptora {receptora} não está na aba Receptoras: TE ignorada.")
            continue
        sessao = _txt(_col(l, 2))
        asp = sessoes.get(sessao)
        touros = [t for t in ((asp or {}).get("touro1"), (asp or {}).get("touro2"),
                              (asp or {}).get("touro3")) if t]
        touro = _maiusc(_col(l, 4)) or (touros[0] if len(touros) == 1 else None)
        touro = touro or _maiusc(_col(l, 5))
        dg = (_txt(_col(l, 9)) or "").upper() or None
        sexagem = (_txt(_col(l, 10)) or "").upper()[:1]
        tipo = "Congelado" if (_txt(_col(l, 6)) or "").lower().startswith("cong") else "Fresco"
        congelados += tipo == "Congelado"
        out.append({
            "data_te": data_te, "receptora": receptora, "sessao": sessao if asp else None,
            "tipo": tipo,
            "doadora": (asp or {}).get("doadora") or _txt(_col(l, 3)), "touro": touro,
            "grau": _txt(_col(l, 7)), "cl": _txt(_col(l, 8)),
            "dg": dg if dg in ("P", "V") else None,
            "sexagem": sexagem if sexagem in ("M", "F") else None,
            "perda": 1 if (_txt(_col(l, 11)) or "").upper() == "S" else 0,
        })
    if congelados:
        lt.aviso("TE Transferências", "congelados",
                 f"{congelados} TE(s) de embrião congelado importada(s) sem baixa no Estoque de "
                 "Embriões. Para dar baixa, edite a TE no app e escolha o lote.")
    return out


def ler_planilha(arquivo):
    """Lê o .xlsx (caminho ou arquivo aberto) e devolve os dados + avisos."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            wb = openpyxl.load_workbook(arquivo, data_only=True, read_only=False)
    except Exception:
        raise ErroDados("Não consegui abrir o arquivo. Envie a planilha da estação em .xlsx.")
    faltando = [a for a in ABAS_OBRIGATORIAS if a not in wb.sheetnames]
    if faltando:
        raise ErroDados("A planilha não tem a(s) aba(s): " + ", ".join(faltando) + ".")

    lt = _Leitor(wb)
    nome = _nome_estacao(wb)
    janela = None
    if nome:
        ano = int(nome[:4])
        janela = (date(ano, 7, 1), date(ano + 1, 6, 30))

    matrizes = _ler_iatf(lt, janela)
    if not matrizes:
        raise ErroDados("A aba IATF não tem nenhuma matriz.")
    semen = _ler_semen(lt)
    receptoras = _ler_receptoras(lt)
    aspiracoes = _ler_aspiracoes(lt)

    cadastrados = {s["touro"] for s in semen}
    fora = sorted({ia["touro"] for m in matrizes for ia in m["ias"].values()
                   if ia["touro"] and ia["touro"] not in cadastrados})
    for touro in fora:
        lt.aviso("Sêmen", touro, "Touro usado em IA mas ausente da aba Sêmen "
                                 "(sem preço por dose; cadastre no app).")

    lotes = _ler_lotes(lt, matrizes)
    for errado in sorted(lt.lotes_corrigidos):
        lt.aviso("Rodadas", errado, f"Lote \"{errado}\" importado como "
                                    f"{CORRECOES_LOTE[errado]} (nome corrigido).")
    return {
        "nome": nome,
        "parametros": _ler_parametros(lt),
        "lotes": lotes,
        "matrizes": matrizes,
        "semen": semen,
        "protocolo": _ler_protocolo(lt),
        "lancamentos": _ler_lancamentos(lt),
        "receptoras": receptoras,
        "aspiracoes": aspiracoes,
        "tes": _ler_tes(lt, receptoras, aspiracoes),
        "avisos": lt.avisos,
    }


def contagens(dados):
    ias = [ia for m in dados["matrizes"] for ia in m["ias"].values()]
    return {
        "matrizes": len(dados["matrizes"]),
        "doadoras": sum(1 for m in dados["matrizes"] if m["doadora"]),
        "ias": len(ias),
        "dgs": sum(1 for ia in ias if ia["dg"]),
        "lotes": len(dados["lotes"]),
        "touros": len(dados["semen"]),
        "produtos_protocolo": len(dados["protocolo"]),
        "notas": len(dados["lancamentos"]),
        "total_notas": sum(l["total"] for l in dados["lancamentos"]),
        "receptoras": len(dados["receptoras"]),
        "aspiracoes": len(dados["aspiracoes"]),
        "tes": len(dados["tes"]),
        "parametros": len(dados["parametros"]),
    }


TABELAS_DA_ESTACAO = [
    "estacao_tes", "estacao_aspiracoes", "estacao_receptoras", "estacao_lancamentos",
    "estacao_protocolo", "estacao_semen", "estacao_matrizes", "estacao_lotes",
    "estacao_parametros",
]


def gravar(db, dados, nome=None, usuario_id=None):
    """Substitui os dados da estação pelos da planilha. Devolve o id.

    Quem chama faz o commit (ou rollback, se der erro).
    """
    nome = (nome or dados.get("nome") or "").strip()
    if not nome:
        raise ErroDados("Não identifiquei a estação na planilha. Informe o nome (ex.: 2026/2027).")
    row = db.execute("SELECT id FROM estacoes WHERE nome=?", (nome,)).fetchone()
    if row:
        estacao_id = row["id"]
        preso = db.execute(
            "SELECT COUNT(*) FROM estacao_tes WHERE estacao_id=? AND embriao_movimento_id IS NOT NULL",
            (estacao_id,)).fetchone()[0]
        if preso:
            raise ErroDados(
                f"A estação {nome} tem {preso} TE(s) com baixa no Estoque de Embriões. "
                "Exclua essas transferências antes de reimportar a planilha.", 409)
        db.execute("DELETE FROM estacao_ias WHERE matriz_id IN "
                   "(SELECT id FROM estacao_matrizes WHERE estacao_id=?)", (estacao_id,))
        for tabela in TABELAS_DA_ESTACAO:
            db.execute(f"DELETE FROM {tabela} WHERE estacao_id=?", (estacao_id,))
    else:
        estacao_id = db.execute("INSERT INTO estacoes (nome) VALUES (?)", (nome,)).lastrowid
    db.execute("UPDATE estacoes SET ativa = (id = ?)", (estacao_id,))

    for chave, valor in dados["parametros"].items():
        db.execute("INSERT INTO estacao_parametros (estacao_id, chave, valor) VALUES (?,?,?)",
                   (estacao_id, chave, str(valor)))
    for i, l in enumerate(dados["lotes"]):
        db.execute("INSERT INTO estacao_lotes (estacao_id, nome, ordem, d0_r1) VALUES (?,?,?,?)",
                   (estacao_id, l["nome"], i, l["d0_r1"]))
    for m in dados["matrizes"]:
        cur = db.execute("""
            INSERT INTO estacao_matrizes (estacao_id, brinco, animal, data_nasc, categoria, lote,
                doadora, semen_principal, semen_reserva, semen_doadora2, touro_previsto, situacao,
                data_parto, ecc_d0, touro_repasse, dg_final, concepcao_repasse, perda_gestacional)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (estacao_id, m["brinco"], m["animal"], m["data_nasc"], m["categoria"], m["lote"],
              m["doadora"], m["semen_principal"], m["semen_reserva"], m["semen_doadora2"],
              m["touro_previsto"], m["situacao"], m["data_parto"], m["ecc_d0"],
              m["touro_repasse"], m["dg_final"], m["concepcao_repasse"], m["perda_gestacional"]))
        for rodada, ia in m["ias"].items():
            db.execute("""
                INSERT INTO estacao_ias (matriz_id, rodada, data_ia, touro, inseminador, dg)
                VALUES (?,?,?,?,?,?)
            """, (cur.lastrowid, rodada, ia["data_ia"], ia["touro"], ia["inseminador"], ia["dg"]))
    for i, s in enumerate(dados["semen"]):
        db.execute("""
            INSERT INTO estacao_semen (estacao_id, touro, origem, estoque_inicial, preco_dose,
                fonte_preco, ordem) VALUES (?,?,?,?,?,?,?)
        """, (estacao_id, s["touro"], s["origem"], s["estoque_inicial"], s["preco_dose"],
              s["fonte_preco"], i))
    for i, it in enumerate(dados["protocolo"]):
        db.execute("""
            INSERT INTO estacao_protocolo (estacao_id, produto, papel, conteudo, medida, preco_emb,
                dose_vaca, dose_novilha, dose_receptora, usos, ordem)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (estacao_id, it["produto"], it["papel"], it["conteudo"], it["medida"], it["preco_emb"],
              it["dose_vaca"], it["dose_novilha"], it["dose_receptora"], it["usos"], i))
    for l in dados["lancamentos"]:
        db.execute("""
            INSERT INTO estacao_lancamentos (estacao_id, data, categoria, etapa, descricao,
                fornecedor, nota, quantidade, valor_unit, total, pagamento, created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (estacao_id, l["data"], l["categoria"], l["etapa"], l["descricao"], l["fornecedor"],
              l["nota"], l["quantidade"], l["valor_unit"], l["total"], l["pagamento"], usuario_id))
    rec_ids = {}
    for r in dados["receptoras"]:
        cur = db.execute("""
            INSERT INTO estacao_receptoras (estacao_id, brinco, animal, categoria, lote, data_nasc,
                situacao, d0_protocolo, obs) VALUES (?,?,?,?,?,?,?,?,?)
        """, (estacao_id, r["brinco"], r["animal"], r["categoria"], r["lote"], r["data_nasc"],
              r["situacao"], r["d0_protocolo"], r["obs"]))
        rec_ids[calculo.norm(r["brinco"])] = cur.lastrowid
    asp_ids = {}
    for a in dados["aspiracoes"]:
        cur = db.execute("""
            INSERT INTO estacao_aspiracoes (estacao_id, sessao, data, doadora, animal, touro1,
                touro2, touro3, laboratorio, oocitos_totais, oocitos_viaveis, embrioes,
                congelados, obs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (estacao_id, a["sessao"], a["data"], a["doadora"], a["animal"], a["touro1"],
              a["touro2"], a["touro3"], a["laboratorio"], a["oocitos_totais"],
              a["oocitos_viaveis"], a["embrioes"], a["congelados"], a["obs"]))
        asp_ids[a["sessao"]] = cur.lastrowid
    for t in dados["tes"]:
        db.execute("""
            INSERT INTO estacao_tes (estacao_id, data_te, receptora_id, tipo, aspiracao_id,
                doadora, touro, grau, cl, dg, sexagem, perda, created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (estacao_id, t["data_te"], rec_ids[calculo.norm(t["receptora"])], t["tipo"],
              asp_ids.get(t["sessao"]), t["doadora"], t["touro"], t["grau"], t["cl"], t["dg"],
              t["sexagem"], t["perda"], usuario_id))
    return estacao_id
