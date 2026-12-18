"""Acesso ao banco do módulo Estação de Monta.

`carregar` lê a estação inteira para dicts (entrada do `calculo`); as
demais funções gravam. Quem chama faz o commit, exceto onde indicado.
"""
import math
from collections import defaultdict

from estacao import calculo


class ErroDados(Exception):
    """Erro de validação/regra; a rota devolve a mensagem ao usuário."""

    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def _linhas(db, sql, params=()):
    return [dict(r) for r in db.execute(sql, params).fetchall()]


# ── estação ─────────────────────────────────────────────────────────

def estacao_atual(db):
    r = db.execute(
        "SELECT * FROM estacoes WHERE ativa=1 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(r) if r else None


def listar_estacoes(db):
    return _linhas(db, """
        SELECT e.*, (SELECT COUNT(*) FROM estacao_matrizes m WHERE m.estacao_id=e.id) AS n_matrizes
        FROM estacoes e ORDER BY e.id DESC
    """)


def criar_estacao(db, nome, dt_inicio=None, dt_fim=None):
    nome = (nome or "").strip()
    if not nome:
        raise ErroDados("Informe o nome da estação (ex.: 2027/2028).")
    if db.execute("SELECT 1 FROM estacoes WHERE nome=?", (nome,)).fetchone():
        raise ErroDados("Já existe uma estação com esse nome.", 409)
    db.execute("UPDATE estacoes SET ativa=0")
    cur = db.execute(
        "INSERT INTO estacoes (nome, dt_inicio, dt_fim, ativa) VALUES (?,?,?,1)",
        (nome, dt_inicio, dt_fim),
    )
    return cur.lastrowid


def ativar_estacao(db, estacao_id):
    if not db.execute("SELECT 1 FROM estacoes WHERE id=?", (estacao_id,)).fetchone():
        raise ErroDados("Estação não encontrada.", 404)
    db.execute("UPDATE estacoes SET ativa = (id = ?)", (estacao_id,))


# Nomes de lote que vêm errados da planilha -> nome certo
CORRECOES_LOTE = {"PARIDAD": "PARIDAS"}


def migrar(db):
    """Ajusta um banco criado por versão anterior do módulo. Pode rodar sempre."""
    def colunas(tabela):
        return [r[1] for r in db.execute(f"PRAGMA table_info({tabela})")]

    if "tipo" not in colunas("estacao_ias"):
        db.execute("ALTER TABLE estacao_ias ADD COLUMN tipo TEXT NOT NULL DEFAULT 'IATF' "
                   "CHECK (tipo IN ('IATF', 'Cio'))")
    if "dg_cio" not in colunas("estacao_ias"):
        db.execute("ALTER TABLE estacao_ias ADD COLUMN dg_cio INTEGER NOT NULL DEFAULT 0")
    if "veterinario" not in colunas("estacao_tes"):
        db.execute("ALTER TABLE estacao_tes ADD COLUMN veterinario TEXT")
    for errado, certo in CORRECOES_LOTE.items():
        for (lote_id, estacao_id) in db.execute(
                "SELECT id, estacao_id FROM estacao_lotes WHERE nome=?", (errado,)).fetchall():
            try:
                renomear_lote(db, estacao_id, lote_id, certo)
            except ErroDados:      # o lote certo já existe: junta nele
                db.execute("DELETE FROM estacao_lotes WHERE id=?", (lote_id,))
        db.execute("UPDATE estacao_matrizes SET lote=? WHERE lote=?", (certo, errado))
        db.execute("UPDATE estacao_receptoras SET lote=? WHERE lote=?", (certo, errado))
    db.commit()


def parametros(db, estacao_id):
    """Parâmetros da estação já com os padrões."""
    return calculo.params_completos({r[0]: r[1] for r in db.execute(
        "SELECT chave, valor FROM estacao_parametros WHERE estacao_id=?", (estacao_id,))})


def carimbar_equipe(db, estacao_id, chave, nome):
    """Antes de trocar o inseminador/veterinário padrão: grava o nome antigo
    em tudo o que foi lançado sem nome, para o histórico não mudar de dono."""
    if not nome:
        return
    if chave == "inseminador_padrao":
        db.execute("""
            UPDATE estacao_ias SET inseminador=?
            WHERE (inseminador IS NULL OR TRIM(inseminador) = '')
              AND matriz_id IN (SELECT id FROM estacao_matrizes WHERE estacao_id=?)
        """, (nome, estacao_id))
    elif chave == "veterinario_te":
        db.execute("""
            UPDATE estacao_tes SET veterinario=?
            WHERE (veterinario IS NULL OR TRIM(veterinario) = '') AND estacao_id=?
        """, (nome, estacao_id))


def carregar(db, estacao_id):
    """Lê a estação inteira para o formato que o `calculo` espera."""
    est = db.execute("SELECT * FROM estacoes WHERE id=?", (estacao_id,)).fetchone()
    p = parametros(db, estacao_id)
    matrizes = _linhas(
        db, "SELECT * FROM estacao_matrizes WHERE estacao_id=? ORDER BY id", (estacao_id,))
    por_id = {m["id"]: m for m in matrizes}
    for m in matrizes:
        m["ias"] = {}
    for ia in _linhas(db, """
        SELECT i.* FROM estacao_ias i
        JOIN estacao_matrizes m ON m.id = i.matriz_id
        WHERE m.estacao_id=?
    """, (estacao_id,)):
        ia["inseminador"] = txt(ia["inseminador"]) or txt(p["inseminador_padrao"])
        por_id[ia["matriz_id"]]["ias"][ia["rodada"]] = ia
    tes = _linhas(
        db, "SELECT * FROM estacao_tes WHERE estacao_id=? ORDER BY data_te, id", (estacao_id,))
    for te in tes:
        te["veterinario"] = txt(te["veterinario"]) or txt(p["veterinario_te"])
    estoque = db.execute(
        "SELECT COALESCE(SUM(qtd_atual), 0) FROM embriao_lote").fetchone()[0]
    return {
        "estacao": dict(est) if est else None,
        "params": {r["chave"]: r["valor"] for r in db.execute(
            "SELECT chave, valor FROM estacao_parametros WHERE estacao_id=?", (estacao_id,))},
        "lotes": _linhas(
            db, "SELECT * FROM estacao_lotes WHERE estacao_id=? ORDER BY ordem, id", (estacao_id,)),
        "matrizes": matrizes,
        "semen": _linhas(
            db, "SELECT * FROM estacao_semen WHERE estacao_id=? ORDER BY ordem, id", (estacao_id,)),
        "protocolo": _linhas(
            db, "SELECT * FROM estacao_protocolo WHERE estacao_id=? ORDER BY ordem, id", (estacao_id,)),
        "lancamentos": _linhas(
            db, "SELECT * FROM estacao_lancamentos WHERE estacao_id=? ORDER BY data IS NULL, data, id",
            (estacao_id,)),
        "receptoras": _linhas(
            db, "SELECT * FROM estacao_receptoras WHERE estacao_id=? ORDER BY id", (estacao_id,)),
        "aspiracoes": _linhas(
            db, "SELECT * FROM estacao_aspiracoes WHERE estacao_id=? ORDER BY sessao, id", (estacao_id,)),
        "tes": tes,
        "estoque_embrioes": estoque,
    }


# ── validação de campos ─────────────────────────────────────────────

NUMERO_MAXIMO = 1e9   # nada na estação chega perto disso; acima é erro de digitação


def txt(v):
    v = ("" if v is None else str(v)).strip()
    return v or None


def data_iso(v, campo="data", obrigatoria=False):
    v = txt(v)
    if not v:
        if obrigatoria:
            raise ErroDados(f"Informe a {campo}.")
        return None
    d = calculo.para_data(v)
    if not d or len(v) < 10:
        raise ErroDados(f"{campo[:1].upper() + campo[1:]} inválida: {v}. Use o formato AAAA-MM-DD.")
    if not calculo.ano_plausivel(d):
        raise ErroDados(f"{campo[:1].upper() + campo[1:]}: confira o ano ({d.year}). "
                        f"Aceito de {calculo.ANO_MINIMO} a {calculo.ANO_MAXIMO}.")
    return d.isoformat()


def numero(v, campo, inteiro=False):
    if v in (None, ""):
        return None
    try:
        n = float(str(v).replace(",", "."))
    except ValueError:
        raise ErroDados(f"{campo} deve ser um número.")
    if not math.isfinite(n) or abs(n) > NUMERO_MAXIMO:
        raise ErroDados(f"{campo}: número fora do limite.")
    if n < 0:
        raise ErroDados(f"{campo} não pode ser negativo.")
    return int(n) if inteiro else n


def dg_pv(v, campo="DG"):
    v = (txt(v) or "").upper() or None
    if v not in (None, "P", "V"):
        raise ErroDados(f"{campo} deve ser P (prenha) ou V (vazia).")
    return v


def sexagem_mf(v):
    v = (txt(v) or "").upper()[:1]
    return v if v in ("M", "F") else None


def rodada_valida(v):
    try:
        r = int(v)
    except (TypeError, ValueError):
        r = 0
    if r not in calculo.RODADAS:
        raise ErroDados("Rodada deve ser 1, 2 ou 3.")
    return r


def data_br(iso_str):
    d = calculo.para_data(iso_str)
    return d.strftime("%d/%m/%Y") if d else ""


# ── matrizes e IAs ──────────────────────────────────────────────────

CAMPOS_MATRIZ = [
    "brinco", "animal", "data_nasc", "categoria", "lote", "doadora",
    "semen_principal", "semen_reserva", "semen_doadora2", "touro_previsto",
    "situacao", "data_parto", "ecc_d0", "touro_repasse", "dg_final",
    "concepcao_repasse", "perda_gestacional", "obs",
]


def _campos_matriz(d):
    brinco = txt(d.get("brinco"))
    if not brinco:
        raise ErroDados("Informe o brinco.")
    situacao = txt(d.get("situacao")) or "Apta"
    return {
        "brinco": brinco,
        "animal": txt(d.get("animal")),
        "data_nasc": data_iso(d.get("data_nasc"), "data de nascimento"),
        "categoria": (txt(d.get("categoria")) or "").upper() or None,
        "lote": (txt(d.get("lote")) or "").upper() or None,
        "doadora": 1 if d.get("doadora") else 0,
        "semen_principal": (txt(d.get("semen_principal")) or "").upper() or None,
        "semen_reserva": (txt(d.get("semen_reserva")) or "").upper() or None,
        "semen_doadora2": (txt(d.get("semen_doadora2")) or "").upper() or None,
        "touro_previsto": (txt(d.get("touro_previsto")) or "").upper() or None,
        "situacao": situacao,
        "data_parto": data_iso(d.get("data_parto"), "data do parto"),
        "ecc_d0": numero(d.get("ecc_d0"), "ECC"),
        "touro_repasse": (txt(d.get("touro_repasse")) or "").upper() or None,
        "dg_final": dg_pv(d.get("dg_final"), "DG final"),
        "concepcao_repasse": data_iso(d.get("concepcao_repasse"), "concepção do repasse"),
        "perda_gestacional": 1 if d.get("perda_gestacional") else 0,
        "obs": txt(d.get("obs")),
    }


def tipo_ia_valido(v):
    v = txt(v) or "IATF"
    for tipo in calculo.TIPOS_IA:
        if v.upper() == tipo.upper():
            return tipo
    raise ErroDados("Tipo da IA deve ser IATF ou Cio (cio de retorno).")


def gravar_ia(db, matriz_id, rodada, d, inseminador_padrao=None):
    """Grava (ou apaga, se vier sem data) a IA de uma rodada."""
    data_ia = data_iso(d.get("data_ia"), "data da IA")
    dg = dg_pv(d.get("dg"))
    if not data_ia:
        if dg or txt(d.get("touro")):
            raise ErroDados(f"R{rodada}: informe a data da IA.")
        db.execute("DELETE FROM estacao_ias WHERE matriz_id=? AND rodada=?", (matriz_id, rodada))
        return
    # a marca "vazia porque voltou ao cio" só vale enquanto o DG não mudar
    db.execute("""
        INSERT INTO estacao_ias (matriz_id, rodada, data_ia, touro, inseminador, dg, data_dg, tipo)
        VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(matriz_id, rodada) DO UPDATE SET
            data_ia=excluded.data_ia, touro=excluded.touro,
            inseminador=excluded.inseminador,
            dg_cio=CASE WHEN excluded.dg IS estacao_ias.dg THEN estacao_ias.dg_cio ELSE 0 END,
            dg=excluded.dg, data_dg=excluded.data_dg, tipo=excluded.tipo
    """, (
        matriz_id, rodada, data_ia,
        (txt(d.get("touro")) or "").upper() or None,
        txt(d.get("inseminador")) or txt(inseminador_padrao), dg,
        data_iso(d.get("data_dg"), "data do DG") if dg else None,
        tipo_ia_valido(d.get("tipo")),
    ))


def salvar_matriz(db, estacao_id, d, matriz_id=None):
    campos = _campos_matriz(d)
    dup = db.execute(
        "SELECT id FROM estacao_matrizes WHERE estacao_id=? AND brinco=? AND id IS NOT ?",
        (estacao_id, campos["brinco"], matriz_id),
    ).fetchone()
    if dup:
        raise ErroDados(f"Já existe uma matriz com o brinco {campos['brinco']} nesta estação.", 409)
    if matriz_id is None:
        cols = ", ".join(CAMPOS_MATRIZ)
        marcas = ", ".join("?" for _ in CAMPOS_MATRIZ)
        cur = db.execute(
            f"INSERT INTO estacao_matrizes (estacao_id, {cols}) VALUES (?, {marcas})",
            [estacao_id] + [campos[c] for c in CAMPOS_MATRIZ],
        )
        matriz_id = cur.lastrowid
    else:
        sets = ", ".join(f"{c}=?" for c in CAMPOS_MATRIZ)
        cur = db.execute(
            f"UPDATE estacao_matrizes SET {sets} WHERE id=? AND estacao_id=?",
            [campos[c] for c in CAMPOS_MATRIZ] + [matriz_id, estacao_id],
        )
        if cur.rowcount == 0:
            raise ErroDados("Matriz não encontrada.", 404)
    ias = d.get("ias")
    if isinstance(ias, dict):
        padrao = parametros(db, estacao_id)["inseminador_padrao"]
        for chave, ia in ias.items():
            gravar_ia(db, matriz_id, rodada_valida(chave), ia or {}, padrao)
    if campos["lote"]:
        garantir_lote(db, estacao_id, campos["lote"])
    return matriz_id


def garantir_lote(db, estacao_id, nome):
    existe = db.execute(
        "SELECT 1 FROM estacao_lotes WHERE estacao_id=? AND nome=?", (estacao_id, nome)).fetchone()
    if not existe:
        ordem = db.execute(
            "SELECT COALESCE(MAX(ordem), 0) + 1 FROM estacao_lotes WHERE estacao_id=?",
            (estacao_id,)).fetchone()[0]
        db.execute("INSERT INTO estacao_lotes (estacao_id, nome, ordem) VALUES (?,?,?)",
                   (estacao_id, nome, ordem))


def renomear_lote(db, estacao_id, lote_id, nome):
    """Troca o nome do lote e leva junto as matrizes e receptoras que estão nele."""
    nome = " ".join((txt(nome) or "").upper().split())
    if not nome:
        raise ErroDados("Informe o nome do lote.")
    lote = db.execute("SELECT nome FROM estacao_lotes WHERE id=? AND estacao_id=?",
                      (lote_id, estacao_id)).fetchone()
    if not lote:
        raise ErroDados("Lote não encontrado.", 404)
    antigo = lote[0]
    if nome == antigo:
        return nome
    if db.execute("SELECT 1 FROM estacao_lotes WHERE estacao_id=? AND nome=? AND id<>?",
                  (estacao_id, nome, lote_id)).fetchone():
        raise ErroDados(f"Já existe um lote chamado {nome} nesta estação.", 409)
    db.execute("UPDATE estacao_lotes SET nome=? WHERE id=?", (nome, lote_id))
    db.execute("UPDATE estacao_matrizes SET lote=? WHERE estacao_id=? AND lote=?",
               (nome, estacao_id, antigo))
    db.execute("UPDATE estacao_receptoras SET lote=? WHERE estacao_id=? AND lote=?",
               (nome, estacao_id, antigo))
    return nome


def _matrizes_da_estacao(db, estacao_id, ids):
    try:
        ids = sorted({int(i) for i in ids or []})
    except (TypeError, ValueError):
        raise ErroDados("Lista de matrizes inválida.")
    if not ids:
        raise ErroDados("Selecione ao menos uma matriz.")
    marcas = ",".join("?" for _ in ids)
    rows = _linhas(
        db, f"SELECT * FROM estacao_matrizes WHERE estacao_id=? AND id IN ({marcas})",
        [estacao_id] + ids)
    if len(rows) != len(ids):
        raise ErroDados("Há matrizes que não pertencem a esta estação.", 404)
    return rows


def lancar_ia_em_massa(db, estacao_id, d):
    """IA da mesma data e inseminador para várias matrizes.

    `tipo` "iatf" (padrão): grava na `rodada` informada.
    `tipo` "cio": IA em cio de retorno observado. Vai para a próxima rodada livre
    de cada matriz, e a rodada anterior, se ainda sem DG, fica Vazia na data do cio.
    Touro: 'principal', 'reserva', 'previsto' (plano da R1) ou um nome.
    Devolve {'lancadas': n, 'sem_touro': [brincos], 'fora': [{brinco, motivo}]}.
    """
    cio = (txt(d.get("tipo")) or "iatf").lower() == "cio"
    rodada_fixa = None if cio else rodada_valida(d.get("rodada"))
    data_ia = data_iso(d.get("data_ia"), "data da IA", obrigatoria=True)
    informado = txt(d.get("inseminador"))
    padrao = txt(parametros(db, estacao_id)["inseminador_padrao"])
    modo = txt(d.get("touro_modo")) or "previsto"
    touro_fixo = (txt(d.get("touro")) or "").upper() or None
    if modo == "fixo" and not touro_fixo:
        raise ErroDados("Informe o touro.")
    matrizes = _matrizes_da_estacao(db, estacao_id, d.get("ids"))
    marcas = ",".join("?" for _ in matrizes)
    feitas = defaultdict(dict)
    for ia in _linhas(db, f"SELECT * FROM estacao_ias WHERE matriz_id IN ({marcas})",
                      [m["id"] for m in matrizes]):
        feitas[ia["matriz_id"]][ia["rodada"]] = ia

    lancadas, sem_touro, fora = 0, [], []
    for m in matrizes:
        ias = feitas[m["id"]]
        rodada = rodada_fixa
        if cio:
            ultima = max(ias) if ias else 0
            if ultima >= max(calculo.RODADAS):
                fora.append({"brinco": m["brinco"],
                             "motivo": "já tem as 3 rodadas lançadas; registre no repasse."})
                continue
            anterior = ias.get(ultima)
            if anterior and anterior["dg"] == "P":
                fora.append({"brinco": m["brinco"], "motivo":
                             f"está diagnosticada prenha na R{ultima}. Se perdeu a prenhez, "
                             "corrija o DG antes."})
                continue
            if anterior and data_ia <= anterior["data_ia"]:
                fora.append({"brinco": m["brinco"], "motivo":
                             f"a data do cio não é posterior à IA anterior ({data_br(anterior['data_ia'])})."})
                continue
            if anterior and not anterior["dg"]:
                db.execute("UPDATE estacao_ias SET dg='V', data_dg=?, dg_cio=1 WHERE id=?",
                           (data_ia, anterior["id"]))
            rodada = ultima + 1

        if modo == "fixo":
            touro = touro_fixo
        elif modo == "reserva":
            touro = m["semen_reserva"] or m["semen_principal"]
        elif modo == "principal":
            touro = m["semen_principal"]
        else:
            touro = m["touro_previsto"] or m["semen_principal"]
        if not touro:
            sem_touro.append(m["brinco"])
        existente = ias.get(rodada)
        if existente:       # relançamento: troca data e touro, mantém o DG
            db.execute(
                "UPDATE estacao_ias SET data_ia=?, touro=?, inseminador=?, tipo=? WHERE id=?",
                (data_ia, touro, informado or txt(existente["inseminador"]) or padrao,
                 "Cio" if cio else "IATF", existente["id"]))
        else:
            db.execute("""
                INSERT INTO estacao_ias (matriz_id, rodada, data_ia, touro, inseminador, tipo)
                VALUES (?,?,?,?,?,?)
            """, (m["id"], rodada, data_ia, touro, informado or padrao, "Cio" if cio else "IATF"))
        lancadas += 1
    return {"lancadas": lancadas, "sem_touro": sem_touro, "fora": fora}


def lancar_dg_em_massa(db, estacao_id, d):
    """DG (P/V, ou vazio para limpar) de uma rodada para várias matrizes.

    Só altera quem tem IA na rodada; devolve quantas ficaram de fora.
    """
    rodada = rodada_valida(d.get("rodada"))
    dg = dg_pv(d.get("dg"))
    data_dg = data_iso(d.get("data_dg"), "data do DG") if dg else None
    matrizes = _matrizes_da_estacao(db, estacao_id, d.get("ids"))
    marcas = ",".join("?" for _ in matrizes)
    cur = db.execute(
        f"""UPDATE estacao_ias
            SET dg_cio=CASE WHEN ? IS dg THEN dg_cio ELSE 0 END, dg=?, data_dg=?
            WHERE rodada=? AND matriz_id IN ({marcas})""",
        [dg, dg, data_dg, rodada] + [m["id"] for m in matrizes],
    )
    return {"atualizadas": cur.rowcount, "sem_ia": len(matrizes) - cur.rowcount}


# ── TE (com baixa no Estoque de Embriões) ───────────────────────────

def _devolver_embriao(db, te):
    """Desfaz a baixa `te_interna` gerada por uma TE de embrião congelado."""
    mov_id = te.get("embriao_movimento_id")
    if not mov_id:
        return
    mov = db.execute(
        "SELECT lote_id, qtd FROM embriao_movimento WHERE id=?", (mov_id,)).fetchone()
    if mov:
        db.execute("UPDATE embriao_lote SET qtd_atual = qtd_atual + ? WHERE id=?",
                   (mov["qtd"], mov["lote_id"]))
        db.execute("DELETE FROM embriao_movimento WHERE id=?", (mov_id,))


def _baixar_embriao(db, lote_id, data_te, receptora, estacao_nome, usuario_id):
    lote = db.execute("SELECT * FROM embriao_lote WHERE id=?", (lote_id,)).fetchone()
    if not lote:
        raise ErroDados("Lote de embriões não encontrado no estoque.", 404)
    if lote["qtd_atual"] < 1:
        raise ErroDados(
            f"O lote {lote['doadora']} × {lote['touro']} está sem saldo no Estoque de Embriões.")
    cur = db.execute("""
        INSERT INTO embriao_movimento (lote_id, tipo, qtd, data, receptora, obs, created_by)
        VALUES (?, 'te_interna', 1, ?, ?, ?, ?)
    """, (lote_id, data_br(data_te), receptora,
          f"TE da estação {estacao_nome}", usuario_id))
    db.execute("UPDATE embriao_lote SET qtd_atual = qtd_atual - 1 WHERE id=?", (lote_id,))
    return cur.lastrowid, dict(lote)


def salvar_te(db, estacao, d, te_id=None, usuario_id=None):
    """Cria ou edita uma TE. Embrião congelado dá baixa no estoque."""
    estacao_id = estacao["id"]
    data_te = data_iso(d.get("data_te"), "data da TE", obrigatoria=True)
    tipo = txt(d.get("tipo")) or "Fresco"
    if tipo not in ("Fresco", "Congelado"):
        raise ErroDados("Tipo de embrião deve ser Fresco ou Congelado.")
    rec = db.execute(
        "SELECT * FROM estacao_receptoras WHERE id=? AND estacao_id=?",
        (d.get("receptora_id"), estacao_id)).fetchone()
    if not rec:
        raise ErroDados("Escolha a receptora.")

    anterior = None
    if te_id is not None:
        row = db.execute(
            "SELECT * FROM estacao_tes WHERE id=? AND estacao_id=?", (te_id, estacao_id)).fetchone()
        if not row:
            raise ErroDados("Transferência não encontrada.", 404)
        anterior = dict(row)

    aspiracao_id = lote_id = mov_id = None
    doadora = txt(d.get("doadora"))
    touro = (txt(d.get("touro")) or "").upper() or None
    if tipo == "Fresco":
        asp = db.execute(
            "SELECT * FROM estacao_aspiracoes WHERE id=? AND estacao_id=?",
            (d.get("aspiracao_id"), estacao_id)).fetchone()
        if not asp:
            raise ErroDados("Embrião a fresco: escolha a sessão de aspiração (OPU).")
        aspiracao_id = asp["id"]
        doadora = asp["doadora"]
        touros = [t for t in (asp["touro1"], asp["touro2"], asp["touro3"]) if t]
        if len(touros) == 1:
            touro = touros[0]
        elif touros and touro not in touros:
            raise ErroDados("A sessão teve mais de um touro: escolha o touro do embrião.")
        if anterior:
            _devolver_embriao(db, anterior)
    else:
        try:
            lote_id = int(d.get("embriao_lote_id"))
        except (TypeError, ValueError):
            lote_id = None
        # TE congelado vindo da planilha não tem lote: pode ser editado sem dar baixa
        legado = bool(anterior and anterior["tipo"] == "Congelado"
                      and not anterior["embriao_lote_id"])
        if lote_id is None and not legado:
            raise ErroDados("Embrião congelado: escolha o lote do Estoque de Embriões.")
        mesmo = (anterior and lote_id is not None and anterior["embriao_lote_id"] == lote_id
                 and anterior["embriao_movimento_id"]
                 and db.execute("SELECT 1 FROM embriao_movimento WHERE id=?",
                                (anterior["embriao_movimento_id"],)).fetchone())
        if lote_id is None:
            lote = {"doadora": doadora or anterior["doadora"],
                    "touro": touro or anterior["touro"]}
        elif mesmo:
            mov_id = anterior["embriao_movimento_id"]
            lote = dict(db.execute("SELECT * FROM embriao_lote WHERE id=?", (lote_id,)).fetchone())
            db.execute("UPDATE embriao_movimento SET data=?, receptora=? WHERE id=?",
                       (data_br(data_te), rec["brinco"], mov_id))
        else:
            if anterior:
                _devolver_embriao(db, anterior)
            mov_id, lote = _baixar_embriao(
                db, lote_id, data_te, rec["brinco"], estacao["nome"], usuario_id)
        doadora, touro = lote["doadora"], lote["touro"]

    valores = (
        data_te, rec["id"], tipo, aspiracao_id, lote_id, mov_id, doadora, touro,
        txt(d.get("grau")), txt(d.get("cl")), dg_pv(d.get("dg")),
        sexagem_mf(d.get("sexagem")),
        1 if d.get("perda") else 0, txt(d.get("obs")),
        txt(d.get("veterinario")) or txt(parametros(db, estacao_id)["veterinario_te"]),
    )
    if te_id is None:
        cur = db.execute("""
            INSERT INTO estacao_tes (estacao_id, data_te, receptora_id, tipo, aspiracao_id,
                embriao_lote_id, embriao_movimento_id, doadora, touro, grau, cl, dg,
                sexagem, perda, obs, veterinario, created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (estacao_id,) + valores + (usuario_id,))
        return cur.lastrowid
    db.execute("""
        UPDATE estacao_tes SET data_te=?, receptora_id=?, tipo=?, aspiracao_id=?,
            embriao_lote_id=?, embriao_movimento_id=?, doadora=?, touro=?, grau=?, cl=?,
            dg=?, sexagem=?, perda=?, obs=?, veterinario=?
        WHERE id=?
    """, valores + (te_id,))
    return te_id


def excluir_te(db, estacao_id, te_id):
    row = db.execute(
        "SELECT * FROM estacao_tes WHERE id=? AND estacao_id=?", (te_id, estacao_id)).fetchone()
    if not row:
        raise ErroDados("Transferência não encontrada.", 404)
    _devolver_embriao(db, dict(row))
    db.execute("DELETE FROM estacao_tes WHERE id=?", (te_id,))


def proxima_sessao(db, estacao_id):
    n = 0
    for r in db.execute("SELECT sessao FROM estacao_aspiracoes WHERE estacao_id=?", (estacao_id,)):
        digitos = "".join(ch for ch in r["sessao"] if ch.isdigit())
        n = max(n, int(digitos) if digitos else 0)
    return f"OPU-{n + 1:03d}"


def hoje():
    return calculo.hoje_local()
