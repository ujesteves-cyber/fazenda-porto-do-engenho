"""Rotas do lançamento por foto: envio, leitura, conferência e gravação."""
import io
import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from flask import abort, current_app, redirect, request, send_file, session, url_for

from estacao import dados, fotos
from estacao.dados import ErroDados
from estacao.routes import _corpo, _render, api, estacao_bp, pagina

MAXIMO_ARQUIVOS = 12
TAMANHO_MAXIMO_ARQUIVO = 15 * 1024 * 1024
LADO_MAXIMO = 2400              # px: sobra para ler letra de caderno e cabe no limite da IA
MINUTOS_LENDO = 10              # depois disso a leitura é dada como interrompida
LEITURAS_EM_PARALELO = 3

ABERTAS = ("conferir", "erro")
MSG_INTERROMPIDA = ("A leitura demorou demais ou foi interrompida. "
                    "Mande ler de novo ou digite a folha à mão.")


# ── arquivos ────────────────────────────────────────────────────────

def _pasta():
    pasta = current_app.config.get("ESTACAO_FOTOS_DIR") or os.path.join(
        current_app.extensions["fpe_data_dir"](), "estacao_fotos")
    os.makedirs(pasta, exist_ok=True)
    return pasta


def _preparar(conteudo, nome):
    """PDF passa como veio; imagem vira JPEG em pé, no tamanho que a leitura precisa."""
    if conteudo[:5] == b"%PDF-":
        return {"mime": "application/pdf", "ext": "pdf", "dados": conteudo}
    try:
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(conteudo)) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
            saida = io.BytesIO()
            img.save(saida, "JPEG", quality=85)
    except Exception:
        raise ErroDados(f"{nome}: não deu para abrir. Envie foto (JPG ou PNG) ou PDF.")
    return {"mime": "image/jpeg", "ext": "jpg", "dados": saida.getvalue()}


def _apagar_arquivos(arquivos):
    pasta = _pasta()
    for a in arquivos:
        try:
            os.remove(os.path.join(pasta, os.path.basename(a["arquivo"])))
        except OSError:
            pass


# ── leitura (fora da requisição) ────────────────────────────────────

def _ler_folha(db, foto_id):
    row = db.execute("SELECT * FROM estacao_fotos WHERE id=? AND status='lendo'",
                     (foto_id,)).fetchone()
    if not row:
        return
    pasta = _pasta()
    try:
        arquivos = []
        for a in json.loads(row["arquivos"]):
            with open(os.path.join(pasta, os.path.basename(a["arquivo"])), "rb") as f:
                arquivos.append({"mime": a["mime"], "dados": f.read()})
        contexto = fotos.contexto_de_leitura(db, row["estacao_id"])
        leitura = fotos.ler(arquivos, contexto)
        folha = fotos.folha_da_leitura(leitura, contexto["touros"])
        if not folha["linhas"]:
            raise fotos.ErroLeitura(
                "Não encontrei nenhuma linha de animal nesta folha. Confira a foto, "
                "mande ler de novo ou digite à mão.")
        valores = ("conferir", json.dumps(leitura, ensure_ascii=False),
                   json.dumps(folha, ensure_ascii=False), None)
    except fotos.ErroLeitura as e:
        valores = ("erro", None, None, str(e))
    except Exception:
        current_app.logger.exception("Leitura da folha %s falhou", foto_id)
        valores = ("erro", None, None, "A leitura falhou por um erro inesperado. "
                                       "Mande ler de novo ou digite a folha à mão.")
    # só grava se ninguém mexeu na folha enquanto a leitura corria
    db.execute("""UPDATE estacao_fotos SET status=?, leitura=?, rascunho=?, erro=?
                  WHERE id=? AND status='lendo' AND tentativa=?""",
               valores + (foto_id, row["tentativa"]))
    db.commit()


def _processar(app, foto_id):
    with app.app_context():
        _ler_folha(app.extensions["fpe_get_db"](), foto_id)


def _disparar(ids):
    """Lê as folhas sem prender a requisição (nos testes, lê na hora)."""
    app = current_app._get_current_object()
    if app.config.get("TESTING"):
        for foto_id in ids:
            _processar(app, foto_id)
        return

    def trabalho():
        with ThreadPoolExecutor(max_workers=LEITURAS_EM_PARALELO) as pool:
            list(pool.map(lambda i: _processar(app, i), ids))

    threading.Thread(target=trabalho, daemon=True).start()


# ── apresentação ────────────────────────────────────────────────────

_SELECAO = f"""
    SELECT f.*, c.nome AS criado_por_nome, k.nome AS confirmado_por_nome,
           (f.status = 'lendo' AND
            (julianday('now') - julianday(f.lendo_desde)) * 1440 > {MINUTOS_LENDO}) AS parada
    FROM estacao_fotos f
    LEFT JOIN usuarios c ON c.id = f.created_by
    LEFT JOIN usuarios k ON k.id = f.confirmado_por
"""


