# Vídeos e vendidos no catálogo público — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Adicionar link de vídeo por touro no catálogo público (com embed inteligente) e tornar touros vendidos visíveis em cinza com selo "VENDIDO", sem poder selecionar pro orçamento.

**Architecture:** Coluna nova `video_url` em `estoque_touros`. Módulo novo `videos.py` (estilo `precificacao.py`) com `normalize_video_url()` que detecta YouTube/Vimeo/mp4/externo via regex e retorna `kind`/`embed_url`/`thumb_url`/`external_url`. Endpoint novo `POST /api/estoque/<id>/video`. Rota `/c/<token>/dados` passa a incluir vendidos (com flag) e campos de vídeo. PDF de orçamento mantém rejeição server-side de vendidos.

**Tech Stack:** Python 3 / Flask / SQLite, pytest, HTML/CSS/Vanilla JS (Barlow + Barlow Condensed + DM Mono), ReportLab (pdf, sem mudança).

**Spec:** [docs/superpowers/specs/2026-05-20-videos-e-vendidos-catalogo-design.md](../specs/2026-05-20-videos-e-vendidos-catalogo-design.md)

---

## Task 1: Schema — coluna `video_url` em estoque_touros

**Files:**
- Modify: `schema.sql:132-153` (adicionar coluna em `CREATE TABLE estoque_touros`)
- Modify: `app.py` (em `init_db()`, depois das migrações de `preco` e `valor_arroba`, por volta da linha 163)
- Modify: `tests/test_catalogo.py:50-70` (atualizar helper `_insert_touro` pra aceitar `video_url`)
- Test: `tests/test_catalogo.py` (teste de presença da coluna)

- [ ] **Step 1: Escrever o teste da nova coluna**

Adicionar no final de `tests/test_catalogo.py`:

```python
def test_schema_tem_coluna_video_url(client):
    with client.application.app_context():
        db = flask_app_module.get_db()
        cols = [r[1] for r in
                db.execute("PRAGMA table_info(estoque_touros)").fetchall()]
        assert 'video_url' in cols
```

- [ ] **Step 2: Rodar o teste — deve falhar**

Run: `pytest tests/test_catalogo.py::test_schema_tem_coluna_video_url -v`
Expected: FAIL — `'video_url' not in cols`.

- [ ] **Step 3: Adicionar a coluna no `schema.sql`**

Em `schema.sql`, dentro do `CREATE TABLE IF NOT EXISTS estoque_touros (...)`, depois de `obs TEXT,` e antes de `created_at`, inserir:

```sql
    video_url   TEXT,
```

Resultado: a definição da tabela agora tem `obs TEXT,` `video_url TEXT,` `created_at DATETIME DEFAULT CURRENT_TIMESTAMP,`.

- [ ] **Step 4: Adicionar a migração em `init_db()`**

Em `app.py`, depois do bloco de migração de `valor_arroba` (logo após a linha que dizia `db.execute("ALTER TABLE catalogo_config ADD COLUMN valor_arroba REAL")`), inserir:

```python
    # Migração: coluna `video_url` em estoque_touros (bancos legados)
    cols = [r[1] for r in db.execute("PRAGMA table_info(estoque_touros)").fetchall()]
    if 'video_url' not in cols:
        db.execute("ALTER TABLE estoque_touros ADD COLUMN video_url TEXT")
```

- [ ] **Step 5: Atualizar o helper `_insert_touro`**

Em `tests/test_catalogo.py:50-70`, atualizar a lista `cols` e o dict `defaults`:

```python
def _insert_touro(client, **kw):
    """Insere um touro de estoque no DB temporário."""
    with client.application.app_context():
        db = flask_app_module.get_db()
        db.execute(
            "INSERT OR IGNORE INTO estoque_grupos (id, nome) VALUES (1, 'Safra Teste')"
        )
        cols = ['brinco', 'grupo_id', 'iciagen', 'idesm', 'rmat', 'ifrig',
                'peso', 'data_nasc', 'pai', 'preco', 'vendido', 'video_url']
        defaults = {
            'brinco': 'A1', 'grupo_id': 1, 'iciagen': 0.50, 'idesm': 0.30,
            'rmat': 0.20, 'ifrig': 0.10, 'peso': 480, 'data_nasc': '01/01/2023',
            'pai': 'TOURO PAI', 'preco': 10000.0, 'vendido': 0, 'video_url': None,
        }
        defaults.update(kw)
        db.execute(
            f"INSERT INTO estoque_touros ({','.join(cols)}) "
            f"VALUES ({','.join('?' * len(cols))})",
            [defaults[c] for c in cols]
        )
        db.commit()
```

- [ ] **Step 6: Rodar os testes**

Run: `pytest tests/test_catalogo.py -v`
Expected: PASS pra todos, incluindo o novo `test_schema_tem_coluna_video_url`.

- [ ] **Step 7: Commit**

```bash
git add schema.sql app.py tests/test_catalogo.py
git commit -m "feat(video): add video_url column to estoque_touros"
```

---

## Task 2: `videos.py` — YouTube e Vimeo

**Files:**
- Create: `videos.py`
- Test: `tests/test_videos.py`

- [ ] **Step 1: Escrever os testes do YouTube**

Criar `tests/test_videos.py` com:

