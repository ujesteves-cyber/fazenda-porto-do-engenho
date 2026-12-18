"""Blueprint da Estação de Monta e TE: páginas e API JSON em /estacao."""
import io
import sqlite3
from datetime import timedelta
from functools import wraps

from flask import (
    Blueprint, current_app, jsonify, redirect, render_template, request,
    session, url_for,
)

from estacao import calculo, dados, importador
from estacao.dados import ErroDados

estacao_bp = Blueprint("estacao_bp", __name__)

DIAS_MAXIMO = calculo.DIAS_MAXIMO
TAMANHO_MAXIMO_PLANILHA = 15 * 1024 * 1024

SEM_ESTACAO = "Nenhuma estação cadastrada. Importe a planilha ou crie a estação em Configurar."


# ── ganchos do app (evitam importar `app` e criar ciclo) ────────────

def _db():
    return current_app.extensions["fpe_get_db"]()


def _eh_master():
    return bool(current_app.extensions["fpe_is_master"]())


def pagina(f):
    @wraps(f)
    def w(*a, **kw):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.url))
        return f(*a, **kw)
    return w


def api(precisa_estacao=True, master=False):
    """Login, estação corrente, commit/rollback e erros em JSON."""
    def deco(f):
        @wraps(f)
        def w(*a, **kw):
            if "user_id" not in session:
                return jsonify({"erro": "Não autenticado"}), 401
            if master and not _eh_master():
                return jsonify({"erro": "Apenas o master pode executar esta ação."}), 403
            db = _db()
            est = dados.estacao_atual(db)
            if precisa_estacao and not est:
                return jsonify({"erro": SEM_ESTACAO, "sem_estacao": True}), 404
            try:
                resposta = f(db, est, *a, **kw)
                db.commit()
                return jsonify(resposta)
            except ErroDados as e:
                db.rollback()
                return jsonify({"erro": e.mensagem}), e.status
            except sqlite3.IntegrityError:
                db.rollback()
                return jsonify({"erro": "Registro duplicado ou em uso por outro lançamento."}), 409
        return w
    return deco


def _corpo():
    return request.get_json(silent=True) or {}


def _maiusc(v):
    return (dados.txt(v) or "").upper() or None


# ── páginas ─────────────────────────────────────────────────────────

def _render(template, aba):
    est = dados.estacao_atual(_db())
    return render_template(template, aba=aba, estacao=est)


@estacao_bp.route("/")
@pagina
def pagina_dashboard():
    return _render("estacao_dashboard.html", "dashboard")


@estacao_bp.route("/iatf")
@pagina
def pagina_iatf():
    return _render("estacao_iatf.html", "iatf")


@estacao_bp.route("/te")
@pagina
def pagina_te():
    return _render("estacao_te.html", "te")


@estacao_bp.route("/semen")
@pagina
def pagina_semen():
    return _render("estacao_semen.html", "semen")


@estacao_bp.route("/custos")
@pagina
def pagina_custos():
    return _render("estacao_custos.html", "custos")


@estacao_bp.route("/agenda")
@pagina
def pagina_agenda():
    return _render("estacao_agenda.html", "agenda")


@estacao_bp.route("/config")
@pagina
def pagina_config():
    return _render("estacao_config.html", "config")


# ── dashboard ───────────────────────────────────────────────────────

@estacao_bp.route("/api/dashboard")
@api()
def api_dashboard(db, est):
    return calculo.resumo(dados.carregar(db, est["id"]))


# ── IATF ────────────────────────────────────────────────────────────

def _opcoes(e, ctx):
    touros = {l["touro"] for l in ctx["semen"] if l["touro"]}
    inseminadores = set()
    for m in e["matrizes"]:
        for ia in m["ias"].values():
            if ia.get("inseminador"):
                inseminadores.add(ia["inseminador"])
    categorias = {m["categoria"] for m in e["matrizes"] if m["categoria"]}
    lotes = [l["nome"] for l in e["lotes"]]
    lotes += sorted({m["lote"] for m in e["matrizes"] if m["lote"]} - set(lotes))
    return {
        "touros": sorted(touros),
        "inseminadores": sorted(inseminadores),
        "inseminador_padrao": ctx["p"]["inseminador_padrao"],
        "cio_retorno": [int(ctx["p"]["dias_cio_ini"]), int(ctx["p"]["dias_cio_fim"])],
        "categorias": sorted(categorias),
        "lotes": lotes,
        "situacoes": calculo.SITUACOES_MATRIZ,
    }


