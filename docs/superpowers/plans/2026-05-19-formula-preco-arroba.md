# Preço de touro por fórmula da arroba — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar o preço manual por touro por um preço de catálogo calculado pela fórmula `((3,6 × ICIAGen) + 20) × valor_da_arroba`, onde só o valor da arroba é editável.

**Architecture:** Um módulo `precificacao.py` é dono da fórmula e dos coeficientes. O valor da arroba fica numa coluna de `catalogo_config`. O catálogo público e o PDF de orçamento calculam o preço no servidor; a tela interna do grupo recalcula a tabela ao vivo em JavaScript. O preço nunca é persistido — é sempre derivado.

**Tech Stack:** Python 3 / Flask, SQLite, ReportLab, pytest. Sem dependências novas.

**Spec:** `docs/superpowers/specs/2026-05-19-formula-preco-arroba-design.md`

---

## Estrutura de arquivos

| Arquivo | Responsabilidade | Ação |
|---|---|---|
| `precificacao.py` | Fórmula e coeficientes do preço de catálogo | Criar |
| `schema.sql` | Coluna `valor_arroba` em `catalogo_config` | Modificar |
| `app.py` | Migração; endpoints de config; cálculo no `/dados`; remover `preco` do editar | Modificar |
| `pecia_pdf.py` | `gerar_pdf_orcamento_touros` calcula o preço pela fórmula | Modificar |
| `templates/estoque_grupo.html` | Campo da arroba, recálculo ao vivo, remoção do preço manual | Modificar |
| `tests/test_precificacao.py` | Testes do módulo da fórmula | Criar |
| `tests/test_catalogo.py` | Testes novos + atualização dos que assumiam preço fixo | Modificar |

Todos os testes rodam a partir da raiz do projeto: `pytest tests/ -v`.

---

## Task 1: Schema — coluna `valor_arroba` em `catalogo_config`

**Files:**
- Modify: `schema.sql`
- Modify: `app.py` (função `init_db`)
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Adicionar a coluna ao schema**

Em `schema.sql`, no `CREATE TABLE IF NOT EXISTS catalogo_config`, adicione a linha `valor_arroba` após `ativo`:

```sql
CREATE TABLE IF NOT EXISTS catalogo_config (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    token       TEXT NOT NULL,
    titulo      TEXT DEFAULT 'Catálogo de Touros',
    ativo       INTEGER DEFAULT 1,
    valor_arroba REAL,
    updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

- [ ] **Step 2: Migração para bancos legados**

Em `app.py`, dentro de `init_db()`, logo após o bloco de migração da coluna `preco` (as linhas que verificam `PRAGMA table_info(estoque_touros)` e fazem `ALTER TABLE estoque_touros ADD COLUMN preco REAL`), adicione:

```python
    # Migração: coluna `valor_arroba` em catalogo_config (bancos legados)
    cols = [r[1] for r in db.execute("PRAGMA table_info(catalogo_config)").fetchall()]
    if 'valor_arroba' not in cols:
        db.execute("ALTER TABLE catalogo_config ADD COLUMN valor_arroba REAL")
```

- [ ] **Step 3: Escrever o teste**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_catalogo_config_tem_coluna_valor_arroba(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        cols = [r[1] for r in
                db.execute("PRAGMA table_info(catalogo_config)").fetchall()]
        assert 'valor_arroba' in cols
```

- [ ] **Step 4: Rodar o teste — deve passar**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS — 23 testes (22 existentes + 1 novo).

- [ ] **Step 5: Commit**

```bash
git add schema.sql app.py tests/test_catalogo.py
git commit -m "feat(preco): add valor_arroba column to catalogo_config"
```

---

## Task 2: Módulo `precificacao.py`

**Files:**
- Create: `precificacao.py`
- Test: `tests/test_precificacao.py`

- [ ] **Step 1: Escrever os testes**

Crie o arquivo `tests/test_precificacao.py` com EXATAMENTE este conteúdo:

```python
from precificacao import preco_catalogo, COEF_ICIAGEN, BASE


def test_preco_catalogo_formula():
    # ((3.6 * 0.5) + 20) * 300 = (1.8 + 20) * 300 = 21.8 * 300 = 6540.0
    assert preco_catalogo(0.5, 300) == 6540.0


def test_preco_catalogo_arredonda_2_casas():
    # ((3.6 * 0.333) + 20) * 100 = (1.1988 + 20) * 100 = 2119.88
    assert preco_catalogo(0.333, 100) == 2119.88


def test_preco_catalogo_sem_iciagen():
    assert preco_catalogo(None, 300) is None


def test_preco_catalogo_sem_arroba():
    assert preco_catalogo(0.5, None) is None


def test_preco_catalogo_valor_invalido():
    assert preco_catalogo('abc', 300) is None


def test_coeficientes():
    assert COEF_ICIAGEN == 3.6
    assert BASE == 20.0
```

- [ ] **Step 2: Rodar os testes — devem falhar**

Run: `pytest tests/test_precificacao.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'precificacao'`

- [ ] **Step 3: Criar o módulo**

Crie o arquivo `precificacao.py` (na raiz do projeto) com EXATAMENTE este conteúdo:

```python
"""Fórmula de precificação do catálogo de touros da Fazenda Porto do Engenho.

Preço de catálogo = ((3,6 × ICIAGen) + 20) × valor_da_arroba
Apenas o valor da arroba é configurável; os coeficientes são fixos.
"""

COEF_ICIAGEN = 3.6
BASE = 20.0


def preco_catalogo(iciagen, valor_arroba):
    """Preço de tabela de um touro, arredondado a 2 casas decimais.

    Retorna None se iciagen ou valor_arroba forem ausentes ou não numéricos.
    """
    if iciagen is None or valor_arroba is None:
        return None
    try:
        return round(((COEF_ICIAGEN * float(iciagen)) + BASE) * float(valor_arroba), 2)
    except (TypeError, ValueError):
        return None
```

- [ ] **Step 4: Rodar os testes — devem passar**

Run: `pytest tests/test_precificacao.py -v`
Expected: PASS (6 testes).

- [ ] **Step 5: Commit**

```bash
git add precificacao.py tests/test_precificacao.py
git commit -m "feat(preco): add precificacao module with catalog price formula"
```

---

## Task 3: Endpoints de config aceitam `valor_arroba`

**Files:**
- Modify: `app.py` (funções `api_catalogo_config` e `api_catalogo_config_salvar`)
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Escrever o teste**

Adicione ao final de `tests/test_catalogo.py`:

```python
def test_catalogo_config_salva_e_devolve_valor_arroba(client):
    r = client.post("/api/catalogo/config", json={"valor_arroba": "325.50"})
    assert r.status_code == 200
    cfg = client.get("/api/catalogo/config").json
    assert cfg["valor_arroba"] == 325.50
```

- [ ] **Step 2: Rodar o teste — deve falhar**

Run: `pytest tests/test_catalogo.py::test_catalogo_config_salva_e_devolve_valor_arroba -v`
Expected: FAIL — a chave `valor_arroba` não está na resposta do GET (KeyError ou valor None), e o POST não persiste.

- [ ] **Step 3: GET passa a devolver `valor_arroba`**

Em `app.py`, na função `api_catalogo_config`, adicione a linha `valor_arroba` ao dict retornado:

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
        'valor_arroba': cfg['valor_arroba'],
        'url': request.host_url.rstrip('/') + '/c/' + cfg['token'],
        'updated_at': cfg['updated_at'],
    })
```

- [ ] **Step 4: POST passa a aceitar `valor_arroba`**

Em `app.py`, na função `api_catalogo_config_salvar`, adicione um bloco para `valor_arroba` após o bloco do `ativo` (antes do `if not fields:`):

```python
    if 'valor_arroba' in data:
        fields.append('valor_arroba=?')
        params.append(safe_float(data['valor_arroba']))
```

`safe_float` (helper já existente em `app.py`) converte string vazia ou valor inválido em `None`.

- [ ] **Step 5: Rodar o teste — deve passar**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS — 24 testes.

- [ ] **Step 6: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(preco): catalog config endpoints handle valor_arroba"
```

---

## Task 4: `/c/<token>/dados` calcula o preço pela fórmula

**Files:**
- Modify: `app.py` (import + função `catalogo_publico_dados`)
- Test: `tests/test_catalogo.py`

- [ ] **Step 1: Adicionar o helper de teste e o teste**

Adicione ao final de `tests/test_catalogo.py`:

```python
def _set_arroba(client, valor):
    """Define o valor da arroba via o endpoint de config."""
    return client.post("/api/catalogo/config", json={"valor_arroba": valor})


def test_catalogo_dados_preco_calculado(client):
    token = _token(client)
    _insert_touro(client, brinco="CALC", iciagen=0.5, vendido=0)
    # Sem arroba definida → preço é null
    sem = client.get(f"/c/{token}/dados").json["touros"]
    assert sem[0]["preco"] is None
    # Com arroba definida → preço calculado: ((3.6*0.5)+20)*300 = 6540.0
    _set_arroba(client, 300)
    com = client.get(f"/c/{token}/dados").json["touros"]
    assert com[0]["preco"] == 6540.0
```

- [ ] **Step 2: Rodar o teste — deve falhar**

Run: `pytest tests/test_catalogo.py::test_catalogo_dados_preco_calculado -v`
Expected: FAIL — o `preco` retornado vem da coluna `et.preco` (que o `_insert_touro` preenche com 10000), não da fórmula; o valor não bate.

- [ ] **Step 3: Importar `preco_catalogo` em `app.py`**

Em `app.py`, junto aos imports de topo (perto de `from pecia_pdf import (...)`), adicione:

```python
from precificacao import preco_catalogo
```

- [ ] **Step 4: Calcular o preço em `catalogo_publico_dados`**

Em `app.py`, substitua a função `catalogo_publico_dados` inteira por:

```python
@app.route('/c/<token>/dados')
def catalogo_publico_dados(token):
    cfg = _catalogo_valido(token)
    if not cfg:
        return jsonify({'erro': 'Catálogo não disponível'}), 404
    db = get_db()
    rows = db.execute("""
        SELECT et.id, et.brinco, et.data_nasc, et.pai, et.avo_paterno,
               et.avo_materno, et.idesm, et.iciagen, et.rmat, et.ifrig,
               et.peso, et.data_pesagem,
               COALESCE(eg.nome, 'Sem safra') AS grupo
        FROM estoque_touros et
        LEFT JOIN estoque_grupos eg ON eg.id = et.grupo_id
        WHERE et.vendido = 0
        ORDER BY eg.nome, et.iciagen IS NULL, et.iciagen DESC
    """).fetchall()
    valor_arroba = cfg['valor_arroba']
    touros = []
    for r in rows:
        t = dict(r)
        t['preco'] = preco_catalogo(r['iciagen'], valor_arroba)
        touros.append(t)
    return jsonify({
        'titulo': cfg['titulo'],
        'touros': touros,
    })
```

A mudança: `et.preco` saiu do SELECT; o campo `preco` agora é calculado por touro. O nome do campo na resposta JSON continua `preco` — o frontend do catálogo não muda.

- [ ] **Step 5: Rodar os testes — devem passar**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS — 25 testes.