```python
from videos import normalize_video_url


def test_youtube_watch_url():
    r = normalize_video_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'
    assert r['thumb_url'] == 'https://img.youtube.com/vi/dQw4w9WgXcQ/hqdefault.jpg'
    assert r['external_url'] == 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'


def test_youtube_short_url():
    r = normalize_video_url("https://youtu.be/dQw4w9WgXcQ")
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'
    assert r['thumb_url'] == 'https://img.youtube.com/vi/dQw4w9WgXcQ/hqdefault.jpg'


def test_youtube_shorts_url():
    r = normalize_video_url("https://www.youtube.com/shorts/dQw4w9WgXcQ")
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'


def test_youtube_with_extra_params():
    r = normalize_video_url(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s&list=PLAY"
    )
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'
```

- [ ] **Step 2: Rodar — devem falhar (módulo não existe)**

Run: `pytest tests/test_videos.py -v`
Expected: `ModuleNotFoundError: No module named 'videos'`.

- [ ] **Step 3: Criar `videos.py` com a implementação inicial**

Criar `videos.py` na raiz do projeto:

```python
"""Detecção e normalização de URLs de vídeo do catálogo público.

Recebe a URL crua salva em `estoque_touros.video_url` e devolve uma estrutura
estável (`kind`, `embed_url`, `thumb_url`, `external_url`) que o front-end
e o PDF consomem. Detecção via regex, sem chamadas externas.
"""

import re

_MAX_URL_LEN = 500

_RE_YOUTUBE = re.compile(
    r'^https?://(?:www\.|m\.)?'
    r'(?:youtube\.com/(?:watch\?(?:[^&]*&)*v=|shorts/|embed/)|youtu\.be/)'
    r'([A-Za-z0-9_-]{11})'
)

_RE_VIMEO = re.compile(
    r'^https?://(?:www\.)?vimeo\.com/(\d+)'
)

_RE_DIRECT_VIDEO = re.compile(
    r'^https?://[^?\s]+\.(?:mp4|webm|ogg|mov)(?:\?.*)?$',
    re.IGNORECASE,
)

_RE_GENERIC_URL = re.compile(r'^https?://[^\s]+$')


def _none():
    return {
        'kind': 'none',
        'embed_url': None,
        'thumb_url': None,
        'external_url': None,
    }


def normalize_video_url(url):
    """Detecta o tipo de uma URL de vídeo e devolve campos prontos pro front.

    Retorna sempre um dict com 4 chaves:
      kind: 'youtube' | 'vimeo' | 'video' | 'external' | 'none'
      embed_url, thumb_url, external_url: str | None
    """
    if not isinstance(url, str):
        return _none()
    url = url.strip()
    if not url or len(url) > _MAX_URL_LEN:
        return _none()

    m = _RE_YOUTUBE.match(url)
    if m:
        vid = m.group(1)
        return {
            'kind': 'youtube',
            'embed_url': f'https://www.youtube-nocookie.com/embed/{vid}',
            'thumb_url': f'https://img.youtube.com/vi/{vid}/hqdefault.jpg',
            'external_url': url,
        }

    m = _RE_VIMEO.match(url)
    if m:
        vid = m.group(1)
        return {
            'kind': 'vimeo',
            'embed_url': f'https://player.vimeo.com/video/{vid}',
            'thumb_url': None,
            'external_url': url,
        }

    return _none()
```

- [ ] **Step 4: Rodar os testes de YouTube**

Run: `pytest tests/test_videos.py -v`
Expected: PASS nos 4 testes de YouTube.

- [ ] **Step 5: Adicionar teste do Vimeo**

Em `tests/test_videos.py`, adicionar:

```python
def test_vimeo_url():
    r = normalize_video_url("https://vimeo.com/123456789")
    assert r['kind'] == 'vimeo'
    assert r['embed_url'] == 'https://player.vimeo.com/video/123456789'
    assert r['thumb_url'] is None
    assert r['external_url'] == 'https://vimeo.com/123456789'
```

- [ ] **Step 6: Rodar**

Run: `pytest tests/test_videos.py::test_vimeo_url -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add videos.py tests/test_videos.py
git commit -m "feat(video): add YouTube and Vimeo detection in videos module"
```

---

## Task 3: `videos.py` — Vídeo direto, externo, rejeições

**Files:**
- Modify: `videos.py`
- Modify: `tests/test_videos.py`

- [ ] **Step 1: Escrever os testes de vídeo direto e externo**

Adicionar em `tests/test_videos.py`:

```python
def test_direct_video_mp4():
    r = normalize_video_url("https://exemplo.com/touro.mp4")
    assert r['kind'] == 'video'
    assert r['embed_url'] == 'https://exemplo.com/touro.mp4'
    assert r['thumb_url'] is None
    assert r['external_url'] == 'https://exemplo.com/touro.mp4'


def test_direct_video_with_query():
    r = normalize_video_url("https://cdn.exemplo.com/v.mp4?token=xyz123")
    assert r['kind'] == 'video'
    assert r['embed_url'] == 'https://cdn.exemplo.com/v.mp4?token=xyz123'


def test_direct_video_webm():
    r = normalize_video_url("https://exemplo.com/v.webm")
    assert r['kind'] == 'video'


def test_external_url_drive():
    r = normalize_video_url("https://drive.google.com/file/d/abc/view")
    assert r['kind'] == 'external'
    assert r['embed_url'] is None
    assert r['thumb_url'] is None
    assert r['external_url'] == 'https://drive.google.com/file/d/abc/view'


def test_external_url_instagram():
    r = normalize_video_url("https://www.instagram.com/p/ABC/")
    assert r['kind'] == 'external'
```