@estacao_bp.route("/api/iatf")
@api()
def api_iatf(db, est):
    e = dados.carregar(db, est["id"])
    ctx = calculo.avaliar(e)
    linhas = []
    for m, av in ctx["pares"]:
        linhas.append({**m, "ias": {str(r): ia for r, ia in m["ias"].items()}, **av})
    return {"matrizes": linhas, "opcoes": _opcoes(e, ctx), "hoje": calculo.iso(ctx["hoje"]),
            "master": _eh_master()}


@estacao_bp.route("/api/matrizes", methods=["POST"])
@api()
def api_matriz_criar(db, est):
    return {"ok": True, "id": dados.salvar_matriz(db, est["id"], _corpo())}


@estacao_bp.route("/api/matrizes/<int:mid>", methods=["PUT"])
@api()
def api_matriz_editar(db, est, mid):
    dados.salvar_matriz(db, est["id"], _corpo(), matriz_id=mid)
    return {"ok": True}


@estacao_bp.route("/api/matrizes/<int:mid>", methods=["DELETE"])
@api(master=True)
def api_matriz_excluir(db, est, mid):
    cur = db.execute("DELETE FROM estacao_matrizes WHERE id=? AND estacao_id=?", (mid, est["id"]))
    if cur.rowcount == 0:
        raise ErroDados("Matriz não encontrada.", 404)
    return {"ok": True}


@estacao_bp.route("/api/iatf/ia-em-massa", methods=["POST"])
@api()
def api_ia_em_massa(db, est):
    return {"ok": True, **dados.lancar_ia_em_massa(db, est["id"], _corpo())}


@estacao_bp.route("/api/iatf/dg-em-massa", methods=["POST"])
@api()
def api_dg_em_massa(db, est):
    return {"ok": True, **dados.lancar_dg_em_massa(db, est["id"], _corpo())}


# ── CRUD genérico das tabelas simples ───────────────────────────────

def _salvar(db, tabela, estacao_id, campos, registro_id=None):
    if registro_id is None:
        cols = ", ".join(campos)
        marcas = ", ".join("?" for _ in campos)
        cur = db.execute(
            f"INSERT INTO {tabela} (estacao_id, {cols}) VALUES (?, {marcas})",
            [estacao_id] + list(campos.values()))
        return cur.lastrowid
    sets = ", ".join(f"{c}=?" for c in campos)
    cur = db.execute(
        f"UPDATE {tabela} SET {sets} WHERE id=? AND estacao_id=?",
        list(campos.values()) + [registro_id, estacao_id])
    if cur.rowcount == 0:
        raise ErroDados("Registro não encontrado.", 404)
    return registro_id


def _excluir(db, tabela, estacao_id, registro_id):
    cur = db.execute(f"DELETE FROM {tabela} WHERE id=? AND estacao_id=?", (registro_id, estacao_id))
    if cur.rowcount == 0:
        raise ErroDados("Registro não encontrado.", 404)


def _crud(nome, tabela, campos_de, antes_de_excluir=None):
    """Registra POST /api/<nome>, PUT e DELETE /api/<nome>/<id>."""
    def criar(db, est):
        return {"ok": True, "id": _salvar(db, tabela, est["id"], campos_de(db, est, _corpo(), None))}

    def editar(db, est, rid):
        _salvar(db, tabela, est["id"], campos_de(db, est, _corpo(), rid), rid)
        return {"ok": True}

    def excluir(db, est, rid):
        if antes_de_excluir:
            antes_de_excluir(db, est, rid)
        _excluir(db, tabela, est["id"], rid)
        return {"ok": True}

    estacao_bp.add_url_rule(f"/api/{nome}", f"{nome}_criar", api()(criar), methods=["POST"])
    estacao_bp.add_url_rule(f"/api/{nome}/<int:rid>", f"{nome}_editar", api()(editar), methods=["PUT"])
    estacao_bp.add_url_rule(f"/api/{nome}/<int:rid>", f"{nome}_excluir", api()(excluir), methods=["DELETE"])


def _unico(db, tabela, estacao_id, coluna, valor, rid, rotulo):
    dup = db.execute(
        f"SELECT 1 FROM {tabela} WHERE estacao_id=? AND {coluna}=? AND id IS NOT ?",
        (estacao_id, valor, rid)).fetchone()
    if dup:
        raise ErroDados(f"Já existe {rotulo} {valor} nesta estação.", 409)