def _utc(v):
    return v.replace(" ", "T") + "Z" if v else None


def _item(row):
    rascunho = json.loads(row["rascunho"] or "null") or {}
    arquivos = json.loads(row["arquivos"] or "[]")
    status, erro = row["status"], row["erro"]
    if row["parada"]:
        status, erro = "erro", MSG_INTERROMPIDA
    return {
        "id": row["id"], "status": status, "erro": erro,
        "tipo": rascunho.get("tipo") or "",
        "tipo_nome": fotos.TIPOS.get(rascunho.get("tipo"), ""),
        "titulo": rascunho.get("titulo") or "",
        "data": rascunho.get("data") or rascunho.get("d10") or rascunho.get("d0") or "",
        "linhas": len(rascunho.get("linhas") or []),
        "arquivos": [{"n": i, "nome": a.get("nome") or "", "pdf": a["mime"] == "application/pdf"}
                     for i, a in enumerate(arquivos)],
        "criado_em": _utc(row["created_at"]), "criado_por": row["criado_por_nome"],
        "confirmado_em": _utc(row["confirmado_em"]), "confirmado_por": row["confirmado_por_nome"],
        "resumo": json.loads(row["resumo"] or "null"),
    }


def _folha(db, est, foto_id):
    row = db.execute(_SELECAO + " WHERE f.id=? AND f.estacao_id=?",
                     (foto_id, est["id"])).fetchone()
    if not row:
        raise ErroDados("Folha não encontrada.", 404)
    return row


def _folha_aberta(db, est, foto_id):
    """Folha que ainda pode ser conferida, relida ou lançada."""
    row = _folha(db, est, foto_id)
    if row["status"] == "lancada":
        raise ErroDados("Esta folha já foi lançada.", 409)
    if row["status"] == "lendo" and not row["parada"]:
        raise ErroDados("A folha ainda está sendo lida. Aguarde um instante.", 409)
    return row


# ── página ──────────────────────────────────────────────────────────

@estacao_bp.route("/fotos")
@pagina
def pagina_fotos():
    return _render("estacao_fotos.html", "fotos")


# ── API ─────────────────────────────────────────────────────────────

@estacao_bp.route("/api/fotos")
@api()
def api_fotos(db, est):
    abertas = db.execute(_SELECAO + """
        WHERE f.estacao_id=? AND f.status != 'lancada' ORDER BY f.id DESC""", (est["id"],))
    lancadas = db.execute(_SELECAO + """
        WHERE f.estacao_id=? AND f.status = 'lancada'
        ORDER BY f.confirmado_em DESC, f.id DESC LIMIT 40""", (est["id"],))
    return {"abertas": [_item(r) for r in abertas], "lancadas": [_item(r) for r in lancadas],
            "ia_configurada": bool(os.getenv("ANTHROPIC_API_KEY"))}


@estacao_bp.route("/api/fotos", methods=["POST"])
@api()
def api_fotos_enviar(db, est):
    """Recebe fotos/PDFs. `mesma_folha=1`: são páginas de uma folha só."""
    enviados = [a for a in request.files.getlist("arquivos") if a and a.filename]
    if not enviados:
        raise ErroDados("Escolha ao menos uma foto ou PDF.")
    if len(enviados) > MAXIMO_ARQUIVOS:
        raise ErroDados(f"Envie no máximo {MAXIMO_ARQUIVOS} arquivos por vez.")
    prontos = []
    for a in enviados:
        conteudo = a.read(TAMANHO_MAXIMO_ARQUIVO + 1)
        if len(conteudo) > TAMANHO_MAXIMO_ARQUIVO:
            raise ErroDados(f"{a.filename}: arquivo grande demais (limite de 15 MB).")
        prontos.append({**_preparar(conteudo, a.filename), "nome": a.filename[:120]})

    juntos = request.form.get("mesma_folha") == "1" and len(prontos) > 1
    grupos = [prontos] if juntos else [[p] for p in prontos]
    pasta, gravados, ids = _pasta(), [], []
    try:
        for grupo in grupos:
            registro = []
            for p in grupo:
                arquivo = f"{uuid.uuid4().hex}.{p['ext']}"
                with open(os.path.join(pasta, arquivo), "wb") as f:
                    f.write(p["dados"])
                registro.append({"arquivo": arquivo, "mime": p["mime"], "nome": p["nome"]})
                gravados.append(registro[-1])
            cur = db.execute(
                "INSERT INTO estacao_fotos (estacao_id, arquivos, created_by) VALUES (?,?,?)",
                (est["id"], json.dumps(registro, ensure_ascii=False), session.get("user_id")))
            ids.append(cur.lastrowid)
        db.commit()
    except Exception:
        db.rollback()
        _apagar_arquivos(gravados)
        raise
    _disparar(ids)
    return {"ids": ids}