- [ ] **Step 2: Rodar — devem falhar (caem em `_none` por enquanto)**

Run: `pytest tests/test_videos.py -v -k "direct or external"`
Expected: FAIL — `'kind' == 'none' != 'video'`.

- [ ] **Step 3: Adicionar detecção de vídeo direto e externo no `normalize_video_url`**

Em `videos.py`, depois do bloco de Vimeo e antes do `return _none()`, inserir:

```python
    if _RE_DIRECT_VIDEO.match(url):
        return {
            'kind': 'video',
            'embed_url': url,
            'thumb_url': None,
            'external_url': url,
        }

    if _RE_GENERIC_URL.match(url):
        return {
            'kind': 'external',
            'embed_url': None,
            'thumb_url': None,
            'external_url': url,
        }
```

- [ ] **Step 4: Rodar — devem passar**

Run: `pytest tests/test_videos.py -v`
Expected: PASS nos 9 testes.

- [ ] **Step 5: Escrever os testes de rejeição**

Adicionar em `tests/test_videos.py`:

```python
def test_rejects_javascript_scheme():
    r = normalize_video_url("javascript:alert(1)")
    assert r['kind'] == 'none'


def test_rejects_data_scheme():
    r = normalize_video_url("data:text/html,<script>alert(1)</script>")
    assert r['kind'] == 'none'


def test_rejects_no_scheme():
    r = normalize_video_url("youtube.com/watch?v=ABC")
    assert r['kind'] == 'none'


def test_empty_string_is_none():
    assert normalize_video_url("").get('kind') == 'none'


def test_none_input_is_none():
    assert normalize_video_url(None).get('kind') == 'none'


def test_whitespace_only_is_none():
    assert normalize_video_url("   ").get('kind') == 'none'


def test_url_too_long_is_none():
    longa = "https://exemplo.com/" + "a" * 600
    assert normalize_video_url(longa).get('kind') == 'none'
```

- [ ] **Step 6: Rodar — devem passar de cara (já caem em `_none`)**

Run: `pytest tests/test_videos.py -v`
Expected: PASS nos 16 testes.

- [ ] **Step 7: Commit**

```bash
git add videos.py tests/test_videos.py
git commit -m "feat(video): handle direct video, external URLs, and rejection cases"
```

---

## Task 4: Endpoint `POST /api/estoque/<id>/video`

**Files:**
- Modify: `app.py` (adicionar rota nova logo depois de `api_estoque_editar`, por volta da linha 1870)
- Modify: `tests/test_catalogo.py` (testes da rota)

- [ ] **Step 1: Escrever os testes**

Adicionar no final de `tests/test_catalogo.py`:

```python
def test_set_video_url_valida_youtube(client):
    _insert_touro(client, brinco="V1")
    r = client.post("/api/estoque/1/video",
                    json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert r.status_code == 200
    assert r.json["ok"] is True
    assert r.json["kind"] == "youtube"
    assert r.json["embed_url"].startswith("https://www.youtube-nocookie.com/embed/")
    with client.application.app_context():
        db = flask_app_module.get_db()
        row = db.execute("SELECT video_url FROM estoque_touros WHERE id=1").fetchone()
        assert row["video_url"] == "https://youtu.be/dQw4w9WgXcQ"


def test_set_video_url_invalida_javascript(client):
    _insert_touro(client, brinco="V2")
    r = client.post("/api/estoque/1/video",
                    json={"url": "javascript:alert(1)"})
    assert r.status_code == 400
    assert "url" in r.json["erro"].lower() or "inválid" in r.json["erro"].lower()


def test_set_video_url_remover(client):
    _insert_touro(client, brinco="V3", video_url="https://youtu.be/ABC")
    r = client.post("/api/estoque/1/video", json={"url": None})
    assert r.status_code == 200
    assert r.json["kind"] == "none"
    with client.application.app_context():
        db = flask_app_module.get_db()
        row = db.execute("SELECT video_url FROM estoque_touros WHERE id=1").fetchone()
        assert row["video_url"] is None


def test_set_video_url_sem_login(client):
    _insert_touro(client, brinco="V4")
    with client.session_transaction() as s:
        s.clear()
    r = client.post("/api/estoque/1/video",
                    json={"url": "https://youtu.be/X"})
    assert r.status_code == 401


def test_set_video_url_touro_inexistente(client):
    r = client.post("/api/estoque/999/video",
                    json={"url": "https://youtu.be/X"})
    assert r.status_code == 404
```

- [ ] **Step 2: Rodar — devem falhar (rota não existe)**

Run: `pytest tests/test_catalogo.py -k "set_video" -v`
Expected: FAIL — 404 em vez do status esperado nos testes positivos.

- [ ] **Step 3: Adicionar o import no topo do `app.py`**

Procurar a linha do import de `precificacao` em `app.py` (algo como `from precificacao import preco_catalogo`) e adicionar logo abaixo:

```python
from videos import normalize_video_url
```

- [ ] **Step 4: Adicionar a rota nova**