# ── sêmen ───────────────────────────────────────────────────────────

def _campos_semen(db, est, d, rid):
    touro = _maiusc(d.get("touro"))
    if not touro:
        raise ErroDados("Informe o nome do touro.")
    _unico(db, "estacao_semen", est["id"], "touro", touro, rid, "o touro")
    return {
        "touro": touro,
        "origem": dados.txt(d.get("origem")),
        "estoque_inicial": dados.numero(d.get("estoque_inicial"), "Estoque inicial") or 0,
        "preco_dose": dados.numero(d.get("preco_dose"), "Preço por dose"),
        "fonte_preco": dados.txt(d.get("fonte_preco")),
    }


_crud("semen", "estacao_semen", _campos_semen)


@estacao_bp.route("/api/semen")
@api()
def api_semen(db, est):
    ctx = calculo.avaliar(dados.carregar(db, est["id"]))
    return {"touros": ctx["semen"], "total": calculo.totais_semen(ctx["semen"]),
            "doses_ia": ctx["p"]["doses_ia"], "doses_fiv": ctx["p"]["doses_fiv"]}


# ── custos: notas e protocolo ───────────────────────────────────────

def _campos_lancamento(db, est, d, rid):
    categoria = dados.txt(d.get("categoria"))
    if categoria not in calculo.CATEGORIAS_CUSTO:
        raise ErroDados("Escolha a categoria do lançamento.")
    etapa = dados.txt(d.get("etapa")) or "Geral"
    if etapa not in calculo.ETAPAS:
        raise ErroDados("Etapa inválida.")
    qtd = dados.numero(d.get("quantidade"), "Quantidade")
    unit = dados.numero(d.get("valor_unit"), "Valor unitário")
    total = dados.numero(d.get("total"), "Total")
    if total is None and qtd is not None and unit is not None:
        total = qtd * unit
    if total is None:
        raise ErroDados("Informe o total, ou a quantidade e o valor unitário.")
    descricao = dados.txt(d.get("descricao"))
    if categoria == "Sêmen":
        descricao = _maiusc(descricao)
        if not descricao:
            raise ErroDados("Nota de sêmen: informe o touro na descrição (é o que soma as doses compradas).")
    return {
        "data": dados.data_iso(d.get("data"), "data"),
        "categoria": categoria, "etapa": etapa, "descricao": descricao,
        "fornecedor": dados.txt(d.get("fornecedor")), "nota": dados.txt(d.get("nota")),
        "quantidade": qtd, "valor_unit": unit, "total": round(total, 2),
        "pagamento": dados.txt(d.get("pagamento")),
    }


def _campos_protocolo(db, est, d, rid):
    produto = dados.txt(d.get("produto"))
    if not produto:
        raise ErroDados("Informe o produto.")
    conteudo = dados.numero(d.get("conteudo"), "Conteúdo da embalagem") or 1
    usos = dados.numero(d.get("usos"), "Usos por embalagem") or 1
    return {
        "produto": produto, "papel": dados.txt(d.get("papel")),
        "conteudo": conteudo, "medida": dados.txt(d.get("medida")),
        "preco_emb": dados.numero(d.get("preco_emb"), "Preço da embalagem"),
        "dose_vaca": dados.numero(d.get("dose_vaca"), "Dose vaca") or 0,
        "dose_novilha": dados.numero(d.get("dose_novilha"), "Dose novilha") or 0,
        "dose_receptora": dados.numero(d.get("dose_receptora"), "Dose receptora") or 0,
        "usos": usos,
    }


_crud("lancamentos", "estacao_lancamentos", _campos_lancamento)
_crud("protocolo", "estacao_protocolo", _campos_protocolo)


@estacao_bp.route("/api/custos")
@api()
def api_custos(db, est):
    e = dados.carregar(db, est["id"])
    ctx = calculo.avaliar(e)
    custo = calculo.custos(e, ctx["p"], ctx["prot"], ctx["pares"], ctx["tes_av"], ctx["semen"])
    prot = ctx["prot"]
    return {
        "custos": custo,
        "lancamentos": e["lancamentos"],
        "protocolo": {"itens": prot["itens"], "vaca": prot["vaca"], "novilha": prot["novilha"],
                      "receptora": prot["receptora"], "sem_preco": prot["sem_preco"]},
        "opcoes": {"categorias": calculo.CATEGORIAS_CUSTO, "etapas": calculo.ETAPAS,
                   "touros": sorted(l["touro"] for l in ctx["semen"] if l["touro"])},
    }


