# Catálogo público interativo de touros — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dar ao cliente comprador um catálogo web interativo de touros, acessível por link com token secreto, onde ele navega, vê fichas, seleciona touros e baixa um PDF de orçamento com o total.

**Architecture:** Página Flask server-rendered (`/c/<token>`) com carrinho em JavaScript; o PDF do orçamento é gerado no servidor com ReportLab (reaproveitando `pecia_pdf.py`) e enviado em streaming. Um token único, guardado em `catalogo_config`, controla o acesso. Preço por touro fica numa coluna nova `preco` em `estoque_touros`.

**Tech Stack:** Python 3 / Flask, SQLite, ReportLab, pytest. Sem dependências novas.

**Spec:** `docs/superpowers/specs/2026-05-18-catalogo-publico-touros-design.md`

---

## Estrutura de arquivos

| Arquivo | Responsabilidade | Ação |
|---|---|---|
| `schema.sql` | Coluna `preco` + tabela `catalogo_config` | Modificar |
| `app.py` | Migração, helpers, rotas internas e públicas | Modificar |
| `pecia_pdf.py` | Função do PDF de orçamento | Modificar |
| `templates/catalogo_publico.html` | Página interativa do cliente | Criar |
| `templates/catalogo_indisponivel.html` | Página de token inválido | Criar |
| `templates/estoque_grupo.html` | Campo de preço na edição do touro | Modificar |
| `templates/estoque.html` | Painel do link do catálogo | Modificar |
| `tests/test_catalogo.py` | Testes do recurso | Criar |

Os testes rodam **a partir da raiz do projeto** (`pytest` lê `schema.sql` por caminho relativo): `pytest tests/test_catalogo.py -v`.

---

## Task 1: Schema — coluna `preco` e tabela `catalogo_config`

**Files:**
- Modify: `schema.sql`
- Modify: `app.py` (função `init_db`)
- Create: `tests/test_catalogo.py`

- [ ] **Step 1: Adicionar a coluna `preco` ao `estoque_touros` no schema**

Em `schema.sql`, no `CREATE TABLE IF NOT EXISTS estoque_touros`, adicione a linha `preco` logo após `valor_venda`:

```sql
    vendido     INTEGER DEFAULT 0,
    data_venda  TEXT,
    valor_venda REAL,
    preco       REAL,
    obs         TEXT,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(brinco, grupo_id)
);
```

- [ ] **Step 2: Adicionar a tabela `catalogo_config` ao schema**

Em `schema.sql`, ao final do arquivo (depois do bloco de Estoque de Embriões), adicione:

```sql

-- =========================================================
-- Catálogo público de touros
-- =========================================================

CREATE TABLE IF NOT EXISTS catalogo_config (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    token       TEXT NOT NULL,
    titulo      TEXT DEFAULT 'Catálogo de Touros',
    ativo       INTEGER DEFAULT 1,
    updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

- [ ] **Step 3: Migração da coluna `preco` para bancos legados**

Em `app.py`, dentro de `init_db()`, logo após a linha
`db.execute("CREATE INDEX IF NOT EXISTS idx_req_itens_cat ON requisicoes_itens(item_catalogo_id)")`,
adicione:

```python
    # Migração: coluna `preco` em estoque_touros (bancos legados)
    cols = [r[1] for r in db.execute("PRAGMA table_info(estoque_touros)").fetchall()]
    if 'preco' not in cols:
        db.execute("ALTER TABLE estoque_touros ADD COLUMN preco REAL")