Em `app.py`, logo depois da função `api_estoque_editar` (por volta da linha 1869, antes de `api_estoque_vender`), inserir:

```python
@app.route('/api/estoque/<int:touro_id>/video', methods=['POST'])
@api_login_required
def api_estoque_set_video(touro_id):
    db = get_db()
    existe = db.execute(
        "SELECT id FROM estoque_touros WHERE id=?", (touro_id,)
    ).fetchone()
    if existe is None:
        return jsonify({'erro': 'Touro não encontrado'}), 404

    data = request.get_json(silent=True) or {}
    url = data.get('url')

    if url is None or (isinstance(url, str) and not url.strip()):
        db.execute(
            "UPDATE estoque_touros SET video_url=NULL WHERE id=?",
            (touro_id,)
        )
        db.commit()
        return jsonify({
            'ok': True,
            'kind': 'none',
            'embed_url': None,
            'thumb_url': None,
            'external_url': None,
        })

    info = normalize_video_url(url)
    if info['kind'] == 'none':
        return jsonify({'erro': 'URL inválida'}), 400

    db.execute(
        "UPDATE estoque_touros SET video_url=? WHERE id=?",
        (url.strip(), touro_id)
    )
    db.commit()
    return jsonify({'ok': True, **info})
```

- [ ] **Step 5: Rodar — devem passar**

Run: `pytest tests/test_catalogo.py -k "set_video" -v`
Expected: PASS nos 5 testes.

- [ ] **Step 6: Rodar toda a suíte pra confirmar que nada quebrou**

Run: `pytest -v`
Expected: PASS em tudo (63 + 1 schema + 17 videos + 5 endpoint = 86 verdes nesse ponto).

- [ ] **Step 7: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(video): add POST /api/estoque/<id>/video endpoint"
```

---

## Task 5: `/c/<token>/dados` — inclui vendidos + campos de vídeo

**Files:**
- Modify: `app.py:1608-1633` (rota `catalogo_publico_dados`)
- Modify: `tests/test_catalogo.py` (atualizar `test_catalogo_dados_so_disponiveis` e adicionar novos testes)

- [ ] **Step 1: Atualizar o teste existente que assume vendidos escondidos**

Em `tests/test_catalogo.py`, **substituir** o teste `test_catalogo_dados_so_disponiveis` (linha 139) por:

```python
def test_catalogo_dados_inclui_vendidos(client):
    token = _token(client)
    _insert_touro(client, brinco="DISP", vendido=0, preco=10000)
    _insert_touro(client, brinco="VEND", vendido=1, preco=9000)
    r = client.get(f"/c/{token}/dados")
    assert r.status_code == 200
    touros = {t["brinco"]: t for t in r.json["touros"]}
    assert "DISP" in touros and touros["DISP"]["vendido"] == 0
    assert "VEND" in touros and touros["VEND"]["vendido"] == 1
```

- [ ] **Step 2: Escrever os testes de campos de vídeo**

Adicionar em `tests/test_catalogo.py`:

```python
def test_catalogo_dados_inclui_campos_video_youtube(client):
    token = _token(client)
    _insert_touro(client, brinco="YT",
                  video_url="https://youtu.be/dQw4w9WgXcQ")
    r = client.get(f"/c/{token}/dados").json["touros"][0]
    assert r["video_kind"] == "youtube"
    assert r["video_embed"].startswith("https://www.youtube-nocookie.com/embed/")
    assert r["video_thumb"].startswith("https://img.youtube.com/vi/")
    assert r["video_external"] == "https://youtu.be/dQw4w9WgXcQ"


def test_catalogo_dados_sem_video(client):
    token = _token(client)
    _insert_touro(client, brinco="SV", video_url=None)
    r = client.get(f"/c/{token}/dados").json["touros"][0]
    assert r["video_kind"] == "none"
    assert r["video_embed"] is None
    assert r["video_thumb"] is None
    assert r["video_external"] is None
```

- [ ] **Step 3: Rodar — todos os 3 testes novos/alterados devem falhar**

Run: `pytest tests/test_catalogo.py -k "inclui_vendidos or inclui_campos_video or sem_video" -v`
Expected: FAIL — payload atual não traz `vendido`/`video_*` e ainda filtra vendido=0.

- [ ] **Step 4: Atualizar a rota `catalogo_publico_dados`**

Em `app.py`, substituir o corpo de `catalogo_publico_dados` (linhas 1608-1633) por:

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
               et.peso, et.data_pesagem, et.vendido, et.video_url,
               COALESCE(eg.nome, 'Sem safra') AS grupo
        FROM estoque_touros et
        LEFT JOIN estoque_grupos eg ON eg.id = et.grupo_id
        ORDER BY eg.nome, et.iciagen IS NULL, et.iciagen DESC
    """).fetchall()
    valor_arroba = cfg['valor_arroba']
    touros = []
    for r in rows:
        t = dict(r)
        t['preco'] = preco_catalogo(r['iciagen'], valor_arroba)
        v = normalize_video_url(r['video_url'])
        t['video_kind'] = v['kind']
        t['video_embed'] = v['embed_url']
        t['video_thumb'] = v['thumb_url']
        t['video_external'] = v['external_url']
        # video_url crú já está em t (vem do dict(r)); removemos pra não vazar
        t.pop('video_url', None)
        touros.append(t)
    return jsonify({
        'titulo': cfg['titulo'],
        'touros': touros,
    })
```