# ── TE ──────────────────────────────────────────────────────────────

def _campos_receptora(db, est, d, rid):
    brinco = dados.txt(d.get("brinco"))
    if not brinco:
        raise ErroDados("Informe o brinco da receptora.")
    _unico(db, "estacao_receptoras", est["id"], "brinco", brinco, rid, "a receptora")
    situacao = dados.txt(d.get("situacao")) or "Apta"
    if situacao not in calculo.SITUACOES_RECEPTORA:
        raise ErroDados("Situação inválida.")
    return {
        "brinco": brinco, "animal": dados.txt(d.get("animal")),
        "categoria": _maiusc(d.get("categoria")), "lote": _maiusc(d.get("lote")),
        "data_nasc": dados.data_iso(d.get("data_nasc"), "data de nascimento"),
        "situacao": situacao,
        "d0_protocolo": dados.data_iso(d.get("d0_protocolo"), "data do D0"),
        "obs": dados.txt(d.get("obs")),
    }


def _campos_aspiracao(db, est, d, rid):
    doadora = dados.txt(d.get("doadora"))
    if not doadora:
        raise ErroDados("Informe a doadora.")
    sessao = dados.txt(d.get("sessao")) or dados.proxima_sessao(db, est["id"])
    _unico(db, "estacao_aspiracoes", est["id"], "sessao", sessao, rid, "a sessão")
    viaveis = dados.numero(d.get("oocitos_viaveis"), "Oócitos viáveis", inteiro=True)
    totais = dados.numero(d.get("oocitos_totais"), "Oócitos totais", inteiro=True)
    embrioes = dados.numero(d.get("embrioes"), "Embriões", inteiro=True)
    congelados = dados.numero(d.get("congelados"), "Congelados", inteiro=True)
    if totais is not None and viaveis is not None and viaveis > totais:
        raise ErroDados("Oócitos viáveis não pode ser maior que o total de oócitos.")
    if embrioes is not None and congelados is not None and congelados > embrioes:
        raise ErroDados("Congelados não pode ser maior que os embriões produzidos.")
    animal = dados.txt(d.get("animal"))
    if not animal:
        m = db.execute("SELECT animal FROM estacao_matrizes WHERE estacao_id=? AND brinco=?",
                       (est["id"], doadora)).fetchone()
        animal = m["animal"] if m else None
    return {
        "sessao": sessao, "data": dados.data_iso(d.get("data"), "data da aspiração"),
        "doadora": doadora, "animal": animal,
        "touro1": _maiusc(d.get("touro1")), "touro2": _maiusc(d.get("touro2")),
        "touro3": _maiusc(d.get("touro3")), "laboratorio": dados.txt(d.get("laboratorio")),
        "oocitos_totais": totais, "oocitos_viaveis": viaveis,
        "embrioes": embrioes, "congelados": congelados, "obs": dados.txt(d.get("obs")),
    }


def _sem_tes(coluna, rotulo):
    def checar(db, est, rid):
        n = db.execute(f"SELECT COUNT(*) FROM estacao_tes WHERE {coluna}=?", (rid,)).fetchone()[0]
        if n:
            raise ErroDados(f"Há {n} transferência(s) ligada(s) a {rotulo}. Exclua-as antes.", 409)
    return checar


_crud("receptoras", "estacao_receptoras", _campos_receptora,
      _sem_tes("receptora_id", "esta receptora"))
_crud("aspiracoes", "estacao_aspiracoes", _campos_aspiracao,
      _sem_tes("aspiracao_id", "esta sessão"))