def _opcoes(db, est):
    p = dados.parametros(db, est["id"])
    ctx = fotos.contexto_de_leitura(db, est["id"])
    doadoras = [r["brinco"] for r in db.execute(
        """SELECT brinco FROM estacao_matrizes WHERE estacao_id=? AND doadora='S'
           UNION SELECT doadora FROM estacao_aspiracoes WHERE estacao_id=? ORDER BY 1""",
        (est["id"], est["id"]))]
    return {
        "tipos": [{"id": k, "nome": v} for k, v in fotos.TIPOS.items()],
        "touros": ctx["touros"], "matrizes": ctx["brincos"], "receptoras": ctx["receptoras"],
        "doadoras": doadoras,
        "inseminador_padrao": p["inseminador_padrao"], "veterinario_te": p["veterinario_te"],
        "dias_iatf": int(p["dias_iatf"]),
    }


@estacao_bp.route("/api/fotos/<int:fid>")
@api()
def api_foto(db, est, fid):
    row = _folha(db, est, fid)
    item = _item(row)
    rascunho = json.loads(row["rascunho"] or "null")
    if item["status"] == "lancada":
        folha = rascunho
    elif item["status"] == "lendo":
        folha = None
    else:
        folha, _ = fotos.planejar(db, est, fotos.limpar_folha(rascunho))
    return {"foto": item, "folha": folha, "opcoes": _opcoes(db, est)}


@estacao_bp.route("/api/fotos/<int:fid>/conferir", methods=["POST"])
@api()
def api_foto_conferir(db, est, fid):
    """Guarda a folha como está na tela e devolve a conferência contra o banco."""
    _folha_aberta(db, est, fid)
    folha = fotos.limpar_folha(_corpo().get("folha"))
    db.execute("UPDATE estacao_fotos SET status='conferir', rascunho=?, erro=NULL WHERE id=?",
               (json.dumps(folha, ensure_ascii=False), fid))
    conferida, _ = fotos.planejar(db, est, folha)
    return {"folha": conferida}


@estacao_bp.route("/api/fotos/<int:fid>/lancar", methods=["POST"])
@api()
def api_foto_lancar(db, est, fid):
    _folha_aberta(db, est, fid)
    folha = fotos.limpar_folha(_corpo().get("folha"))
    # marca a folha antes de gravar: se duas pessoas confirmarem juntas, só uma lança
    # (um erro no lançamento desfaz a transação e a folha volta a ficar aberta)
    marcou = db.execute("""
        UPDATE estacao_fotos SET status='lancada', erro=NULL, confirmado_por=?,
               confirmado_em=CURRENT_TIMESTAMP
        WHERE id=? AND status != 'lancada'""", (session.get("user_id"), fid))
    if not marcou.rowcount:
        raise ErroDados("Esta folha já foi lançada.", 409)
    feito, conferida = fotos.lancar(db, est, folha, usuario_id=session.get("user_id"))
    db.execute("UPDATE estacao_fotos SET rascunho=?, resumo=? WHERE id=?",
               (json.dumps(conferida, ensure_ascii=False),
                json.dumps(feito, ensure_ascii=False), fid))
    return {"resumo": feito}


@estacao_bp.route("/api/fotos/<int:fid>/reler", methods=["POST"])
@api()
def api_foto_reler(db, est, fid):
    _folha_aberta(db, est, fid)
    db.execute("""UPDATE estacao_fotos SET status='lendo', erro=NULL,
                  lendo_desde=CURRENT_TIMESTAMP, tentativa=tentativa+1 WHERE id=?""", (fid,))
    db.commit()
    _disparar([fid])
    return {"ok": True}


@estacao_bp.route("/api/fotos/<int:fid>", methods=["DELETE"])
@api()
def api_foto_excluir(db, est, fid):
    row = _folha(db, est, fid)
    if row["status"] == "lancada":
        raise ErroDados("Folha já lançada fica no histórico e não pode ser descartada.", 409)
    db.execute("DELETE FROM estacao_fotos WHERE id=?", (fid,))
    _apagar_arquivos(json.loads(row["arquivos"] or "[]"))
    return {"ok": True}


@estacao_bp.route("/api/fotos/<int:fid>/arquivo/<int:n>")
def api_foto_arquivo(fid, n):
    if "user_id" not in session:
        return redirect(url_for("login", next=request.url))
    row = current_app.extensions["fpe_get_db"]().execute(
        "SELECT arquivos FROM estacao_fotos WHERE id=?", (fid,)).fetchone()
    arquivos = json.loads(row["arquivos"]) if row else []
    if not 0 <= n < len(arquivos):
        abort(404)
    caminho = os.path.join(_pasta(), os.path.basename(arquivos[n]["arquivo"]))
    if not os.path.isfile(caminho):
        abort(404)
    resposta = send_file(caminho, mimetype=arquivos[n]["mime"], max_age=3600)
    resposta.headers["Cache-Control"] = "private, max-age=3600"
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    return resposta