- [ ] **Step 5: Rodar a suíte inteira**

Run: `pytest -v`
Expected: PASS em tudo. O teste antigo `test_orcamento_route_touro_vendido_400` continua passando porque a rejeição é no `gerar_pdf_orcamento_touros`, não no endpoint de dados.

- [ ] **Step 6: Commit**

```bash
git add app.py tests/test_catalogo.py
git commit -m "feat(video): include sold bulls and video fields in /c/<token>/dados"
```

---

## Task 6: Admin UI — coluna "Vídeo" + mini-modal

**Files:**
- Modify: `templates/estoque_grupo.html` (coluna, modal, JS)

Sem testes automatizados — verificação visual via `preview_*` no Task 9.

- [ ] **Step 1: Adicionar a coluna "Vídeo" no cabeçalho da tabela**

Em `templates/estoque_grupo.html:57`, substituir o `<th>` block. A linha atual é:

```html
                    <th>IFRIG</th><th>Preço</th><th>Status</th><th>Valor</th><th>Acoes</th>
```

Substituir por:

```html
                    <th>IFRIG</th><th>Preço</th><th>Vídeo</th><th>Status</th><th>Valor</th><th>Acoes</th>
```

E atualizar o `colspan="14"` na linha 188 pra `colspan="15"`:

```javascript
        tbody.innerHTML = '<tr><td colspan="15" style="text-align:center;color:var(--gray40);padding:40px">Nenhum touro nesta safra. Importe uma planilha.</td></tr>';
```

- [ ] **Step 2: Adicionar a célula de vídeo no `renderTouros()`**

Em `templates/estoque_grupo.html`, dentro do template literal de cada `<tr>` (linhas 213-228), entre `<td class="mono" style="font-size:12px">${precoStr}</td>` e `<td>${status}</td>`, inserir:

```javascript
            <td>${botaoVideo(t)}</td>
```

E adicionar a função helper logo antes de `function renderTouros() {` (depois do `function setSort`):

```javascript
function botaoVideo(t) {
    if (t.video_url) {
        const url = t.video_url.replace(/"/g, '&quot;');
        return `<button class="btn btn-red btn-sm" title="${url}" onclick='abrirVideoModal(${t.id}, ${JSON.stringify(t.video_url)})'>✓ Vídeo</button>`;
    }
    return `<button class="btn btn-outline btn-sm" onclick='abrirVideoModal(${t.id}, null)'>+ Vídeo</button>`;
}
```

> **Nota:** O endpoint interno `/api/estoque/grupos/<gid>` precisa devolver `video_url` no payload pra esse botão aparecer correto. Step 3 cobre isso.

- [ ] **Step 3: Confirmar que `api_estoque_grupo` já devolve `video_url`**

O SELECT em `app.py:1753` é `SELECT * FROM estoque_touros`, que pega `video_url` automaticamente após a migração do Task 1. Sem mudança no backend; só confirme a query e siga.

- [ ] **Step 4: Adicionar o mini-modal de vídeo no HTML**

Em `templates/estoque_grupo.html`, logo depois do `<!-- Modal edição -->` (depois da `</div>` que fecha `editModal`, por volta da linha 123), adicionar:

```html
<!-- Modal vídeo -->
<div id="videoModal" class="modal-overlay">
    <div class="modal-box" style="width:480px">
        <h3 style="font-family:'Barlow Condensed',sans-serif;font-size:18px;margin-bottom:16px">
            Vídeo do touro <span id="videoModalBrinco" style="font-family:'DM Mono',monospace"></span>
        </h3>
        <input type="hidden" id="videoTouroId">
        <div class="form-field">
            <label>Link do vídeo</label>
            <input type="url" id="videoUrlInput" placeholder="https://youtu.be/... ou https://drive.google.com/..."
                   style="width:100%;font-family:'DM Mono',monospace;font-size:12px">
        </div>
        <div id="videoKindChip" style="margin:8px 0 16px 0;font-size:12px"></div>
        <div style="display:flex;gap:8px;justify-content:space-between">
            <button id="btnRemoverVideo" class="btn btn-outline btn-sm" onclick="removerVideo()" style="display:none">Remover</button>
            <div style="display:flex;gap:8px;margin-left:auto">
                <button class="btn btn-outline btn-sm" onclick="fecharModal('videoModal')">Cancelar</button>
                <button class="btn btn-red btn-sm" onclick="salvarVideo()">Salvar</button>
            </div>
        </div>
    </div>
</div>
```

- [ ] **Step 5: Adicionar o JS do mini-modal**

Em `templates/estoque_grupo.html`, no bloco `{% block scripts %}` (depois de `async function renomearGrupo() { ... }`), adicionar:

```javascript
function detectarKindCliente(url) {
    if (!url || typeof url !== 'string') return 'none';
    url = url.trim();
    if (!url || url.length > 500) return 'none';
    if (/^https?:\/\/(?:www\.|m\.)?(?:youtube\.com\/(?:watch\?(?:[^&]*&)*v=|shorts\/|embed\/)|youtu\.be\/)[A-Za-z0-9_-]{11}/.test(url)) return 'youtube';
    if (/^https?:\/\/(?:www\.)?vimeo\.com\/\d+/.test(url)) return 'vimeo';
    if (/^https?:\/\/[^?\s]+\.(?:mp4|webm|ogg|mov)(?:\?.*)?$/i.test(url)) return 'video';
    if (/^https?:\/\/[^\s]+$/.test(url)) return 'external';
    return 'none';
}

function atualizarChipVideo() {
    const url = document.getElementById('videoUrlInput').value;
    const chip = document.getElementById('videoKindChip');
    if (!url.trim()) { chip.innerHTML = ''; return; }
    const k = detectarKindCliente(url);
    const labels = {
        youtube: '✓ YouTube (vai mostrar miniatura e embed)',
        vimeo: '✓ Vimeo (vai mostrar embed)',
        video: '✓ Vídeo direto (vai tocar inline)',
        external: '✓ Link externo (vai abrir em nova aba)',
        none: '✗ URL inválida',
    };
    const cor = k === 'none' ? '#D01B20' : '#1A1A1A';
    chip.innerHTML = `<span style="color:${cor}">${labels[k]}</span>`;
}

function abrirVideoModal(touroId, currentUrl) {
    document.getElementById('videoTouroId').value = touroId;
    document.getElementById('videoUrlInput').value = currentUrl || '';
    const brinco = (allTouros.find(t => t.id === touroId) || {}).brinco || '';
    document.getElementById('videoModalBrinco').textContent = brinco;
    document.getElementById('btnRemoverVideo').style.display = currentUrl ? 'inline-block' : 'none';
    atualizarChipVideo();
    document.getElementById('videoModal').style.display = 'flex';
    document.getElementById('videoUrlInput').focus();
}

document.getElementById('videoUrlInput').addEventListener('input', atualizarChipVideo);

async function salvarVideo() {
    const id = document.getElementById('videoTouroId').value;
    const url = document.getElementById('videoUrlInput').value.trim();
    const res = await fetch(`/api/estoque/${id}/video`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({url: url || null})
    });
    const data = await res.json();
    if (!res.ok) {
        alert(data.erro || 'Erro ao salvar o vídeo');
        return;
    }
    fecharModal('videoModal');
    loadGrupo();
}

async function removerVideo() {
    const id = document.getElementById('videoTouroId').value;
    await fetch(`/api/estoque/${id}/video`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({url: null})
    });
    fecharModal('videoModal');
    loadGrupo();
}
```

- [ ] **Step 6: Rodar a suíte (sanity check de regressão)**

Run: `pytest -v`
Expected: PASS — nada quebrou.

- [ ] **Step 7: Commit**

```bash
git add app.py templates/estoque_grupo.html
git commit -m "feat(video): video column and edit mini-modal in stoque grupo page"
```

---

## Task 7: Catálogo público — CSS e cards de vendidos

**Files:**
- Modify: `templates/catalogo_publico.html`

- [ ] **Step 1: Adicionar CSS pra `.card.vendido` e `.badge-vendido`**

Em `templates/catalogo_publico.html`, no bloco `<style>`, depois da linha `.card.sel { border-color:#D01B20; box-shadow:0 0 0 2px rgba(208,27,32,.15); }` (linha 21), inserir:

```css
        .card.vendido { opacity:0.6; filter:grayscale(1); border-color:#bbb; position:relative; }
        .card.vendido .card-preco { color:#999; font-weight:400; }
        .badge-vendido { position:absolute; top:10px; right:10px; background:#666; color:#fff;
                         padding:3px 8px; border-radius:3px; font-size:10px; font-weight:700;
                         letter-spacing:0.5px; font-family:'Barlow Condensed',sans-serif; }
```

- [ ] **Step 2: Mudar o `renderGrid` pra ramificar em `vendido`**

Em `templates/catalogo_publico.html:131-152`, substituir o `grid.innerHTML = lista.map(t => { ... }).join('');` por:

```javascript
        grid.innerHTML = lista.map(t => {
            const temPreco = t.preco !== null && t.preco !== undefined;
            const isSel = sel.has(t.id);
            const isVend = !!t.vendido;
            const classes = ['card'];
            if (isVend) classes.push('vendido');
            else if (isSel) classes.push('sel');
            const selo = isVend ? '<span class="badge-vendido">VENDIDO</span>' : '';
            const btnSel = (isVend || !temPreco) ? '' :
                `<button class="btn btn-sel ${isSel?'on':''}" data-sel="${t.id}">${isSel?'Selecionado':'Selecionar'}</button>`;
            return `<div class="${classes.join(' ')}">
                ${selo}
                <div class="card-top">
                    <span class="card-brinco">${esc(t.brinco)}</span>
                    <span class="card-safra">${esc(t.grupo)}</span>
                </div>
                <div class="card-icia">ICIAGen <strong>${num(t.iciagen)}</strong></div>
                <div class="card-row"><span>IDESM</span><span>${num(t.idesm)}</span></div>
                <div class="card-row"><span>RMAT</span><span>${num(t.rmat)}</span></div>
                <div class="card-row"><span>IFRIG</span><span>${num(t.ifrig)}</span></div>
                <div class="card-row"><span>Nascimento</span><span>${esc(t.data_nasc||'-')}</span></div>
                <div class="card-row"><span>Pai</span><span>${esc(t.pai||'-')}</span></div>
                <div class="card-row"><span>Peso</span><span>${t.peso?num(t.peso,0)+' kg':'-'}</span></div>
                <div class="card-preco ${temPreco?'':'consulta'}">${temPreco?moeda(t.preco):'Preço sob consulta'}</div>
                <div class="card-btns">
                    <button class="btn btn-ficha" data-ficha="${t.id}">Ver ficha</button>
                    ${btnSel}
                </div>
            </div>`;
        }).join('');
```