@estacao_bp.route("/api/te")
@api()
def api_te(db, est):
    e = dados.carregar(db, est["id"])
    ctx = calculo.avaliar(e)
    p, prot, tes_av = ctx["p"], ctx["prot"], ctx["tes_av"]
    receptoras = calculo.avaliar_receptoras(e, tes_av)
    for r in receptoras:
        d0 = calculo.para_data(r.get("d0_protocolo"))
        r["te_prevista"] = calculo.iso(
            d0 + timedelta(days=int(p["dias_d0_te"]))) if d0 else None
    brincos = {r["id"]: r["brinco"] for r in e["receptoras"]}
    sessoes = {a["id"]: a["sessao"] for a in e["aspiracoes"]}
    tes = [{**t, **av, "receptora": brincos.get(t["receptora_id"]),
            "sessao": sessoes.get(t["aspiracao_id"])} for t, av in tes_av]
    estoque = [dict(r) for r in db.execute("""
        SELECT id, doadora, touro, tipo_semen, dt_opu, dt_vitrificacao, qtd_atual
        FROM embriao_lote WHERE qtd_atual > 0 ORDER BY doadora, touro, id
    """)]
    doadoras = [{"brinco": m["brinco"], "animal": m["animal"]}
                for m in e["matrizes"] if m["doadora"]]
    return {
        "aspiracoes": calculo.avaliar_aspiracoes(e, p, prot, ctx["precos"], tes_av),
        "tes": tes,
        "receptoras": receptoras,
        "estoque": estoque,
        "custo_receptora": prot["receptora"] + p["custo_inovulacao"],
        "opcoes": {
            "touros": sorted(l["touro"] for l in ctx["semen"] if l["touro"]),
            "doadoras": doadoras,
            "situacoes_receptora": calculo.SITUACOES_RECEPTORA,
            "proxima_sessao": dados.proxima_sessao(db, est["id"]),
            "veterinario_padrao": p["veterinario_te"],
        },
        "hoje": calculo.iso(ctx["hoje"]),
    }


@estacao_bp.route("/api/tes", methods=["POST"])
@api()
def api_te_criar(db, est):
    return {"ok": True, "id": dados.salvar_te(db, est, _corpo(), usuario_id=session.get("user_id"))}


@estacao_bp.route("/api/tes/<int:tid>", methods=["PUT"])
@api()
def api_te_editar(db, est, tid):
    dados.salvar_te(db, est, _corpo(), te_id=tid, usuario_id=session.get("user_id"))
    return {"ok": True}


@estacao_bp.route("/api/tes/<int:tid>", methods=["DELETE"])
@api()
def api_te_excluir(db, est, tid):
    dados.excluir_te(db, est["id"], tid)
    return {"ok": True}


# ── agenda ──────────────────────────────────────────────────────────

@estacao_bp.route("/api/agenda")
@api()
def api_agenda(db, est):
    e = dados.carregar(db, est["id"])
    ctx = calculo.avaliar(e)
    return {
        "eventos": calculo.agenda(e, ctx["p"], ctx["tes_av"], ctx["hoje"]),
        "lotes": calculo.calendario_lotes(e, ctx["p"], ctx["pares"]),
        "hoje": calculo.iso(ctx["hoje"]),
    }


@estacao_bp.route("/api/lotes/<int:lid>", methods=["PUT"])
@api()
def api_lote_editar(db, est, lid):
    """Troca o D0 da R1 e/ou o nome do lote (só o que vier no corpo)."""
    d = _corpo()
    if "nome" in d:
        dados.renomear_lote(db, est["id"], lid, d.get("nome"))
    if "d0_r1" in d:
        d0 = dados.data_iso(d.get("d0_r1"), "data do D0")
        cur = db.execute("UPDATE estacao_lotes SET d0_r1=? WHERE id=? AND estacao_id=?",
                         (d0, lid, est["id"]))
        if cur.rowcount == 0:
            raise ErroDados("Lote não encontrado.", 404)
    return {"ok": True}


# ── configuração ────────────────────────────────────────────────────

@estacao_bp.route("/api/config")
@api(precisa_estacao=False)
def api_config(db, est):
    gravados = {}
    if est:
        gravados = {r["chave"]: r["valor"] for r in db.execute(
            "SELECT chave, valor FROM estacao_parametros WHERE estacao_id=?", (est["id"],))}
    valores = calculo.params_completos(gravados)
    parametros = [{"chave": c, "rotulo": rot, "grupo": grupo, "tipo": tipo,
                   "valor": valores[c], "padrao": padrao}
                  for c, (padrao, rot, grupo, tipo) in calculo.PARAMETROS.items()]
    return {"estacao": est, "estacoes": dados.listar_estacoes(db),
            "parametros": parametros, "master": _eh_master()}