```

- [ ] **Step 4: Criar `tests/test_catalogo.py` com a fixture e os primeiros testes**

Crie o arquivo `tests/test_catalogo.py` com este conteúdo:

```python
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
                'peso', 'data_nasc', 'pai', 'preco', 'vendido']
        defaults = {
            'brinco': 'A1', 'grupo_id': 1, 'iciagen': 0.50, 'idesm': 0.30,
            'rmat': 0.20, 'ifrig': 0.10, 'peso': 480, 'data_nasc': '01/01/2023',
            'pai': 'TOURO PAI', 'preco': 10000.0, 'vendido': 0,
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
```

- [ ] **Step 5: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS (2 testes — `test_schema_tem_coluna_preco`, `test_schema_tem_tabela_catalogo_config`)

- [ ] **Step 6: Commit**

```bash
git add schema.sql app.py tests/test_catalogo.py
git commit -m "feat(catalogo): add preco column and catalogo_config table"
```

---

## Task 2: Helper `_catalogo_config` e seed no boot

**Files:**
- Modify: `app.py`
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever o teste do helper**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_catalogo_config_helper_cria_e_reusa(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        c1 = flask_app_module._catalogo_config(db)
        c2 = flask_app_module._catalogo_config(db)
        assert c1["token"]
        assert len(c1["token"]) >= 12
        assert c1["token"] == c2["token"]  # idempotente
```

- [ ] **Step 2: Rodar o teste — deve falhar**

Run: `pytest tests/test_catalogo.py::test_catalogo_config_helper_cria_e_reusa -v`
Expected: FAIL com `AttributeError: module 'app' has no attribute '_catalogo_config'`

- [ ] **Step 3: Adicionar `import secrets`**

Em `app.py`, no topo, junto aos imports da stdlib (perto de `import json`), adicione:

```python
import secrets
```

- [ ] **Step 4: Escrever o helper `_catalogo_config`**

Em `app.py`, na seção de rotas de estoque (logo antes de `@app.route('/api/estoque/grupos')`), adicione:

```python
def _catalogo_config(db):
    """Retorna a linha única de catalogo_config, criando-a com um token
    novo se ainda não existir. Idempotente."""
    row = db.execute("SELECT * FROM catalogo_config WHERE id=1").fetchone()
    if row is None:
        db.execute(
            "INSERT INTO catalogo_config (id, token) VALUES (1, ?)",
            (secrets.token_urlsafe(12),)
        )
        db.commit()
        row = db.execute("SELECT * FROM catalogo_config WHERE id=1").fetchone()
    return row
```

- [ ] **Step 5: Semear a configuração no `init_db()`**

Em `app.py`, dentro de `init_db()`, logo antes da linha `db.commit()` final, adicione:

```python
    # Bootstrap da configuração do catálogo público
    cfg = db.execute("SELECT id FROM catalogo_config WHERE id=1").fetchone()
    if cfg is None:
        db.execute(
            "INSERT INTO catalogo_config (id, token) VALUES (1, ?)",
            (secrets.token_urlsafe(12),)
        )
```

- [ ] **Step 6: Rodar o teste — deve passar**

Run: `pytest tests/test_catalogo.py::test_catalogo_config_helper_cria_e_reusa -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(catalogo): add _catalogo_config helper with token seeding"
```

---

## Task 3: `api_estoque_editar` aceita `preco`

**Files:**
- Modify: `app.py` (função `api_estoque_editar`, por volta da linha 1671)
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever o teste**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_estoque_editar_aceita_preco(client):
    _insert_touro(client, brinco="A12", preco=None)
    r = client.put("/api/estoque/1", json={"preco": "12500.50"})
    assert r.status_code == 200
    with client.application.app_context():
        db = flask_app_module.get_db()
        row = db.execute("SELECT preco FROM estoque_touros WHERE id=1").fetchone()
        assert row["preco"] == 12500.50
```

- [ ] **Step 2: Rodar o teste — deve falhar**

Run: `pytest tests/test_catalogo.py::test_estoque_editar_aceita_preco -v`
Expected: FAIL (a coluna não é atualizada — `preco` permanece `None`)

- [ ] **Step 3: Adicionar `preco` aos campos editáveis**

Em `app.py`, na função `api_estoque_editar`, substitua o bloco da lista `allowed` e a conversão de float por:

```python
    allowed = ['brinco', 'data_nasc', 'pai', 'avo_paterno', 'avo_materno',
               'idesm', 'iciagen', 'rmat', 'ifrig', 'peso', 'data_pesagem',
               'obs', 'preco']
    for f in allowed:
        if f in data:
            fields.append(f"{f}=?")
            val = data[f]
            if f in ('idesm', 'iciagen', 'rmat', 'ifrig', 'peso', 'preco'):
                val = safe_float(val)
            elif val == '':
                val = None
            params.append(val)
```

- [ ] **Step 4: Rodar o teste — deve passar**

Run: `pytest tests/test_catalogo.py::test_estoque_editar_aceita_preco -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(catalogo): allow editing touro preco via api_estoque_editar"
```

---

## Task 4: Endpoints internos de configuração do catálogo

**Files:**
- Modify: `app.py`
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever os testes**

Adicione ao final de `tests/test_catalogo.py`:

```python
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
```

- [ ] **Step 2: Rodar os testes — devem falhar**

Run: `pytest tests/test_catalogo.py -k "config_endpoint or config_salvar or regenerar" -v`
Expected: FAIL com 404 (rotas não existem)

- [ ] **Step 3: Implementar os três endpoints**

Em `app.py`, logo após o helper `_catalogo_config` (Task 2), adicione:

```python
@app.route('/api/catalogo/config')
@api_login_required
def api_catalogo_config():
    db = get_db()
    cfg = _catalogo_config(db)
    return jsonify({
        'token': cfg['token'],
        'titulo': cfg['titulo'],
        'ativo': bool(cfg['ativo']),
        'url': request.host_url.rstrip('/') + '/c/' + cfg['token'],
        'updated_at': cfg['updated_at'],
    })


@app.route('/api/catalogo/config', methods=['POST'])
@api_login_required
def api_catalogo_config_salvar():
    db = get_db()
    _catalogo_config(db)
    data = request.get_json(silent=True) or {}
    fields, params = [], []
    if 'titulo' in data:
        fields.append('titulo=?')
        params.append((data['titulo'] or '').strip() or 'Catálogo de Touros')
    if 'ativo' in data:
        fields.append('ativo=?')
        params.append(1 if data['ativo'] else 0)
    if not fields:
        return jsonify({'erro': 'Nenhum campo para atualizar'}), 400
    fields.append('updated_at=CURRENT_TIMESTAMP')
    db.execute(f"UPDATE catalogo_config SET {', '.join(fields)} WHERE id=1", params)
    db.commit()
    return jsonify({'ok': True})


@app.route('/api/catalogo/regenerar', methods=['POST'])
@api_master_required
def api_catalogo_regenerar():
    db = get_db()
    _catalogo_config(db)
    novo = secrets.token_urlsafe(12)
    db.execute(
        "UPDATE catalogo_config SET token=?, updated_at=CURRENT_TIMESTAMP WHERE id=1",
        (novo,)
    )
    db.commit()
    return jsonify({
        'ok': True,
        'token': novo,
        'url': request.host_url.rstrip('/') + '/c/' + novo,
    })
```

- [ ] **Step 4: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -k "config_endpoint or config_salvar or regenerar" -v`
Expected: PASS (3 testes)

- [ ] **Step 5: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(catalogo): add internal config endpoints (get/save/regenerate)"
```

---

## Task 5: Helper `_catalogo_valido` e endpoint público de dados

**Files:**
- Modify: `app.py`
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever os testes**

Adicione ao final de `tests/test_catalogo.py`:

```python
def _token(client):
    return client.get("/api/catalogo/config").json["token"]


def test_catalogo_dados_token_invalido_404(client):
    assert client.get("/c/tokenfalso/dados").status_code == 404


def test_catalogo_dados_so_disponiveis(client):
    token = _token(client)
    _insert_touro(client, brinco="DISP", vendido=0, preco=10000)
    _insert_touro(client, brinco="VEND", vendido=1, preco=9000)
    r = client.get(f"/c/{token}/dados")
    assert r.status_code == 200
    brincos = [t["brinco"] for t in r.json["touros"]]
    assert "DISP" in brincos
    assert "VEND" not in brincos


def test_catalogo_dados_inativo_404(client):
    token = _token(client)
    client.post("/api/catalogo/config", json={"ativo": False})
    assert client.get(f"/c/{token}/dados").status_code == 404
```

- [ ] **Step 2: Rodar os testes — devem falhar**

Run: `pytest tests/test_catalogo.py -k "dados" -v`
Expected: FAIL com 404 em todos (a rota `/c/<token>/dados` não existe ainda — mesmo o teste do "token inválido" falha porque retorna a página 404 padrão, não a esperada; confirme que os outros dois falham por rota inexistente)

- [ ] **Step 3: Implementar o helper e o endpoint de dados**

Em `app.py`, logo após `api_catalogo_regenerar` (Task 4), adicione:

```python
def _catalogo_valido(token):
    """Retorna a config do catálogo se o token bate e o catálogo está
    ativo; senão None."""
    if not token:
        return None
    db = get_db()
    return db.execute(
        "SELECT * FROM catalogo_config WHERE token=? AND ativo=1", (token,)
    ).fetchone()


@app.route('/c/<token>/dados')
def catalogo_publico_dados(token):
    cfg = _catalogo_valido(token)
    if not cfg:
        return jsonify({'erro': 'Catálogo não disponível'}), 404
    db = get_db()
    rows = db.execute("""
        SELECT et.id, et.brinco, et.data_nasc, et.pai, et.avo_paterno,
               et.avo_materno, et.idesm, et.iciagen, et.rmat, et.ifrig,
               et.peso, et.data_pesagem, et.preco,
               COALESCE(eg.nome, 'Sem safra') AS grupo
        FROM estoque_touros et
        LEFT JOIN estoque_grupos eg ON eg.id = et.grupo_id
        WHERE et.vendido = 0
        ORDER BY eg.nome, et.iciagen IS NULL, et.iciagen DESC
    """).fetchall()
    return jsonify({
        'titulo': cfg['titulo'],
        'touros': [dict(r) for r in rows],
    })
```

- [ ] **Step 4: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -k "dados" -v`
Expected: PASS (3 testes)

- [ ] **Step 5: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(catalogo): add public catalog data endpoint"
```

---

## Task 6: Função `gerar_pdf_orcamento_touros` no `pecia_pdf.py`

**Files:**
- Modify: `pecia_pdf.py`
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever os testes**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_orcamento_pdf_gera_bytes(client):
    _insert_touro(client, brinco="A1", preco=10000, vendido=0)
    _insert_touro(client, brinco="A2", preco=5000, vendido=0)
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
    _insert_touro(client, brinco="SP", preco=None, vendido=0)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1], None)
        assert buf is None
        assert 'preço' in erro.lower() or 'preco' in erro.lower()
```

- [ ] **Step 2: Rodar os testes — devem falhar**

Run: `pytest tests/test_catalogo.py -k "orcamento_pdf" -v`
Expected: FAIL com `ImportError: cannot import name 'gerar_pdf_orcamento_touros'`

- [ ] **Step 3: Adicionar o import de `BytesIO`**

No topo de `pecia_pdf.py`, logo após `from datetime import datetime`, adicione:

```python
from io import BytesIO
```

- [ ] **Step 4: Adicionar o helper `_fmt_money`**

Em `pecia_pdf.py`, logo após a função `_fmt`, adicione:

```python
def _fmt_money(v):
    """Formata um número como Real brasileiro: 12500.5 -> 'R$ 12.500,50'."""
    if v is None:
        return '-'
    try:
        s = f'{float(v):,.2f}'
        return 'R$ ' + s.replace(',', '#').replace('.', ',').replace('#', '.')
    except (TypeError, ValueError):
        return str(v)
```

- [ ] **Step 5: Escrever a função `gerar_pdf_orcamento_touros`**

Ao final de `pecia_pdf.py`, adicione:

```python
def gerar_pdf_orcamento_touros(db, logo_path, bull_ids, cliente_nome=None):
    """Gera o PDF de proposta comercial em memória.

    Retorna (BytesIO, None) em sucesso ou (None, mensagem_de_erro) em falha.
    """
    if not bull_ids:
        return None, 'Nenhum touro selecionado'

    placeholders = ','.join('?' * len(bull_ids))
    rows = db.execute(f"""
        SELECT id, brinco, data_nasc, pai, iciagen, idesm, rmat,
               peso, preco, vendido
        FROM estoque_touros
        WHERE id IN ({placeholders})
    """, list(bull_ids)).fetchall()
    by_id = {r['id']: r for r in rows}

    selecionados = []
    for bid in bull_ids:
        r = by_id.get(bid)
        if r is None:
            return None, f'Touro {bid} não encontrado'
        if r['vendido']:
            return None, f'Touro {r["brinco"]} já foi vendido'
        if r['preco'] is None:
            return None, f'Touro {r["brinco"]} está sem preço'
        selecionados.append(r)

    buffer = BytesIO()
    doc = _build_doc(buffer, landscape(A4))
    title_style, sub_style = _styles()
    story = [Paragraph('Proposta Comercial — Touros', title_style)]
    if cliente_nome:
        story.append(Paragraph(f'Cliente: {cliente_nome}', sub_style))
    else:
        story.append(Paragraph('Seleção de touros para aquisição.', sub_style))

    header = ['#', 'Brinco', 'Nascimento', 'Pai', 'ICIAGen',
              'IDESM', 'RMAT', 'Peso (kg)', 'Preço']
    data = [header]
    total = 0.0
    for i, r in enumerate(selecionados, 1):
        total += r['preco'] or 0
        data.append([
            str(i), r['brinco'] or '-', r['data_nasc'] or '-',
            (r['pai'] or '-')[:20],
            _fmt(r['iciagen']), _fmt(r['idesm']), _fmt(r['rmat']),
            _fmt(r['peso'], 1), _fmt_money(r['preco']),
        ])
    data.append(['', '', '', '', '', '', '', 'TOTAL', _fmt_money(total)])

    col_widths = [1.0 * cm, 3.0 * cm, 2.4 * cm, 4.5 * cm,
                  2.2 * cm, 2.2 * cm, 2.2 * cm, 2.4 * cm, 3.0 * cm]
    t = Table(data, colWidths=col_widths, repeatRows=1)
    style = _table_style()
    linha_total = len(data) - 1
    style.add('BACKGROUND', (0, linha_total), (-1, linha_total), BRAND_BORDO)
    style.add('TEXTCOLOR', (0, linha_total), (-1, linha_total), colors.white)
    style.add('FONTNAME', (0, linha_total), (-1, linha_total), 'Helvetica-Bold')
    style.add('FONTSIZE', (0, linha_total), (-1, linha_total), 9)
    t.setStyle(style)
    story.append(t)
    story.append(Paragraph(
        'Proposta sujeita a confirmação de disponibilidade. '
        'Valores válidos na data de emissão.', sub_style
    ))

    chrome = _draw_chrome(logo_path)
    doc.build(story, onFirstPage=chrome, onLaterPages=chrome)
    buffer.seek(0)
    return buffer, None
```

- [ ] **Step 6: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -k "orcamento_pdf" -v`
Expected: PASS (3 testes)

- [ ] **Step 7: Commit**

```bash
git add pecia_pdf.py tests/test_catalogo.py
git commit -m "feat(catalogo): add gerar_pdf_orcamento_touros (in-memory quote PDF)"
```

---

## Task 7: Rota pública do PDF de orçamento

**Files:**
- Modify: `app.py`
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever os testes**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_orcamento_route_gera_pdf(client):
    token = _token(client)
    _insert_touro(client, brinco="A1", preco=10000, vendido=0)
    _insert_touro(client, brinco="A2", preco=5000, vendido=0)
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
    _insert_touro(client, brinco="SP", preco=None, vendido=0)
    r = client.post(f"/c/{token}/orcamento.pdf", json={"bull_ids": [1]})
    assert r.status_code == 400


def test_orcamento_route_token_invalido_404(client):
    r = client.post("/c/tokenfalso/orcamento.pdf", json={"bull_ids": [1]})
    assert r.status_code == 404
```

- [ ] **Step 2: Rodar os testes — devem falhar**

Run: `pytest tests/test_catalogo.py -k "orcamento_route" -v`
Expected: FAIL com 404 (a rota não existe)

- [ ] **Step 3: Adicionar o import da função PDF**

Em `app.py`, localize o import do `pecia_pdf` (acrescentado em trabalho anterior) e adicione `gerar_pdf_orcamento_touros` à lista:

```python
from pecia_pdf import (
    gerar_pdf_estoque_touros,
    gerar_pdf_estoque_embrioes,
    gerar_pdf_ranking_indice,
    gerar_pdf_ficha_animal,
    gerar_pdf_panorama_rebanho,
    gerar_pdf_orcamento_touros,
)
```

- [ ] **Step 4: Implementar a rota do orçamento**

Em `app.py`, logo após `catalogo_publico_dados` (Task 5), adicione:

```python
@app.route('/c/<token>/orcamento.pdf', methods=['POST'])
def catalogo_publico_orcamento(token):
    cfg = _catalogo_valido(token)
    if not cfg:
        return jsonify({'erro': 'Catálogo não disponível'}), 404

    data = request.get_json(silent=True) or {}
    bull_ids = data.get('bull_ids') or []
    cliente_nome = (data.get('cliente_nome') or '').strip() or None

    if not isinstance(bull_ids, list) or not bull_ids:
        return jsonify({'erro': 'Selecione ao menos um touro'}), 400
    try:
        bull_ids = [int(b) for b in bull_ids]
    except (TypeError, ValueError):
        return jsonify({'erro': 'IDs de touro inválidos'}), 400

    db = get_db()
    logo_path = os.path.join(app.root_path, 'static', 'logo.jpg')
    try:
        buffer, erro = gerar_pdf_orcamento_touros(
            db, logo_path, bull_ids, cliente_nome
        )
    except Exception as e:
        return jsonify({'erro': f'Falha ao gerar o PDF: {str(e)}'}), 500
    if erro:
        return jsonify({'erro': erro}), 400

    return send_file(
        buffer, mimetype='application/pdf',
        as_attachment=True, download_name='proposta-touros.pdf'
    )
```

- [ ] **Step 5: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -k "orcamento_route" -v`
Expected: PASS (5 testes)

- [ ] **Step 6: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(catalogo): add public quote PDF route"
```

---

## Task 8: Página pública do catálogo

**Files:**
- Modify: `app.py`
- Create: `templates/catalogo_publico.html`
- Create: `templates/catalogo_indisponivel.html`
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever os testes**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_catalogo_pagina_valida_200(client):
    token = _token(client)
    r = client.get(f"/c/{token}")
    assert r.status_code == 200
    assert b'Cat' in r.data  # a página renderizou


def test_catalogo_pagina_invalida_404(client):
    r = client.get("/c/tokenfalso")
    assert r.status_code == 404
```

- [ ] **Step 2: Rodar os testes — devem falhar**

Run: `pytest tests/test_catalogo.py -k "catalogo_pagina" -v`
Expected: FAIL (rota `/c/<token>` não existe — `test_catalogo_pagina_valida_200` recebe 404)

- [ ] **Step 3: Criar `templates/catalogo_indisponivel.html`**

```html
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Catálogo indisponível</title>
    <style>
        body { font-family:sans-serif; background:#F4F1EA; color:#1A1A1A;
               display:flex; align-items:center; justify-content:center;
               min-height:100vh; margin:0; text-align:center; }
        .box { max-width:420px; padding:32px; }
        h1 { color:#D01B20; font-size:22px; margin-bottom:8px; }
        p { color:#666; font-size:14px; line-height:1.6; }
    </style>
</head>
<body>
    <div class="box">
        <h1>Catálogo não disponível</h1>
        <p>Este link pode ter expirado ou está incorreto. Entre em contato com a
           Fazenda Porto do Engenho para receber o link atualizado.</p>
    </div>
</body>
</html>
```

- [ ] **Step 4: Criar `templates/catalogo_publico.html`**

```html
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Catálogo de Touros – Porto do Engenho</title>
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700&family=DM+Mono:wght@400;500&display=swap');
        * { margin:0; padding:0; box-sizing:border-box; }
        body { font-family:'Barlow',sans-serif; background:#F4F1EA; color:#1A1A1A; font-size:14px; padding-bottom:96px; }
        .cat-wrap { max-width:1100px; margin:0 auto; padding:24px 20px; }
        .cat-header { display:flex; align-items:center; gap:16px; border-bottom:3px solid #D01B20; padding-bottom:16px; margin-bottom:20px; }
        .cat-header img { height:60px; }
        .cat-header h1 { font-family:'Barlow Condensed',sans-serif; font-size:24px; color:#D01B20; text-transform:uppercase; }
        .cat-header p { font-size:12px; color:#666; }
        .filtros { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:20px; }
        .filtro-chip { background:#fff; border:1px solid #ddd; padding:6px 14px; border-radius:20px; cursor:pointer; font-size:13px; }
        .filtro-chip.active { background:#D01B20; color:#fff; border-color:#D01B20; }
        .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:14px; }
        .card { background:#fff; border:1px solid #e5e5e5; border-radius:8px; padding:14px; }
        .card.sel { border-color:#D01B20; box-shadow:0 0 0 2px rgba(208,27,32,.15); }
        .card-top { display:flex; justify-content:space-between; align-items:flex-start; }
        .card-brinco { font-family:'DM Mono',monospace; font-weight:600; font-size:16px; }
        .card-safra { font-size:10px; color:#999; text-transform:uppercase; }
        .card-icia { margin:8px 0; font-size:13px; }
        .card-icia strong { color:#D01B20; font-size:18px; font-family:'DM Mono',monospace; }
        .card-row { display:flex; justify-content:space-between; font-size:12px; color:#666; padding:2px 0; }
        .card-preco { font-family:'DM Mono',monospace; font-weight:600; font-size:15px; margin:8px 0; }
        .card-preco.consulta { color:#999; font-weight:400; font-size:13px; }
        .card-btns { display:flex; gap:6px; margin-top:8px; }
        .btn { padding:7px 12px; border:none; border-radius:5px; cursor:pointer; font-size:12px; font-weight:600; font-family:inherit; }
        .btn-ficha { background:#1A1A1A; color:#fff; flex:1; }
        .btn-sel { background:#fff; border:1px solid #D01B20; color:#D01B20; flex:1; }
        .btn-sel.on { background:#D01B20; color:#fff; }
        .cart { position:fixed; bottom:0; left:0; right:0; background:#1A1A1A; color:#fff; padding:12px 20px; display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
        .cart input { padding:8px 10px; border:none; border-radius:5px; font-family:inherit; font-size:13px; }
        .cart .total { font-family:'DM Mono',monospace; font-size:18px; font-weight:600; }
        .cart .btn-gerar { background:#D01B20; color:#fff; padding:10px 20px; }
        .cart .btn-gerar:disabled { opacity:.4; cursor:not-allowed; }
        .modal { display:none; position:fixed; inset:0; background:rgba(0,0,0,.6); z-index:300; align-items:center; justify-content:center; padding:16px; }
        .modal.open { display:flex; }
        .modal-box { background:#fff; border-radius:8px; max-width:480px; width:100%; padding:24px; max-height:90vh; overflow-y:auto; }
        .modal-box h2 { font-family:'Barlow Condensed',sans-serif; color:#D01B20; font-size:22px; }
        .ficha-sec { margin-top:14px; }
        .ficha-sec h3 { font-size:11px; text-transform:uppercase; color:#999; border-bottom:1px solid #eee; padding-bottom:3px; margin-bottom:6px; }
        .ficha-row { display:flex; justify-content:space-between; font-size:13px; padding:3px 0; }
        .ficha-row span:first-child { color:#666; }
        .modal-close { background:#1A1A1A; color:#fff; width:100%; margin-top:16px; padding:10px; }
    </style>
</head>
<body>
    <div class="cat-wrap">
        <div class="cat-header">
            <img src="/static/logo.jpg" alt="Porto do Engenho">
            <div>
                <h1>Catálogo de Touros</h1>
                <p>Fazenda Porto do Engenho · Nelore · Cariacica-ES</p>
            </div>
        </div>
        <div class="filtros" id="filtros"></div>
        <div class="grid" id="grid">
            <p style="grid-column:1/-1;text-align:center;color:#999;padding:40px">Carregando...</p>
        </div>
    </div>

    <div class="cart">
        <input type="text" id="clienteNome" placeholder="Seu nome (opcional)">
        <div style="flex:1"></div>
        <span id="cartCount">0 touros</span>
        <span class="total" id="cartTotal">R$ 0,00</span>
        <button class="btn btn-gerar" id="btnGerar" onclick="gerarOrcamento()" disabled>Gerar orçamento</button>
    </div>

    <div class="modal" id="modal">
        <div class="modal-box" id="modalBox"></div>
    </div>

    <script>
    const TOKEN = "{{ token }}";
    let touros = [];
    let safraAtiva = 'TODAS';
    const sel = new Set();

    function moeda(v) {
        return (Number(v) || 0).toLocaleString('pt-BR', {style:'currency', currency:'BRL'});
    }
    function num(v, d) {
        return (v !== null && v !== undefined) ? Number(v).toFixed(d ?? 2) : '-';
    }
    function esc(s) {
        return String(s ?? '').replace(/[&<>"']/g, c => ({
            '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'
        }[c]));
    }

    document.addEventListener('DOMContentLoaded', async () => {
        const r = await fetch(`/c/${TOKEN}/dados`);
        if (!r.ok) {
            document.getElementById('grid').innerHTML =
                '<p style="grid-column:1/-1;text-align:center;color:#D01B20;padding:40px">Catálogo não disponível.</p>';
            return;
        }
        const data = await r.json();
        touros = data.touros;
        renderFiltros();
        renderGrid();
    });

    function renderFiltros() {
        const safras = ['TODAS', ...new Set(touros.map(t => t.grupo))];
        document.getElementById('filtros').innerHTML = safras.map((s, i) =>
            `<div class="filtro-chip ${s===safraAtiva?'active':''}" data-safra="${esc(s)}" data-idx="${i}">${s==='TODAS'?'Todas as safras':esc(s)}</div>`
        ).join('');
        document.querySelectorAll('.filtro-chip').forEach(chip => {
            chip.addEventListener('click', () => {
                safraAtiva = chip.dataset.safra;
                renderFiltros();
                renderGrid();
            });
        });
    }

    function renderGrid() {
        const lista = safraAtiva === 'TODAS'
            ? touros : touros.filter(t => t.grupo === safraAtiva);
        const grid = document.getElementById('grid');
        if (!lista.length) {
            grid.innerHTML = '<p style="grid-column:1/-1;text-align:center;color:#999;padding:40px">Nenhum touro nesta safra.</p>';
            return;
        }
        grid.innerHTML = lista.map(t => {
            const temPreco = t.preco !== null && t.preco !== undefined;
            const isSel = sel.has(t.id);
            return `<div class="card ${isSel?'sel':''}">
                <div class="card-top">
                    <span class="card-brinco">${esc(t.brinco)}</span>
                    <span class="card-safra">${esc(t.grupo)}</span>
                </div>
                <div class="card-icia">ICIAGen <strong>${num(t.iciagen)}</strong></div>
                <div class="card-row"><span>IDESM</span><span>${num(t.idesm)}</span></div>
                <div class="card-row"><span>RMAT</span><span>${num(t.rmat)}</span></div>
                <div class="card-row"><span>Peso</span><span>${t.peso?num(t.peso,0)+' kg':'-'}</span></div>
                <div class="card-preco ${temPreco?'':'consulta'}">${temPreco?moeda(t.preco):'Preço sob consulta'}</div>
                <div class="card-btns">
                    <button class="btn btn-ficha" data-ficha="${t.id}">Ver ficha</button>
                    ${temPreco?`<button class="btn btn-sel ${isSel?'on':''}" data-sel="${t.id}">${isSel?'Selecionado':'Selecionar'}</button>`:''}
                </div>
            </div>`;
        }).join('');
        grid.querySelectorAll('[data-ficha]').forEach(b =>
            b.addEventListener('click', () => verFicha(Number(b.dataset.ficha))));
        grid.querySelectorAll('[data-sel]').forEach(b =>
            b.addEventListener('click', () => toggleSel(Number(b.dataset.sel))));
    }

    function toggleSel(id) {
        if (sel.has(id)) sel.delete(id); else sel.add(id);
        renderGrid();
        renderCart();
    }

    function renderCart() {
        const ids = [...sel];
        const total = ids.reduce((s, id) =>
            s + (touros.find(t => t.id === id)?.preco || 0), 0);
        document.getElementById('cartCount').textContent =
            ids.length + (ids.length === 1 ? ' touro' : ' touros');
        document.getElementById('cartTotal').textContent = moeda(total);
        document.getElementById('btnGerar').disabled = ids.length === 0;
    }

    function verFicha(id) {
        const t = touros.find(x => x.id === id);
        if (!t) return;
        const temPreco = t.preco !== null && t.preco !== undefined;
        document.getElementById('modalBox').innerHTML = `
            <h2>${esc(t.brinco)}</h2>
            <p style="color:#999;font-size:12px">${esc(t.grupo)}</p>
            <div class="ficha-sec"><h3>Genealogia</h3>
                <div class="ficha-row"><span>Pai</span><span>${esc(t.pai||'-')}</span></div>
                <div class="ficha-row"><span>Avô paterno</span><span>${esc(t.avo_paterno||'-')}</span></div>
                <div class="ficha-row"><span>Avô materno</span><span>${esc(t.avo_materno||'-')}</span></div>
                <div class="ficha-row"><span>Nascimento</span><span>${esc(t.data_nasc||'-')}</span></div>
            </div>
            <div class="ficha-sec"><h3>Índices</h3>
                <div class="ficha-row"><span>ICIAGen</span><span>${num(t.iciagen)}</span></div>
                <div class="ficha-row"><span>IDESM</span><span>${num(t.idesm)}</span></div>
                <div class="ficha-row"><span>RMAT</span><span>${num(t.rmat)}</span></div>
                <div class="ficha-row"><span>IFRIG</span><span>${num(t.ifrig)}</span></div>
            </div>
            <div class="ficha-sec"><h3>Dados físicos</h3>
                <div class="ficha-row"><span>Peso</span><span>${t.peso?num(t.peso,0)+' kg':'-'}</span></div>
                <div class="ficha-row"><span>Data da pesagem</span><span>${esc(t.data_pesagem||'-')}</span></div>
                <div class="ficha-row"><span>Preço</span><span>${temPreco?moeda(t.preco):'Sob consulta'}</span></div>
            </div>
            <button class="btn modal-close" id="modalClose">Fechar</button>`;
        document.getElementById('modal').classList.add('open');
        document.getElementById('modalClose').addEventListener('click', fecharModal);
    }
    function fecharModal() { document.getElementById('modal').classList.remove('open'); }
    document.getElementById('modal').addEventListener('click', e => {
        if (e.target.id === 'modal') fecharModal();
    });

    async function gerarOrcamento() {
        const btn = document.getElementById('btnGerar');
        btn.disabled = true;
        btn.textContent = 'Gerando...';
        try {
            const resp = await fetch(`/c/${TOKEN}/orcamento.pdf`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    bull_ids: [...sel],
                    cliente_nome: document.getElementById('clienteNome').value.trim()
                })
            });
            if (!resp.ok) {
                let msg = 'Erro ao gerar o orçamento';
                try { msg = (await resp.json()).erro || msg; } catch (e) {}
                alert(msg);
                return;
            }
            const blob = await resp.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'proposta-touros.pdf';
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
        } catch (e) {
            alert('Erro de conexão: ' + e.message);
        } finally {
            btn.textContent = 'Gerar orçamento';
            renderCart();
        }
    }
    </script>
</body>
</html>
```

- [ ] **Step 5: Adicionar a rota da página**

Em `app.py`, logo após `catalogo_publico_orcamento` (Task 7), adicione:

```python
@app.route('/c/<token>')
def catalogo_publico_pagina(token):
    cfg = _catalogo_valido(token)
    if not cfg:
        return render_template('catalogo_indisponivel.html'), 404
    return render_template('catalogo_publico.html', token=token)
```

- [ ] **Step 6: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -k "catalogo_pagina" -v`
Expected: PASS (2 testes)

- [ ] **Step 7: Rodar a suíte inteira do recurso**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS (todos os testes do arquivo)

- [ ] **Step 8: Verificação manual no navegador**

Suba o app (`python app.py`), faça login, abra `/api/catalogo/config` no navegador para
pegar o `token`, acesse `/c/<token>`. Confirme: lista carrega, filtro por safra funciona,
"Ver ficha" abre o modal, "Selecionar" marca o card e atualiza o total, "Gerar orçamento"
baixa o PDF.

- [ ] **Step 9: Commit**

```bash
git add app.py templates/catalogo_publico.html templates/catalogo_indisponivel.html tests/test_catalogo.py
git commit -m "feat(catalogo): add public catalog page with cart and ficha modal"
```

---

## Task 9: Campo de preço na tela interna do grupo

**Files:**
- Modify: `templates/estoque_grupo.html`

- [ ] **Step 1: Adicionar o campo Preço ao modal de edição**

Em `templates/estoque_grupo.html`, no modal `editModal`, dentro do grid de campos,
substitua a linha do campo Obs por estas duas linhas:

```html
            <div class="form-field"><label>Preço Catálogo (R$)</label><input type="number" id="edPreco" step="0.01" min="0"></div>
            <div class="form-field"><label>Obs</label><input type="text" id="edObs"></div>
```

- [ ] **Step 2: Preencher o campo ao abrir a edição**

Em `templates/estoque_grupo.html`, na função `abrirEdicao`, logo após a linha
`document.getElementById('edObs').value = t.obs || '';`, adicione:

```javascript
    document.getElementById('edPreco').value = t.preco ?? '';
```

- [ ] **Step 3: Enviar o campo ao salvar**

Em `templates/estoque_grupo.html`, na função `salvarEdicao`, dentro do objeto `body`,
adicione a linha (após `obs:`):

```javascript
        obs: document.getElementById('edObs').value,
        preco: document.getElementById('edPreco').value,
```

- [ ] **Step 4: Mostrar o preço na tabela**

Em `templates/estoque_grupo.html`, na linha do `<thead>`, troque
`<th>IFRIG</th><th>Status</th><th>Valor</th><th>Acoes</th>` por:

```html
                    <th>IFRIG</th><th>Preço</th><th>Status</th><th>Valor</th><th>Acoes</th>
```

Em seguida, na função `renderTouros`, dentro do template da linha `<tr>`, logo após a
célula `<td class="mono">${formatNum(t.ifrig)}</td>`, adicione:

```html
            <td class="mono" style="font-size:12px">${t.preco ? 'R$ ' + Number(t.preco).toLocaleString('pt-BR') : '<span style="color:var(--gray40)">—</span>'}</td>
```

Por fim, no mesmo arquivo, atualize o `colspan` da linha de tabela vazia: troque
`<td colspan="13"` por `<td colspan="14"`.

- [ ] **Step 5: Verificação manual no navegador**

Suba o app, abra uma safra com touros (`/estoque/<id>`), clique em "Editar" num touro,
preencha "Preço Catálogo", salve. Confirme que a coluna "Preço" da tabela mostra o valor.

- [ ] **Step 6: Commit**

```bash
git add templates/estoque_grupo.html
git commit -m "feat(catalogo): add preco field to internal touro editing"
```

---

## Task 10: Painel do link do catálogo na tela de estoque

**Files:**
- Modify: `templates/estoque.html`

- [ ] **Step 1: Adicionar o painel do link do catálogo**

Em `templates/estoque.html`, dentro do `{% block content %}`, logo após a linha
`{% block content %}`, adicione (antes do `<div>` da "Safras de Venda"):

```html
<div class="panel" style="margin-bottom:24px">
    <div class="panel-header" style="border-bottom:3px solid var(--red)">
        <h2 style="font-size:15px">Link do Catálogo Público</h2>
    </div>
    <div class="panel-body" style="padding:16px">
        <p style="font-size:12px;color:var(--gray60);margin-bottom:10px">
            Compartilhe este link com clientes. Eles veem os touros disponíveis,
            montam uma seleção e baixam o orçamento — sem precisar de login.
        </p>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <input type="text" id="catalogoUrl" readonly
                   style="flex:1;min-width:240px;padding:8px 12px;border:1px solid var(--gray20);border-radius:6px;font-family:'DM Mono',monospace;font-size:12px">
            <button class="btn btn-black btn-sm" onclick="copiarCatalogo()">Copiar</button>
            <button class="btn btn-outline btn-sm" onclick="regenerarCatalogo()">Gerar novo link</button>
        </div>
    </div>
</div>
```

- [ ] **Step 2: Adicionar a lógica JS do painel**

Em `templates/estoque.html`, dentro do `{% block scripts %}`, logo antes da linha
`loadGrupos();`, adicione:

```javascript
async function loadCatalogoLink() {
    const data = await API.get('/api/catalogo/config');
    if (data && data.url) {
        document.getElementById('catalogoUrl').value = data.url;
    }
}

function copiarCatalogo() {
    const inp = document.getElementById('catalogoUrl');
    inp.select();
    if (navigator.clipboard) {
        navigator.clipboard.writeText(inp.value)
            .then(() => alert('Link copiado!'),
                  () => document.execCommand('copy'));
    } else {
        document.execCommand('copy');
        alert('Link copiado!');
    }
}

async function regenerarCatalogo() {
    if (!confirm('Gerar um link novo? O link atual vai parar de funcionar imediatamente.')) return;
    const res = await fetch('/api/catalogo/regenerar', {method: 'POST'});
    const data = await res.json();
    if (data.ok) {
        document.getElementById('catalogoUrl').value = data.url;
        alert('Novo link gerado.');
    } else {
        alert(data.erro || 'Erro ao gerar novo link');
    }
}

loadCatalogoLink();
```

- [ ] **Step 3: Verificação manual no navegador**

Suba o app, abra `/estoque`. Confirme: o painel mostra a URL do catálogo, "Copiar"
copia o link, "Gerar novo link" pede confirmação e troca a URL. Cole a URL nova numa
aba anônima e confirme que o catálogo abre sem login.

- [ ] **Step 4: Rodar a suíte completa de testes**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS (todos os testes)

- [ ] **Step 5: Commit**

```bash
git add templates/estoque.html
git commit -m "feat(catalogo): add public catalog link panel to estoque page"
```

---

## Resumo das tarefas

| # | Tarefa | Entrega |
|---|---|---|
| 1 | Schema | Coluna `preco`, tabela `catalogo_config`, migração |
| 2 | Helper `_catalogo_config` | Get-or-create do token, seed no boot |
| 3 | Editar `preco` | `api_estoque_editar` aceita o campo |
| 4 | Config interna | `GET/POST /api/catalogo/config`, `POST /api/catalogo/regenerar` |
| 5 | Dados públicos | `_catalogo_valido`, `GET /c/<token>/dados` |
| 6 | PDF do orçamento | `gerar_pdf_orcamento_touros` (em memória) |
| 7 | Rota do orçamento | `POST /c/<token>/orcamento.pdf` |
| 8 | Página do catálogo | `GET /c/<token>` + `catalogo_publico.html` |
| 9 | Preço interno | Campo de preço em `estoque_grupo.html` |
| 10 | Painel do link | Link do catálogo em `estoque.html` |