- [ ] **Step 3: Endurecer `toggleSel` contra IDs de vendidos**

Em `templates/catalogo_publico.html:159-163`, substituir `toggleSel`:

```javascript
    function toggleSel(id) {
        const t = touros.find(x => x.id === id);
        if (!t || t.vendido) return;
        if (sel.has(id)) sel.delete(id); else sel.add(id);
        renderGrid();
        renderCart();
    }
```

- [ ] **Step 4: Verificação manual rápida**

Subir o servidor local (em outro terminal: `python app.py`), abrir o catálogo (URL da config), conferir:
- Touros vendidos aparecem em cinza com selo "VENDIDO"
- Não dá pra clicar em "Selecionar" deles (botão sumiu)
- Touros disponíveis continuam normais

(Verificação visual completa fica pro Task 9.)

- [ ] **Step 5: Commit**

```bash
git add templates/catalogo_publico.html
git commit -m "feat(video): show sold bulls grayed out with VENDIDO badge in public catalog"
```

---

## Task 8: Catálogo público — exibição de vídeo no card e no modal

**Files:**
- Modify: `templates/catalogo_publico.html`

- [ ] **Step 1: CSS pra miniatura e badge de vídeo no card**

Em `templates/catalogo_publico.html`, no bloco `<style>`, adicionar (depois das regras `.card.vendido`):

```css
        .card-video-thumb { position:relative; width:100%; aspect-ratio:16/9; background:#000;
                            border-radius:5px; overflow:hidden; margin-bottom:10px; cursor:pointer; }
        .card-video-thumb img { width:100%; height:100%; object-fit:cover; }
        .card-video-thumb::after { content:'▶'; position:absolute; top:50%; left:50%;
                                   transform:translate(-50%,-50%); color:#fff; font-size:32px;
                                   text-shadow:0 2px 8px rgba(0,0,0,.6); pointer-events:none; }
        .badge-video { display:inline-block; background:#D01B20; color:#fff; font-size:10px;
                       font-weight:700; padding:3px 7px; border-radius:3px; cursor:pointer;
                       margin-bottom:8px; }
        .ficha-video { aspect-ratio:16/9; background:#000; border-radius:5px; overflow:hidden;
                       margin-bottom:14px; }
        .ficha-video iframe, .ficha-video video { width:100%; height:100%; border:0; }
        .ficha-video-link { display:block; text-align:center; padding:14px; background:#1A1A1A;
                            color:#fff; text-decoration:none; border-radius:5px; margin-bottom:14px;
                            font-weight:600; }
```

- [ ] **Step 2: Inserir miniatura/badge no card dentro do `renderGrid`**

No mesmo template literal do Task 7, inserir um helper logo no início do `map`. Substituir o início do `lista.map(t => { ... }`:

```javascript
        function blocoVideo(t) {
            if (!t.video_kind || t.video_kind === 'none') return '';
            if (t.video_kind === 'youtube' && t.video_thumb) {
                return `<div class="card-video-thumb" data-ficha="${t.id}">
                            <img src="${esc(t.video_thumb)}" alt="Vídeo do touro" loading="lazy">
                        </div>`;
            }
            return `<span class="badge-video" data-ficha="${t.id}">▶ Vídeo</span>`;
        }
        grid.innerHTML = lista.map(t => {
            const temPreco = t.preco !== null && t.preco !== undefined;
            const isSel = sel.has(t.id);
            const isVend = !!t.vendido;
            const classes = ['card'];
            if (isVend) classes.push('vendido');
            else if (isSel) classes.push('sel');
            const selo = isVend ? '<span class="badge-vendido">VENDIDO</span>' : '';
            const btnSel = (isVend || !temPreco) ? '' :
                `<button class="btn btn-sel ${isSel?'on':''}" data-sel="${t.id}">${isSel?'Selecionado':'Selecionar'}</button>`;
            return `<div class="${classes.join(' ')}">
                ${selo}
                ${blocoVideo(t)}
                <div class="card-top">
                    <span class="card-brinco">${esc(t.brinco)}</span>
                    <span class="card-safra">${esc(t.grupo)}</span>
                </div>
                <div class="card-icia">ICIAGen <strong>${num(t.iciagen)}</strong></div>
                <div class="card-row"><span>IDESM</span><span>${num(t.idesm)}</span></div>
                <div class="card-row"><span>RMAT</span><span>${num(t.rmat)}</span></div>
                <div class="card-row"><span>IFRIG</span><span>${num(t.ifrig)}</span></div>
                <div class="card-row"><span>Nascimento</span><span>${esc(t.data_nasc||'-')}</span></div>
                <div class="card-row"><span>Pai</span><span>${esc(t.pai||'-')}</span></div>
                <div class="card-row"><span>Peso</span><span>${t.peso?num(t.peso,0)+' kg':'-'}</span></div>
                <div class="card-preco ${temPreco?'':'consulta'}">${temPreco?moeda(t.preco):'Preço sob consulta'}</div>
                <div class="card-btns">
                    <button class="btn btn-ficha" data-ficha="${t.id}">Ver ficha</button>
                    ${btnSel}
                </div>
            </div>`;
        }).join('');
```