@estacao_bp.route("/api/parametros", methods=["PUT"])
@api()
def api_parametros(db, est):
    for chave, valor in _corpo().items():
        if chave not in calculo.PARAMETROS:
            raise ErroDados(f"Parâmetro desconhecido: {chave}.")
        rotulo, tipo = calculo.PARAMETROS[chave][1], calculo.PARAMETROS[chave][3]
        if tipo == "txt":
            gravar = dados.txt(valor)
            if chave in ("inseminador_padrao", "veterinario_te"):
                atual = dados.parametros(db, est["id"])[chave]
                if (gravar or calculo.PARAMETROS[chave][0]) != atual:
                    dados.carimbar_equipe(db, est["id"], chave, atual)
        else:
            n = dados.numero(valor, rotulo)
            if tipo == "pct" and n is not None and n > 1:
                raise ErroDados(f"{rotulo}: use um percentual entre 0 e 100.")
            if tipo == "int" and n is not None:
                if n != int(n) or n > DIAS_MAXIMO:
                    raise ErroDados(f"{rotulo}: use um número inteiro de dias, até {DIAS_MAXIMO}.")
                n = int(n)
            gravar = None if n is None else repr(n)
        if gravar is None:
            db.execute("DELETE FROM estacao_parametros WHERE estacao_id=? AND chave=?",
                       (est["id"], chave))
        else:
            db.execute("""
                INSERT INTO estacao_parametros (estacao_id, chave, valor) VALUES (?,?,?)
                ON CONFLICT(estacao_id, chave) DO UPDATE SET valor=excluded.valor
            """, (est["id"], chave, gravar))
    return {"ok": True}


@estacao_bp.route("/api/estacao", methods=["PUT"])
@api()
def api_estacao_editar(db, est):
    d = _corpo()
    db.execute("UPDATE estacoes SET dt_inicio=?, dt_fim=? WHERE id=?", (
        dados.data_iso(d.get("dt_inicio"), "data de início"),
        dados.data_iso(d.get("dt_fim"), "data de fim"), est["id"]))
    return {"ok": True}


@estacao_bp.route("/api/estacoes", methods=["POST"])
@api(precisa_estacao=False, master=True)
def api_estacao_criar(db, est):
    d = _corpo()
    eid = dados.criar_estacao(db, d.get("nome"),
                              dados.data_iso(d.get("dt_inicio"), "data de início"),
                              dados.data_iso(d.get("dt_fim"), "data de fim"))
    return {"ok": True, "id": eid}


@estacao_bp.route("/api/estacoes/<int:eid>/ativar", methods=["POST"])
@api(precisa_estacao=False, master=True)
def api_estacao_ativar(db, est, eid):
    dados.ativar_estacao(db, eid)
    return {"ok": True}


@estacao_bp.route("/api/importar", methods=["POST"])
@api(precisa_estacao=False, master=True)
def api_importar(db, est):
    """Prévia (padrão) ou gravação (`confirmar=1`) da planilha da estação."""
    arquivo = request.files.get("arquivo")
    if not arquivo or not arquivo.filename:
        raise ErroDados("Selecione a planilha (.xlsx).")
    if not arquivo.filename.lower().endswith(".xlsx"):
        raise ErroDados("Envie a planilha no formato .xlsx.")
    conteudo = arquivo.read(TAMANHO_MAXIMO_PLANILHA + 1)
    if len(conteudo) > TAMANHO_MAXIMO_PLANILHA:
        raise ErroDados("Arquivo grande demais para uma planilha de estação (limite de 15 MB).")
    planilha = importador.ler_planilha(io.BytesIO(conteudo))
    nome = dados.txt(request.form.get("nome")) or planilha["nome"]
    existente = None
    if nome:
        row = db.execute("""
            SELECT e.id, (SELECT COUNT(*) FROM estacao_matrizes m WHERE m.estacao_id=e.id) AS n
            FROM estacoes e WHERE e.nome=?""", (nome,)).fetchone()
        if row:
            existente = {"id": row["id"], "matrizes": row["n"]}
    resposta = {"nome": nome, "contagens": importador.contagens(planilha),
                "avisos": planilha["avisos"], "existente": existente, "gravado": False}
    if request.form.get("confirmar") == "1":
        resposta["estacao_id"] = importador.gravar(
            db, planilha, nome=nome, usuario_id=session.get("user_id"))
        resposta["gravado"] = True
    return resposta


# rotas do lançamento por foto (usam os decoradores acima)
from estacao import fotos_rotas  # noqa: E402,F401