- [ ] **Step 6: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(preco): public catalog data computes price from formula"
```

---

## Task 5: PDF de orçamento calcula o preço pela fórmula

**Files:**
- Modify: `pecia_pdf.py` (import + função `gerar_pdf_orcamento_touros`)
- Modify: `tests/test_catalogo.py` (atualizar 6 testes existentes)

- [ ] **Step 1: Importar `preco_catalogo` em `pecia_pdf.py`**

No topo de `pecia_pdf.py`, junto aos imports (após `from io import BytesIO`), adicione:

```python
from precificacao import preco_catalogo
```

- [ ] **Step 2: Reescrever `gerar_pdf_orcamento_touros`**

Em `pecia_pdf.py`, substitua a função `gerar_pdf_orcamento_touros` inteira por:

```python
def gerar_pdf_orcamento_touros(db, logo_path, bull_ids, cliente_nome=None):
    """Gera o PDF de proposta comercial em memória.

    O preço de cada touro é calculado pela fórmula do catálogo a partir do
    ICIAGen e do valor_arroba corrente. Retorna (BytesIO, None) em sucesso ou
    (None, mensagem_de_erro) em falha.
    """
    if not bull_ids:
        return None, 'Nenhum touro selecionado'
    bull_ids = list(dict.fromkeys(bull_ids))

    cfg = db.execute(
        "SELECT valor_arroba FROM catalogo_config WHERE id=1"
    ).fetchone()
    valor_arroba = cfg['valor_arroba'] if cfg else None

    placeholders = ','.join('?' * len(bull_ids))
    rows = db.execute(f"""
        SELECT id, brinco, data_nasc, pai, iciagen, idesm, rmat,
               peso, vendido
        FROM estoque_touros
        WHERE id IN ({placeholders})
    """, list(bull_ids)).fetchall()
    by_id = {r['id']: r for r in rows}

    selecionados = []  # lista de (row, preco)
    for bid in bull_ids:
        r = by_id.get(bid)
        if r is None:
            return None, f'Touro {bid} não encontrado'
        if r['vendido']:
            return None, f'Touro {r["brinco"]} já foi vendido'
        preco = preco_catalogo(r['iciagen'], valor_arroba)
        if preco is None:
            return None, f'Touro {r["brinco"]} está sem preço'
        selecionados.append((r, preco))

    buffer = BytesIO()
    doc = _build_doc(buffer, landscape(A4))
    title_style, sub_style = _styles()
    story = [Paragraph('Proposta Comercial — Touros', title_style)]
    if cliente_nome:
        story.append(Paragraph(f'Cliente: {html.escape(cliente_nome)}', sub_style))
    else:
        story.append(Paragraph('Seleção de touros para aquisição.', sub_style))

    header = ['#', 'Brinco', 'Nascimento', 'Pai', 'ICIAGen',
              'IDESM', 'RMAT', 'Peso (kg)', 'Preço']
    data = [header]
    total = 0.0
    for i, (r, preco) in enumerate(selecionados, 1):
        total += preco
        data.append([
            str(i), r['brinco'] or '-', r['data_nasc'] or '-',
            (r['pai'] or '-')[:20],
            _fmt(r['iciagen']), _fmt(r['idesm']), _fmt(r['rmat']),
            _fmt(r['peso'], 1), _fmt_money(preco),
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

Mudanças vs. a versão atual: `valor_arroba` é lido de `catalogo_config`; o SELECT não puxa mais `preco`; o preço de cada touro é calculado com `preco_catalogo`; a validação "sem preço" passa a checar o resultado da fórmula; `total` e a célula de preço usam o valor calculado.

- [ ] **Step 3: Atualizar os 6 testes de PDF afetados em `tests/test_catalogo.py`**

Substitua cada uma destas seis funções de teste pela versão nova abaixo (encontre cada função pelo nome e troque o corpo inteiro). As demais funções de teste de orçamento NÃO mudam.

```python
def test_orcamento_pdf_gera_bytes(client):
    _insert_touro(client, brinco="A1", vendido=0)
    _insert_touro(client, brinco="A2", vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1, 2], 'Fulano')
        assert erro is None
        assert buf.getvalue()[:4] == b'%PDF'


def test_orcamento_pdf_rejeita_sem_preco(client):
    _insert_touro(client, brinco="SP", iciagen=None, vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1], None)
        assert buf is None
        assert 'preço' in erro.lower() or 'preco' in erro.lower()


def test_orcamento_pdf_dedup_ids(client):
    _insert_touro(client, brinco="D1", vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(db, logo, [1, 1, 1], None)
        assert erro is None
        assert buf.getvalue()[:4] == b'%PDF'


def test_orcamento_pdf_nome_com_xml_nao_quebra(client):
    _insert_touro(client, brinco="X1", vendido=0)
    _set_arroba(client, 300)
    with client.application.app_context():
        db = flask_app_module.get_db()
        from pecia_pdf import gerar_pdf_orcamento_touros
        logo = os.path.join(flask_app_module.app.root_path, 'static', 'logo.jpg')
        buf, erro = gerar_pdf_orcamento_touros(
            db, logo, [1], 'Fazenda <Boi> & Cia')
        assert erro is None
        assert buf.getvalue()[:4] == b'%PDF'


def test_orcamento_route_gera_pdf(client):
    token = _token(client)
    _insert_touro(client, brinco="A1", vendido=0)
    _insert_touro(client, brinco="A2", vendido=0)
    _set_arroba(client, 300)
    r = client.post(f"/c/{token}/orcamento.pdf",
                     json={"bull_ids": [1, 2], "cliente_nome": "Fulano"})
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert r.data[:4] == b"%PDF"


def test_orcamento_route_sem_preco_400(client):
    token = _token(client)
    _insert_touro(client, brinco="SP", iciagen=None, vendido=0)
    _set_arroba(client, 300)
    r = client.post(f"/c/{token}/orcamento.pdf", json={"bull_ids": [1]})
    assert r.status_code == 400
```

Nota: `test_orcamento_pdf_rejeita_vendido`, `test_orcamento_route_selecao_vazia_400`, `test_orcamento_route_touro_vendido_400` e `test_orcamento_route_token_invalido_404` NÃO mudam — não dependem do preço calculado (a validação de "vendido", "lista vazia" e "token inválido" ocorre antes do cálculo do preço).

- [ ] **Step 4: Rodar a suíte — deve passar**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS — 25 testes. Rode também `python -m py_compile pecia_pdf.py app.py` — limpo.

- [ ] **Step 5: Commit**

```bash
git add pecia_pdf.py tests/test_catalogo.py
git commit -m "feat(preco): quote PDF computes price from the arroba formula"
```

---

## Task 6: `api_estoque_editar` deixa de aceitar `preco`

**Files:**
- Modify: `app.py` (função `api_estoque_editar`)
- Modify: `tests/test_catalogo.py` (atualizar `test_estoque_editar_aceita_preco`)

- [ ] **Step 1: Atualizar o teste**

Em `tests/test_catalogo.py`, encontre a função `test_estoque_editar_aceita_preco` e substitua-a inteira por:

```python
def test_estoque_editar_nao_aceita_mais_preco(client):
    # preco deixou de ser editável — a fórmula governa o preço.
    _insert_touro(client, brinco="A12")
    r = client.put("/api/estoque/1", json={"preco": "12500.50"})
    assert r.status_code == 400
```

Com `preco` fora da lista de campos editáveis, um PUT contendo apenas `preco` não tem nenhum campo válido para atualizar e o endpoint responde 400 (`Nenhum campo para atualizar`).

- [ ] **Step 2: Rodar o teste — deve falhar**

Run: `pytest tests/test_catalogo.py::test_estoque_editar_nao_aceita_mais_preco -v`
Expected: FAIL — hoje `preco` ainda é aceito, então o PUT retorna 200, não 400.

- [ ] **Step 3: Remover `preco` dos campos editáveis**

Em `app.py`, na função `api_estoque_editar`, substitua o bloco `allowed` e o laço por:

```python
    allowed = ['brinco', 'data_nasc', 'pai', 'avo_paterno', 'avo_materno',
               'idesm', 'iciagen', 'rmat', 'ifrig', 'peso', 'data_pesagem',
               'obs']
    for f in allowed:
        if f in data:
            fields.append(f"{f}=?")
            val = data[f]
            if f in ('idesm', 'iciagen', 'rmat', 'ifrig', 'peso'):
                val = safe_float(val)
            elif val == '':
                val = None
            params.append(val)
```

A mudança: `'preco'` saiu da lista `allowed` e da tupla de conversão para float.

- [ ] **Step 4: Rodar a suíte — deve passar**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS — 25 testes (a função renomeada substituiu a antiga; a contagem não muda).

- [ ] **Step 5: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(preco): drop manual preco from touro editing"
```

---

## Task 7: Tela do grupo — campo da arroba, recálculo ao vivo, fim do preço manual

**Files:**
- Modify: `templates/estoque_grupo.html`

Esta tarefa é só template/JS — verificação é no navegador (controlador). Leia o arquivo inteiro antes de editar.

- [ ] **Step 1: Remover o campo "Preço Catálogo" do modal de edição**

Em `templates/estoque_grupo.html`, no `editModal`, remova esta linha inteira:

```html
            <div class="form-field"><label>Preço Catálogo (R$)</label><input type="number" id="edPreco" step="0.01" min="0"></div>
```

- [ ] **Step 2: Remover o preenchimento do campo em `abrirEdicao`**

Na função `abrirEdicao`, remova esta linha inteira:

```javascript
    document.getElementById('edPreco').value = t.preco ?? '';
```

- [ ] **Step 3: Remover o envio do campo em `salvarEdicao`**

Na função `salvarEdicao`, dentro do objeto `body`, remova esta linha inteira:

```javascript
        preco: document.getElementById('edPreco').value,
```

- [ ] **Step 4: Adicionar o painel do valor da arroba**

Em `templates/estoque_grupo.html`, logo após o bloco `<!-- KPIs -->` (a `</div>` que fecha `<div class="kpi-grid">`) e ANTES do `<!-- Actions bar -->`, insira:

```html
<!-- Valor da arroba -->
<div class="panel" style="margin-bottom:16px">
    <div class="panel-body" style="padding:14px 16px;display:flex;align-items:center;gap:12px;flex-wrap:wrap">
        <label for="valorArroba" style="font-size:11px;color:var(--gray60);font-weight:600;text-transform:uppercase;letter-spacing:0.3px">Valor da Arroba (R$)</label>
        <input type="number" id="valorArroba" step="0.01" min="0" placeholder="ex: 320"
               style="width:140px;padding:8px 12px;border:1px solid var(--gray20);border-radius:6px;font-family:'DM Mono',monospace;font-size:14px">
        <span style="font-size:11px;color:var(--gray40)">Preço de catálogo = ((3,6 × ICIAGen) + 20) × valor da arroba. A tabela recalcula ao alterar.</span>
    </div>
</div>
```

- [ ] **Step 5: Calcular o preço na tabela**

Na função `renderTouros`, dentro do `.map(t => { ... })`, logo após a linha
`const pesoData = t.data_pesagem ? ... : '';`
adicione:

```javascript
        const precoCalc = precoCatalogo(t.iciagen, valorArroba);
        const precoStr = precoCalc !== null
            ? 'R$ ' + precoCalc.toLocaleString('pt-BR', {minimumFractionDigits:2, maximumFractionDigits:2})
            : '<span style="color:var(--gray40)">—</span>';
```

Ainda em `renderTouros`, no template da linha `<tr>`, substitua a célula de preço atual:

```html
            <td class="mono" style="font-size:12px">${t.preco ? 'R$ ' + Number(t.preco).toLocaleString('pt-BR', {minimumFractionDigits:2, maximumFractionDigits:2}) : '<span style="color:var(--gray40)">—</span>'}</td>
```

por:

```html
            <td class="mono" style="font-size:12px">${precoStr}</td>
```

- [ ] **Step 6: Adicionar a lógica JS da arroba**

Em `templates/estoque_grupo.html`, no `<script>`, logo após a linha `let allTouros = [];`, adicione:

```javascript
let valorArroba = null;

function precoCatalogo(iciagen, arroba) {
    if (iciagen === null || iciagen === undefined ||
        arroba === null || arroba === undefined) return null;
    return Math.round(((3.6 * iciagen) + 20) * arroba * 100) / 100;
}

async function loadArroba() {
    const data = await API.get('/api/catalogo/config');
    if (data && data.valor_arroba !== null && data.valor_arroba !== undefined) {
        valorArroba = data.valor_arroba;
        document.getElementById('valorArroba').value = valorArroba;
    }
}

async function salvarArroba() {
    const raw = document.getElementById('valorArroba').value.trim();
    valorArroba = raw === '' ? null : (parseFloat(raw) || null);
    renderTouros();
    await fetch('/api/catalogo/config', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({valor_arroba: valorArroba})
    });
}

document.getElementById('valorArroba').addEventListener('change', salvarArroba);
```

- [ ] **Step 7: Carregar a arroba antes da tabela**

Em `templates/estoque_grupo.html`, no final do `<script>`, substitua a última linha:

```javascript
loadGrupo();
```

por:

```javascript
loadArroba().then(loadGrupo);
```

Assim o valor da arroba é carregado antes da tabela renderizar, e a coluna Preço já aparece calculada na primeira renderização.

- [ ] **Step 8: Sanidade — a suíte de testes continua verde**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS — 25 testes (esta mudança é só de template, não afeta os testes; confirme que nada quebrou).

- [ ] **Step 9: Verificação manual no navegador**

Suba o app, abra `/estoque/<grupo>`. Confirme: o campo "Valor da Arroba" aparece acima da tabela; ao digitar um valor e sair do campo, a coluna Preço recalcula na hora em todas as linhas; recarregar a página mantém o valor; o modal de edição do touro não tem mais o campo de preço.

- [ ] **Step 10: Commit**

```bash
git add templates/estoque_grupo.html
git commit -m "feat(preco): arroba field with live price recompute on group page"
```

---

## Resumo das tarefas

| # | Tarefa | Entrega |
|---|---|---|
| 1 | Schema | Coluna `valor_arroba` em `catalogo_config` + migração |
| 2 | Módulo da fórmula | `precificacao.py` com `preco_catalogo` e coeficientes |
| 3 | Endpoints de config | GET devolve / POST aceita `valor_arroba` |
| 4 | Catálogo público | `/c/<token>/dados` calcula o preço pela fórmula |
| 5 | PDF de orçamento | `gerar_pdf_orcamento_touros` calcula o preço; testes atualizados |
| 6 | Edição de touro | `api_estoque_editar` não aceita mais `preco` |
| 7 | Tela do grupo | Campo da arroba + recálculo ao vivo + fim do preço manual |