> O `data-ficha` no thumb e no badge usa o mesmo `querySelectorAll('[data-ficha]')` que já existe nas linhas 153-154 — clique abre o modal.

- [ ] **Step 3: Inserir seção de vídeo no modal `verFicha`**

Em `templates/catalogo_publico.html:175-202`, substituir o `verFicha`:

```javascript
    function verFicha(id) {
        const t = touros.find(x => x.id === id);
        if (!t) return;
        const temPreco = t.preco !== null && t.preco !== undefined;
        const titulo = t.vendido ? `VENDIDO — ${esc(t.brinco)}` : esc(t.brinco);

        let bloco = '';
        if (t.video_kind === 'youtube' || t.video_kind === 'vimeo') {
            bloco = `<div class="ficha-video"><iframe src="${esc(t.video_embed)}" allowfullscreen allow="autoplay; encrypted-media"></iframe></div>`;
        } else if (t.video_kind === 'video') {
            bloco = `<div class="ficha-video"><video controls src="${esc(t.video_external)}"></video></div>`;
        } else if (t.video_kind === 'external') {
            bloco = `<a class="ficha-video-link" href="${esc(t.video_external)}" target="_blank" rel="noopener noreferrer">▶ Abrir vídeo em nova aba</a>`;
        }

        document.getElementById('modalBox').innerHTML = `
            <h2>${titulo}</h2>
            <p style="color:#999;font-size:12px">${esc(t.grupo)}</p>
            ${bloco}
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
```

- [ ] **Step 4: Commit**

```bash
git add templates/catalogo_publico.html
git commit -m "feat(video): show video thumbnail/badge on card and embed in ficha modal"
```

---

## Task 9: Verificação final

**Files:** nenhum modificado — só testes e verificação visual.

- [ ] **Step 1: Rodar a suíte inteira**

Run: `pytest -v`
Expected: 88 verdes (63 anteriores + 1 schema + 17 videos + 5 endpoint + 2 novos em catalogo).

Se algum teste falhar, parar e diagnosticar antes de seguir.

- [ ] **Step 2: Subir o servidor de preview**

Use o tool `preview_start` pra inicializar; ele detecta o app Flask.

- [ ] **Step 3: Verificação visual — admin**

Navegar pra `/estoque/<gid>` de uma safra com touros. Conferir:
- Coluna "Vídeo" aparece entre Preço e Status
- Touros sem vídeo: botão branco `+ Vídeo`
- Clicar abre o mini-modal com input vazio
- Colar `https://youtu.be/dQw4w9WgXcQ`: chip mostra "✓ YouTube"
- Colar `javascript:alert(1)`: chip mostra "✗ URL inválida" em vermelho
- Salvar com YouTube válido → botão da linha vira vermelho `✓ Vídeo`
- Reabrir o modal e clicar "Remover" → botão volta a `+ Vídeo`

- [ ] **Step 4: Verificação visual — catálogo público (touros vendidos)**

Abrir o catálogo público (`/c/<token>`). Conferir:
- Touros vendidos aparecem misturados pela ordem ICIAGen, em cinza
- Selo "VENDIDO" no canto superior direito de cada card vendido
- Sem botão "Selecionar" nos vendidos; só "Ver ficha"
- Clicar "Ver ficha" de um vendido abre o modal com `VENDIDO — <BRINCO>` no título

- [ ] **Step 5: Verificação visual — catálogo público (vídeos)**

Voltar no admin, adicionar URLs de tipos diferentes pra 4 touros distintos:
- 1 YouTube
- 1 Vimeo (use `https://vimeo.com/76979871`)
- 1 mp4 direto (use `https://www.w3schools.com/html/mov_bbb.mp4`)
- 1 link externo (use `https://drive.google.com/`)

Voltar ao `/c/<token>`. Conferir:
- YouTube: card mostra miniatura grande com play ▶
- Vimeo / mp4 / externo: card mostra badge pequeno "▶ Vídeo"
- Clicar abre o modal com:
  - YouTube/Vimeo: iframe tocando
  - mp4: `<video controls>` tocando
  - Externo: link grande "Abrir vídeo em nova aba"

- [ ] **Step 6: Verificação de segurança via curl**

No terminal:

```bash
# Tentativa de gerar orçamento com touro vendido — deve voltar 400
curl -X POST http://localhost:5000/c/<TOKEN>/orcamento.pdf \
     -H "Content-Type: application/json" \
     -d '{"bull_ids":[<ID_DE_VENDIDO>]}'
```

Expected: 400 com `{"erro":"Touro <BRINCO> já foi vendido"}`.

- [ ] **Step 7: Commit final (se ainda houver mudanças não comitadas)**

```bash
git status
# Se algo apareceu de ajuste durante verificação visual:
git add <arquivos>
git commit -m "fix(video): adjustments from manual verification"
```

- [ ] **Step 8: Push pro origin/master**

Confirmar com o Ubirajara antes (não é hábito empurrar sem aprovação).
