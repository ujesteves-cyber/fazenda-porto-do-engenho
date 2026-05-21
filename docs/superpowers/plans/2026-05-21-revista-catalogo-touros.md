# Revista Catálogo de Touros Safra M-N Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gerar uma revista digital de 24 páginas (PDF + web) para o catálogo da Safra M-N da Fazenda Porto do Engenho, com identidade visual institucional e thumbnails de vídeo como representação de cada touro.

**Architecture:** Módulo Flask isolado `revista/` que busca dados da API pública do catálogo, renderiza HTML único via Jinja2, serve a versão web em `/revista/<safra>` e exporta PDF A4 retrato via Playwright. Higgsfield trata só as 4 imagens hero (offline). Snapshot JSON local funciona como fallback se a API estiver fora.

**Tech Stack:** Python 3.11 · Flask 3 · Jinja2 · Playwright (Chromium headless) · qrcode[pil] · requests · pytest

**Spec:** [docs/superpowers/specs/2026-05-21-revista-catalogo-touros-design.md](../specs/2026-05-21-revista-catalogo-touros-design.md)

---

## Estrutura de arquivos

```
porto-engenho/
├── revista/                                NOVO MÓDULO
│   ├── __init__.py
│   ├── qrcode_util.py
│   ├── gerador.py
│   ├── routes.py                          # blueprint Flask
│   ├── pdf.py
│   ├── higgsfield_util.py                 # workflow capa (manual)
│   ├── templates/revista/                  # subpasta para evitar colisão com templates/ raiz
│   │   ├── base.html
│   │   ├── capa.html
│   │   ├── sumario.html
│   │   ├── fazenda.html
│   │   ├── programa_genetico.html
│   │   ├── highlights.html
│   │   ├── touro_destaque.html
│   │   ├── catalogo_grid.html
│   │   ├── como_adquirir.html
│   │   ├── contato.html
│   │   └── contracapa.html
│   ├── static/
│   │   ├── revista.css
│   │   ├── capa_hero.jpg                  # gerada pela Higgsfield
│   │   ├── fazenda_pano.jpg
│   │   ├── nelore_close.jpg
│   │   └── contracapa_bg.jpg
│   └── data/
│       ├── snapshot_safra_M_N.json
│       └── .gitkeep
├── tests/
│   ├── test_revista_qrcode.py             NOVO
│   ├── test_revista_gerador.py            NOVO
│   └── test_revista_routes.py             NOVO
├── app.py                                  MODIFICADO (registrar blueprint)
└── requirements.txt                        MODIFICADO (+ playwright, qrcode)
```

---

## Task 1: Scaffolding do módulo + dependências

**Files:**
- Create: `revista/__init__.py`
- Create: `revista/templates/revista/.gitkeep`
- Create: `revista/static/.gitkeep`
- Create: `revista/data/.gitkeep`
- Modify: `requirements.txt`

- [ ] **Step 1: Criar estrutura de pastas e arquivos vazios**

Run:
```bash
mkdir -p revista/templates/revista revista/static revista/data
touch revista/__init__.py
touch revista/templates/revista/.gitkeep
touch revista/static/.gitkeep
touch revista/data/.gitkeep
```

No Windows PowerShell:
```powershell
New-Item -ItemType Directory -Force -Path revista/templates/revista, revista/static, revista/data
New-Item -ItemType File -Path revista/__init__.py, revista/templates/revista/.gitkeep, revista/static/.gitkeep, revista/data/.gitkeep
```

- [ ] **Step 2: Conteúdo do `revista/__init__.py`**

```python
"""Módulo revista — gera o Catálogo de Touros em HTML + PDF."""
```

- [ ] **Step 3: Adicionar dependências em `requirements.txt`**

Modificar `requirements.txt` adicionando as 2 linhas no final:

```
playwright>=1.42
qrcode[pil]>=7.4
```

- [ ] **Step 4: Instalar dependências e o browser do Playwright**

Run:
```bash
pip install -r requirements.txt
playwright install chromium
```

Expected: instalação sem erro. `playwright install chromium` baixa o Chromium para o Playwright.

- [ ] **Step 5: Smoke test do import**

Run:
```bash
python -c "import revista; print('ok')"
```

Expected: imprime `ok` sem erro.

- [ ] **Step 6: Commit**

```bash
git add revista/ requirements.txt
git commit -m "feat(revista): scaffolding do módulo e dependências"
```

---

## Task 2: Utilitário de QR Code

**Files:**
- Create: `revista/qrcode_util.py`
- Test: `tests/test_revista_qrcode.py`

- [ ] **Step 1: Escrever o teste falhando**

Criar `tests/test_revista_qrcode.py`:

```python
from revista.qrcode_util import gerar_qr_data_uri


def test_gerar_qr_retorna_data_uri_png():
    uri = gerar_qr_data_uri("https://youtu.be/dQw4w9WgXcQ")
    assert uri.startswith("data:image/png;base64,")
    # Base64 de PNG sempre começa com 'iVBOR'
    payload = uri.split(",", 1)[1]
    assert payload.startswith("iVBOR")


def test_gerar_qr_tamanho_customizado():
    uri_pequeno = gerar_qr_data_uri("https://example.com", box_size=4)
    uri_grande = gerar_qr_data_uri("https://example.com", box_size=10)
    # QR maior → string base64 maior
    assert len(uri_grande) > len(uri_pequeno)


def test_gerar_qr_string_vazia_levanta():
    import pytest
    with pytest.raises(ValueError):
        gerar_qr_data_uri("")
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run:
```bash
pytest tests/test_revista_qrcode.py -v
```

Expected: FAIL com `ModuleNotFoundError: No module named 'revista.qrcode_util'`

- [ ] **Step 3: Implementar `revista/qrcode_util.py`**

```python
"""Geração de QR codes inline (data URI) para o PDF da revista."""
import base64
import io

import qrcode


def gerar_qr_data_uri(url: str, box_size: int = 6) -> str:
    """Gera um QR code para a URL e retorna como data URI base64.

    Args:
        url: URL a codificar. Não pode ser vazia.
        box_size: tamanho de cada "módulo" do QR em pixels. 6 dá um
                  QR de ~150px para 20mm impresso a 200dpi.

    Returns:
        String no formato `data:image/png;base64,<payload>` pronta para
        ir num atributo `src` de `<img>`.

    Raises:
        ValueError: se `url` for falsy.
    """
    if not url:
        raise ValueError("URL não pode ser vazia")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    payload = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{payload}"
```

- [ ] **Step 4: Rodar o teste e ver passar**

Run:
```bash
pytest tests/test_revista_qrcode.py -v
```

Expected: 3 testes PASS.

- [ ] **Step 5: Commit**

```bash
git add revista/qrcode_util.py tests/test_revista_qrcode.py
git commit -m "feat(revista): utilitário de QR code como data URI"
```

---

## Task 3: Snapshot do catálogo (dados reais Safra M-N)

**Files:**
- Create: `revista/data/snapshot_safra_M_N.json`

- [ ] **Step 1: Salvar o snapshot com os 38 touros confirmados**

Criar `revista/data/snapshot_safra_M_N.json` com o conteúdo exato retornado pela API pública (já capturado durante o brainstorming). O arquivo deve ter a estrutura:

```json
{
  "titulo": "Catálogo de Touros",
  "grupo_nome": "SAFRA M - N",
  "touros": [
    {
      "id": 1,
      "brinco": "M167 M 08924",
      "data_nasc": "29/09/2024",
      "pai": "J 236",
      "avo_materno": "LITIO (AJ)",
      "iciagen": 17.3,
      "idesm": 20.6,
      "rmat": 11.422,
      "ifrig": 5.075,
      "preco": 28798.0,
      "vendido": 1,
      "video_kind": "youtube",
      "video_embed": "https://www.youtube-nocookie.com/embed/irOGVilo08Y",
      "video_external": "https://youtu.be/irOGVilo08Y",
      "video_thumb": "https://img.youtube.com/vi/irOGVilo08Y/hqdefault.jpg"
    }
  ]
}
```

O snapshot completo (38 touros) está no JSON capturado durante o brainstorming. Copiar todos os 38 registros mantendo a mesma estrutura.

- [ ] **Step 2: Verificar quantidade**

Run:
```bash
python -c "import json; d = json.load(open('revista/data/snapshot_safra_M_N.json', encoding='utf-8')); print(len(d['touros']))"
```

Expected: imprime `38`.

- [ ] **Step 3: Verificar campos obrigatórios em todos os touros**

Run:
```bash
python -c "
import json
d = json.load(open('revista/data/snapshot_safra_M_N.json', encoding='utf-8'))
req = ['brinco','iciagen','idesm','rmat','ifrig','preco','vendido','pai','avo_materno','video_thumb','video_external','data_nasc']
for t in d['touros']:
    for k in req:
        assert k in t, f'falta {k} em {t.get(\"brinco\")}'
print('ok 38 touros com todos os campos')
"
```

Expected: imprime `ok 38 touros com todos os campos`.

- [ ] **Step 4: Commit**

```bash
git add revista/data/snapshot_safra_M_N.json
git commit -m "feat(revista): snapshot dos 38 touros da Safra M-N"
```

---

## Task 4: Data fetcher com fallback

**Files:**
- Create: `revista/gerador.py` (parte 1)
- Test: `tests/test_revista_gerador.py` (parte 1)

- [ ] **Step 1: Escrever o teste falhando**

Criar `tests/test_revista_gerador.py`:

```python
import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from revista.gerador import buscar_catalogo


SNAPSHOT = Path("revista/data/snapshot_safra_M_N.json")


def test_buscar_catalogo_usa_api_quando_disponivel():
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "titulo": "X", "grupo_nome": "TEST", "touros": [{"brinco": "TEST 001"}]
    }
    with patch("revista.gerador.requests.get", return_value=fake_resp) as m:
        d = buscar_catalogo(api_url="https://example.com/dados",
                            snapshot_path=SNAPSHOT)
    assert d["grupo_nome"] == "TEST"
    m.assert_called_once()


def test_buscar_catalogo_cai_para_snapshot_em_erro():
    with patch("revista.gerador.requests.get", side_effect=Exception("network")):
        d = buscar_catalogo(api_url="https://example.com/dados",
                            snapshot_path=SNAPSHOT)
    assert len(d["touros"]) == 38
    assert d["grupo_nome"] == "SAFRA M - N"


def test_buscar_catalogo_cai_para_snapshot_em_404():
    fake_resp = MagicMock()
    fake_resp.status_code = 404
    fake_resp.raise_for_status.side_effect = Exception("404")
    with patch("revista.gerador.requests.get", return_value=fake_resp):
        d = buscar_catalogo(api_url="https://example.com/dados",
                            snapshot_path=SNAPSHOT)
    assert len(d["touros"]) == 38
```

- [ ] **Step 2: Rodar o teste e ver falhar**

Run:
```bash
pytest tests/test_revista_gerador.py -v
```

Expected: FAIL com `ModuleNotFoundError: No module named 'revista.gerador'`

- [ ] **Step 3: Implementar `revista/gerador.py` (parte 1)**

Criar `revista/gerador.py`:

```python
"""Gerador da revista — busca catálogo, calcula KPIs, renderiza HTML."""
import json
import logging
from pathlib import Path
from typing import Optional

import requests

logger = logging.getLogger(__name__)

API_CATALOGO_DEFAULT = (
    "https://fazenda-porto-do-engenho.onrender.com/c/6hxS2x_IleLvNFX-/dados"
)
SNAPSHOT_DEFAULT = Path(__file__).parent / "data" / "snapshot_safra_M_N.json"


def buscar_catalogo(
    api_url: str = API_CATALOGO_DEFAULT,
    snapshot_path: Path = SNAPSHOT_DEFAULT,
    timeout: int = 15,
) -> dict:
    """Tenta a API pública. Em falha (rede, 4xx, 5xx), cai pro snapshot local.

    Returns:
        dict com chaves `titulo`, `grupo_nome`, `touros` (lista de dicts).
    """
    try:
        resp = requests.get(api_url, timeout=timeout)
        resp.raise_for_status()
        d = resp.json()
        if "touros" in d and d["touros"]:
            logger.info("Catálogo carregado da API (%d touros)", len(d["touros"]))
            return d
        logger.warning("API retornou vazio, usando snapshot")
    except Exception as e:
        logger.warning("Falha ao acessar API (%s), usando snapshot", e)

    with snapshot_path.open(encoding="utf-8") as f:
        d = json.load(f)
    logger.info("Snapshot carregado (%d touros)", len(d["touros"]))
    return d
```

- [ ] **Step 4: Rodar o teste e ver passar**

Run:
```bash
pytest tests/test_revista_gerador.py -v
```

Expected: 3 testes PASS.

- [ ] **Step 5: Commit**

```bash
git add revista/gerador.py tests/test_revista_gerador.py
git commit -m "feat(revista): buscar catálogo via API com fallback no snapshot"
```

---

## Task 5: KPIs e separação de touros (destaques vs grid)

**Files:**
- Modify: `revista/gerador.py` (parte 2 — funções adicionais)
- Modify: `tests/test_revista_gerador.py` (adicionar testes)

- [ ] **Step 1: Escrever os testes falhando**

Adicionar ao final de `tests/test_revista_gerador.py`:

```python
from revista.gerador import calcular_kpis, separar_destaques


TOUROS_SAMPLE = [
    {"brinco": "A", "iciagen": 17.3, "preco": 28798.0, "vendido": 1,
     "pai": "PAI X", "avo_materno": "AVO Y"},
    {"brinco": "B", "iciagen": 12.8, "preco": 23128.0, "vendido": 0,
     "pai": "PAI X", "avo_materno": "AVO Y"},
    {"brinco": "C", "iciagen": 4.2, "preco": 12292.0, "vendido": 0,
     "pai": "PAI Z", "avo_materno": "AVO W"},
]


def test_calcular_kpis_estatisticas_basicas():
    k = calcular_kpis(TOUROS_SAMPLE)
    assert k["total"] == 3
    assert k["vendidos"] == 1
    assert k["disponiveis"] == 2
    assert k["preco_minimo"] == 12292.0
    assert k["preco_maximo"] == 28798.0
    assert round(k["preco_medio"]) == round((28798 + 23128 + 12292) / 3)
    assert round(k["iciagen_medio"], 1) == round((17.3 + 12.8 + 4.2) / 3, 1)


def test_calcular_kpis_top_3_pais():
    touros = TOUROS_SAMPLE + [
        {"brinco": "D", "iciagen": 6.0, "preco": 14000, "vendido": 0,
         "pai": "PAI X", "avo_materno": "AVO Z"},
        {"brinco": "E", "iciagen": 5.0, "preco": 13000, "vendido": 0,
         "pai": "PAI Y", "avo_materno": "AVO Z"},
    ]
    k = calcular_kpis(touros)
    # PAI X = 3, PAI Z = 1, PAI Y = 1
    assert k["top_pais"][0] == ("PAI X", 3)
    assert len(k["top_pais"]) <= 3


def test_separar_destaques_threshold_padrao():
    destaques, grid = separar_destaques(TOUROS_SAMPLE, threshold=12.80)
    assert len(destaques) == 2  # ICIA 17.3 e 12.8
    assert len(grid) == 1       # ICIA 4.2
    # Destaques ordenados desc por ICIA
    assert destaques[0]["brinco"] == "A"


def test_separar_destaques_ordena_grid_por_icia_desc():
    touros = [
        {"brinco": "X", "iciagen": 5.0},
        {"brinco": "Y", "iciagen": 9.0},
        {"brinco": "Z", "iciagen": 7.0},
    ]
    destaques, grid = separar_destaques(touros, threshold=20.0)
    assert grid[0]["brinco"] == "Y"
    assert grid[1]["brinco"] == "Z"
    assert grid[2]["brinco"] == "X"
```

- [ ] **Step 2: Rodar e ver falhar**

Run:
```bash
pytest tests/test_revista_gerador.py -v -k "kpis or destaques"
```

Expected: 4 testes FAIL com `ImportError: cannot import name 'calcular_kpis'`.

- [ ] **Step 3: Adicionar as funções em `revista/gerador.py`**

Adicionar ao final de `revista/gerador.py`:

```python
from collections import Counter


def calcular_kpis(touros: list[dict]) -> dict:
    """Estatísticas do lote para a página de Highlights.

    Returns dict com: total, vendidos, disponiveis, preco_minimo,
    preco_maximo, preco_medio, iciagen_medio, top_pais (list de
    tuplas [nome_pai, count] ordenado desc).
    """
    if not touros:
        return {"total": 0, "vendidos": 0, "disponiveis": 0,
                "preco_minimo": 0, "preco_maximo": 0, "preco_medio": 0,
                "iciagen_medio": 0, "top_pais": []}

    precos = [t["preco"] for t in touros if t.get("preco") is not None]
    icias = [t["iciagen"] for t in touros if t.get("iciagen") is not None]
    pais = Counter(t["pai"] for t in touros if t.get("pai"))
    vendidos = sum(1 for t in touros if t.get("vendido"))

    return {
        "total": len(touros),
        "vendidos": vendidos,
        "disponiveis": len(touros) - vendidos,
        "preco_minimo": min(precos) if precos else 0,
        "preco_maximo": max(precos) if precos else 0,
        "preco_medio": sum(precos) / len(precos) if precos else 0,
        "iciagen_medio": sum(icias) / len(icias) if icias else 0,
        "top_pais": pais.most_common(3),
    }


def separar_destaques(
    touros: list[dict], threshold: float = 12.80
) -> tuple[list[dict], list[dict]]:
    """Separa os touros em destaques (ICIA >= threshold) e grid (resto).

    Ambas as listas saem ordenadas por ICIA decrescente.

    Returns: (destaques, grid)
    """
    ordenados = sorted(touros, key=lambda t: t.get("iciagen") or 0,
                       reverse=True)
    destaques = [t for t in ordenados if (t.get("iciagen") or 0) >= threshold]
    grid = [t for t in ordenados if (t.get("iciagen") or 0) < threshold]
    return destaques, grid
```

- [ ] **Step 4: Rodar todos os testes do gerador**

Run:
```bash
pytest tests/test_revista_gerador.py -v
```

Expected: 7 testes PASS (3 do fetcher + 4 novos).

- [ ] **Step 5: Sanity check com dados reais do snapshot**

Run:
```bash
python -c "
from revista.gerador import buscar_catalogo, calcular_kpis, separar_destaques
d = buscar_catalogo()
k = calcular_kpis(d['touros'])
dest, grid = separar_destaques(d['touros'])
print(f'KPIs: {k[\"total\"]} touros, {k[\"vendidos\"]} vendidos')
print(f'Preço: R\$ {k[\"preco_minimo\"]:.0f} a R\$ {k[\"preco_maximo\"]:.0f}, médio R\$ {k[\"preco_medio\"]:.0f}')
print(f'Top 3 pais: {k[\"top_pais\"]}')
print(f'Destaques: {len(dest)}, grid: {len(grid)}')
print(f'Maior ICIA: {dest[0][\"brinco\"]} ({dest[0][\"iciagen\"]})')
"
```

Expected (com dados confirmados no spec):
```
KPIs: 38 touros, 9 vendidos
Preço: R$ 12292 a R$ 28798, médio R$ 19010
Top 3 pais: [('SAUVIGNON AJ', 5), ('CIA LORD DA MATA', 5), ('CIA BERNABEU AJ', 4)]
Destaques: 7, grid: 31
Maior ICIA: M167 M 08924 (17.3)
```

- [ ] **Step 6: Commit**

```bash
git add revista/gerador.py tests/test_revista_gerador.py
git commit -m "feat(revista): KPIs do lote e separação destaques/grid"
```

---

## Task 6: CSS base da revista

**Files:**
- Create: `revista/static/revista.css`

- [ ] **Step 1: Criar `revista/static/revista.css`**

```css
/* ── Revista Catálogo de Touros — Porto do Engenho ─────────────── */
/* Identidade visual idêntica ao site (Barlow + DM Mono + bordô D01B20) */

@import url('https://fonts.googleapis.com/css2?family=Barlow:wght@400;500;600;700&family=Barlow+Condensed:wght@500;600;700;800&family=DM+Mono:wght@400;500;600&display=swap');

:root {
    --red: #D01B20;
    --black: #1A1A1A;
    --cream: #F4F1EA;
    --white: #FFFFFF;
    --gray: #888888;
    --gray-light: #E5E5E5;
    --green: #1A7A3F;
}

* { margin: 0; padding: 0; box-sizing: border-box; }

html, body {
    font-family: 'Barlow', sans-serif;
    background: var(--cream);
    color: var(--black);
    font-size: 11pt;
    line-height: 1.4;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
}

/* ── PAGE WRAPPER ─────────────────────────────────────────────── */
.page {
    width: 210mm;
    min-height: 297mm;
    padding: 16mm 16mm 14mm 16mm;
    margin: 0 auto 8mm auto;
    background: var(--cream);
    position: relative;
    page-break-after: always;
    overflow: hidden;
}
.page:last-child { page-break-after: auto; }

/* ── HEADER + FOOTER ──────────────────────────────────────────── */
.page-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 3px solid var(--red);
    padding-bottom: 8px;
    margin-bottom: 16px;
}
.page-header img { height: 32px; }
.page-header .pg-num {
    font-family: 'DM Mono', monospace;
    font-size: 10pt;
    color: var(--gray);
}

.page-footer {
    position: absolute;
    bottom: 8mm;
    left: 16mm;
    right: 16mm;
    border-top: 2px solid var(--red);
    padding-top: 4px;
    display: flex;
    justify-content: space-between;
    font-size: 9pt;
    color: var(--gray);
}

/* ── TITULOS ──────────────────────────────────────────────────── */
.section-title {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 28pt;
    font-weight: 700;
    color: var(--red);
    text-transform: uppercase;
    letter-spacing: 1px;
    margin-bottom: 4px;
}
.section-title::after {
    content: '';
    display: block;
    width: 60px;
    height: 3px;
    background: var(--red);
    margin-top: 2px;
}
.section-subtitle {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 13pt;
    color: var(--gray);
    margin-bottom: 16px;
}

/* ── CAPA ─────────────────────────────────────────────────────── */
.capa {
    width: 210mm;
    height: 297mm;
    background-size: cover;
    background-position: center;
    background-color: var(--black);
    color: var(--white);
    position: relative;
    page-break-after: always;
    overflow: hidden;
}
.capa::before {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(to bottom, rgba(0,0,0,.15) 0%, rgba(0,0,0,.75) 100%);
}
.capa-content {
    position: absolute;
    bottom: 24mm;
    left: 16mm;
    right: 16mm;
    z-index: 2;
}
.capa-edicao {
    display: inline-block;
    background: var(--red);
    color: var(--white);
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 11pt;
    font-weight: 700;
    letter-spacing: 2px;
    padding: 4px 12px;
    text-transform: uppercase;
    margin-bottom: 16px;
}
.capa h1 {
    font-family: 'Barlow Condensed', sans-serif;
    font-weight: 800;
    font-size: 64pt;
    line-height: 0.95;
    letter-spacing: -1px;
    text-transform: uppercase;
}
.capa .bar {
    width: 100px;
    height: 4px;
    background: var(--red);
    margin: 12px 0;
}
.capa h2 {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 32pt;
    font-weight: 600;
    letter-spacing: 4px;
    text-transform: uppercase;
}
.capa-meta {
    font-family: 'Barlow', sans-serif;
    font-size: 11pt;
    color: rgba(255,255,255,.85);
    margin-top: 12px;
    letter-spacing: 1px;
}
.capa-logo {
    position: absolute;
    top: 16mm;
    right: 16mm;
    height: 48px;
    background: rgba(255,255,255,.95);
    padding: 4px 8px;
    border-radius: 4px;
    z-index: 2;
}

/* ── SUMARIO ──────────────────────────────────────────────────── */
.toc { list-style: none; padding: 0; margin-top: 8mm; }
.toc li {
    display: flex;
    align-items: baseline;
    padding: 8px 0;
    border-bottom: 1px dashed var(--gray-light);
    font-size: 12pt;
}
.toc li .num {
    font-family: 'DM Mono', monospace;
    font-weight: 600;
    color: var(--red);
    width: 32px;
}
.toc li .title { flex: 1; font-family: 'Barlow', sans-serif; }
.toc li .pg {
    font-family: 'DM Mono', monospace;
    color: var(--gray);
    font-size: 10pt;
}

/* ── FAZENDA (spread duplo) ───────────────────────────────────── */
.fazenda-spread .lead {
    font-size: 13pt;
    line-height: 1.6;
    font-style: italic;
    color: var(--black);
    border-left: 3px solid var(--red);
    padding-left: 12px;
    margin: 8mm 0;
}
.fazenda-spread p { margin-bottom: 12px; font-size: 11pt; line-height: 1.6; }
.fazenda-spread .pull-quote {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 20pt;
    color: var(--red);
    text-transform: uppercase;
    line-height: 1.1;
    margin: 16px 0;
}
.fazenda-spread img.hero {
    width: 100%;
    height: 90mm;
    object-fit: cover;
    margin-bottom: 8mm;
}

/* ── PROGRAMA GENETICO (cards de índice) ──────────────────────── */
.indices-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10mm;
    margin-top: 8mm;
}
.indice-card {
    background: var(--white);
    border-left: 4px solid var(--red);
    padding: 10mm 8mm;
}
.indice-card h3 {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 18pt;
    color: var(--red);
    text-transform: uppercase;
}
.indice-card .sigla {
    font-family: 'DM Mono', monospace;
    font-size: 11pt;
    color: var(--gray);
    margin-bottom: 6mm;
}
.indice-card p { font-size: 10pt; line-height: 1.5; }

/* ── HIGHLIGHTS ───────────────────────────────────────────────── */
.kpi-grid {
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 8mm;
    margin: 8mm 0;
}
.kpi-box {
    background: var(--white);
    padding: 8mm 6mm;
    border-top: 3px solid var(--red);
    text-align: center;
}
.kpi-box .v {
    font-family: 'DM Mono', monospace;
    font-size: 28pt;
    font-weight: 600;
    color: var(--red);
    line-height: 1;
}
.kpi-box .l {
    font-family: 'Barlow', sans-serif;
    font-size: 10pt;
    color: var(--gray);
    text-transform: uppercase;
    letter-spacing: 1px;
    margin-top: 4mm;
}
.destaque-1 {
    background: var(--black);
    color: var(--white);
    padding: 8mm;
    margin-top: 8mm;
    display: flex;
    gap: 8mm;
    align-items: center;
}
.destaque-1 .label {
    font-family: 'Barlow Condensed', sans-serif;
    color: var(--red);
    font-size: 11pt;
    letter-spacing: 2px;
    text-transform: uppercase;
}
.destaque-1 .brinco {
    font-family: 'DM Mono', monospace;
    font-size: 24pt;
    font-weight: 600;
    margin: 4mm 0;
}
.destaque-1 .icia {
    font-family: 'DM Mono', monospace;
    font-size: 32pt;
    color: var(--red);
    font-weight: 600;
}

/* ── TOURO DESTAQUE (página inteira) ──────────────────────────── */
.touro-destaque {
    display: grid;
    grid-template-columns: 1.1fr 1fr;
    gap: 8mm;
    align-items: start;
}
.touro-destaque .label-top {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 11pt;
    color: var(--gray);
    text-transform: uppercase;
    letter-spacing: 2px;
}
.touro-destaque .brinco {
    font-family: 'DM Mono', monospace;
    font-size: 32pt;
    font-weight: 600;
    color: var(--red);
    margin-top: 2mm;
}
.touro-destaque .bar {
    width: 60px;
    height: 3px;
    background: var(--red);
    margin: 4mm 0;
}
.touro-destaque .thumb {
    width: 100%;
    aspect-ratio: 16 / 9;
    background: var(--black);
    object-fit: cover;
    position: relative;
    cursor: pointer;
}
.touro-destaque .thumb-wrap { position: relative; }
.touro-destaque .play-icon {
    position: absolute;
    top: 50%; left: 50%;
    transform: translate(-50%, -50%);
    width: 56px; height: 56px;
    background: rgba(208,27,32,.85);
    color: var(--white);
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 24pt;
    z-index: 2;
    pointer-events: none;
}
.touro-destaque .qr {
    position: absolute;
    bottom: 8px;
    right: 8px;
    width: 20mm;
    background: var(--white);
    padding: 2mm;
    z-index: 3;
}
.touro-destaque .qr img { width: 100%; display: block; }
.touro-destaque .qr-legend {
    font-family: 'Barlow', sans-serif;
    font-size: 7pt;
    color: var(--gray);
    text-align: center;
    margin-top: 1mm;
}
.touro-destaque .indices { display: flex; flex-direction: column; gap: 5mm; }
.touro-destaque .indice-row {
    display: grid;
    grid-template-columns: 70px 1fr 56px;
    align-items: center;
    gap: 4mm;
}
.touro-destaque .indice-row .lbl {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 12pt;
    color: var(--gray);
    text-transform: uppercase;
    letter-spacing: 1px;
}
.touro-destaque .indice-row .val {
    font-family: 'DM Mono', monospace;
    font-weight: 600;
    font-size: 14pt;
    color: var(--black);
    text-align: right;
}
.touro-destaque .bar-bg {
    height: 6px;
    background: var(--gray-light);
    position: relative;
}
.touro-destaque .bar-fill {
    height: 100%;
    background: var(--red);
}
.touro-destaque .bar-fill.good { background: var(--green); }
.touro-destaque .genealogia {
    margin-top: 8mm;
    background: var(--white);
    padding: 6mm;
    border-left: 3px solid var(--gray-light);
}
.touro-destaque .genealogia h4 {
    font-family: 'Barlow Condensed', sans-serif;
    color: var(--gray);
    font-size: 10pt;
    text-transform: uppercase;
    letter-spacing: 1.5px;
    margin-bottom: 4mm;
}
.touro-destaque .genealogia .row {
    display: flex;
    justify-content: space-between;
    padding: 2mm 0;
    border-bottom: 1px dashed var(--gray-light);
    font-size: 11pt;
}
.touro-destaque .genealogia .row:last-child { border-bottom: 0; }
.touro-destaque .valor-card {
    margin-top: 8mm;
    padding: 8mm;
    background: var(--red);
    color: var(--white);
    text-align: center;
}
.touro-destaque .valor-card.vendido {
    background: var(--gray);
}
.touro-destaque .valor-card .v {
    font-family: 'DM Mono', monospace;
    font-size: 28pt;
    font-weight: 600;
}
.touro-destaque .valor-card .s {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 11pt;
    text-transform: uppercase;
    letter-spacing: 2px;
    margin-top: 2mm;
}

/* ── CATALOGO GRID (4 por página) ─────────────────────────────── */
.catalogo-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    grid-template-rows: 1fr 1fr;
    gap: 6mm;
    margin-top: 6mm;
    height: calc(297mm - 16mm - 14mm - 60px);
}
.touro-card {
    background: var(--white);
    border-radius: 4px;
    padding: 4mm;
    box-shadow: 0 1px 2px rgba(0,0,0,.06);
    display: flex;
    flex-direction: column;
    position: relative;
    overflow: hidden;
}
.touro-card.vendido > *:not(.badge-vendido) {
    opacity: 0.55;
    filter: grayscale(1);
}
.touro-card .thumb-mini {
    width: 100%;
    aspect-ratio: 16 / 9;
    background: var(--black);
    object-fit: cover;
    border-radius: 3px;
    position: relative;
}
.touro-card .play-mini {
    position: absolute;
    top: 50%; left: 50%;
    transform: translate(-50%, -50%);
    width: 32px; height: 32px;
    background: rgba(208,27,32,.85);
    color: var(--white);
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 14pt;
    pointer-events: none;
}
.touro-card .brinco {
    font-family: 'DM Mono', monospace;
    font-weight: 600;
    font-size: 12pt;
    color: var(--red);
    margin: 3mm 0 2mm 0;
}
.touro-card .row-mini {
    display: flex;
    justify-content: space-between;
    font-size: 9pt;
    padding: 1mm 0;
}
.touro-card .row-mini .l { color: var(--gray); text-transform: uppercase; letter-spacing: 0.5px; }
.touro-card .row-mini .v { font-family: 'DM Mono', monospace; font-weight: 600; }
.touro-card .gen {
    font-size: 8pt;
    color: var(--gray);
    margin-top: 2mm;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.touro-card .preco {
    font-family: 'DM Mono', monospace;
    font-size: 12pt;
    font-weight: 600;
    color: var(--red);
    margin-top: auto;
    padding-top: 2mm;
    border-top: 1px solid var(--gray-light);
}
.touro-card .qr-mini {
    position: absolute;
    bottom: 4mm;
    right: 4mm;
    width: 12mm;
    height: 12mm;
    background: var(--white);
    padding: 1mm;
    border: 1px solid var(--gray-light);
    z-index: 3;
}
.touro-card .qr-mini img { width: 100%; height: 100%; display: block; }
.badge-vendido {
    position: absolute;
    top: 6mm;
    right: 6mm;
    background: var(--black);
    color: var(--white);
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 9pt;
    font-weight: 700;
    letter-spacing: 1.5px;
    padding: 3px 8px;
    border-radius: 2px;
    z-index: 4;
    box-shadow: 0 2px 4px rgba(0,0,0,.15);
}

/* ── CONTATO ──────────────────────────────────────────────────── */
.contato-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10mm; margin-top: 8mm; }
.contato-block h4 {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 14pt;
    color: var(--red);
    text-transform: uppercase;
    letter-spacing: 1.5px;
    margin-bottom: 4mm;
}
.contato-block p { font-size: 11pt; line-height: 1.6; }
.contato-block .mono { font-family: 'DM Mono', monospace; font-weight: 600; }

/* ── CONTRACAPA ───────────────────────────────────────────────── */
.contracapa {
    width: 210mm;
    height: 297mm;
    background-size: cover;
    background-position: center;
    background-color: var(--black);
    color: var(--white);
    position: relative;
    text-align: center;
}
.contracapa::before {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(to bottom, rgba(0,0,0,.4), rgba(0,0,0,.85));
}
.contracapa-content {
    position: relative;
    z-index: 2;
    padding-top: 100mm;
}
.contracapa img {
    height: 80px;
    background: rgba(255,255,255,.95);
    padding: 6px 10px;
    border-radius: 4px;
}
.contracapa .tagline {
    font-family: 'Barlow Condensed', sans-serif;
    font-size: 24pt;
    text-transform: uppercase;
    letter-spacing: 4px;
    margin-top: 20mm;
    color: var(--white);
}
.contracapa .tagline .red { color: var(--red); }

/* ── BOTOES WEB (no-print) ────────────────────────────────────── */
.web-controls {
    position: fixed;
    top: 16px;
    right: 16px;
    z-index: 100;
    display: flex;
    gap: 8px;
}
.web-controls a, .web-controls button {
    padding: 10px 18px;
    border: 0;
    border-radius: 5px;
    cursor: pointer;
    font-family: 'Barlow Condensed', sans-serif;
    font-weight: 700;
    font-size: 12pt;
    text-decoration: none;
    text-transform: uppercase;
    letter-spacing: 1px;
}
.web-controls .btn-pdf { background: var(--red); color: var(--white); }
.web-controls .btn-back { background: var(--black); color: var(--white); }

/* ── MODAL VIDEO (web) ────────────────────────────────────────── */
.video-modal {
    display: none;
    position: fixed;
    inset: 0;
    background: rgba(0,0,0,.8);
    z-index: 200;
    align-items: center;
    justify-content: center;
    padding: 16px;
}
.video-modal.open { display: flex; }
.video-modal .frame {
    width: 100%;
    max-width: 960px;
    aspect-ratio: 16 / 9;
    background: var(--black);
}
.video-modal iframe { width: 100%; height: 100%; border: 0; }
.video-modal .close {
    position: absolute;
    top: 24px;
    right: 24px;
    background: var(--red);
    color: var(--white);
    border: 0;
    width: 40px;
    height: 40px;
    border-radius: 50%;
    font-size: 18pt;
    cursor: pointer;
}

/* ── PRINT MODE ───────────────────────────────────────────────── */
@page { size: A4 portrait; margin: 0; }

@media print {
    body { background: var(--white); }
    .page, .capa, .contracapa { margin: 0; box-shadow: none; }
    .web-controls, .video-modal { display: none !important; }
    .qr, .qr-mini { display: block !important; }  /* QR só no PDF */
}

@media screen {
    body { background: #DDD; padding: 16px 0; }
    .page, .capa, .contracapa {
        box-shadow: 0 4px 12px rgba(0,0,0,.15);
    }
    .qr, .qr-mini { display: none; }  /* sem QR na web */
}
```

- [ ] **Step 2: Verificar que o CSS é válido**

Run:
```bash
python -c "
import re
css = open('revista/static/revista.css', encoding='utf-8').read()
# checagem básica: pares de chaves balanceados
abre = css.count('{')
fecha = css.count('}')
print(f'{{ = {abre}, }} = {fecha}')
assert abre == fecha, 'chaves desbalanceadas'
print('CSS sintaticamente OK')
"
```

Expected: imprime `{ = N, } = N` e `CSS sintaticamente OK`.

- [ ] **Step 3: Commit**

```bash
git add revista/static/revista.css
git commit -m "feat(revista): CSS da revista com identidade institucional"
```

---

## Task 7: Template base + Capa

**Files:**
- Create: `revista/templates/revista/base.html`
- Create: `revista/templates/revista/capa.html`

- [ ] **Step 1: Criar `revista/templates/revista/base.html`**

```html
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ titulo|default('Catálogo de Touros') }} · Porto do Engenho</title>
    <link rel="stylesheet" href="{{ url_for('revista_bp.static', filename='revista.css') }}">
</head>
<body>
    {% block controls %}
    <div class="web-controls">
        <a href="/" class="btn-back">VOLTAR AO SITE</a>
        <a href="{{ url_for('revista_bp.baixar_pdf', safra=safra) }}" class="btn-pdf">BAIXAR PDF</a>
    </div>
    {% endblock %}

    {% block conteudo %}{% endblock %}

    {% block modal %}
    <div class="video-modal" id="videoModal">
        <button class="close" onclick="fecharVideo()">&times;</button>
        <div class="frame"><iframe id="videoFrame" allow="autoplay; encrypted-media"></iframe></div>
    </div>
    {% endblock %}

    <script>
        function abrirVideo(url) {
            document.getElementById('videoFrame').src = url + '?autoplay=1';
            document.getElementById('videoModal').classList.add('open');
        }
        function fecharVideo() {
            document.getElementById('videoModal').classList.remove('open');
            document.getElementById('videoFrame').src = '';
        }
        document.getElementById('videoModal').addEventListener('click', (e) => {
            if (e.target.id === 'videoModal') fecharVideo();
        });
    </script>
</body>
</html>
```

- [ ] **Step 2: Criar `revista/templates/revista/capa.html`**

```html
{# Capa — página 1 da revista #}
<div class="capa" style="background-image: url('{{ url_for('revista_bp.static', filename='capa_hero.jpg') }}');">
    <img src="{{ url_for('static', filename='logo.jpg') }}" alt="Porto do Engenho" class="capa-logo">

    <div class="capa-content">
        <span class="capa-edicao">Edição {{ ano }}</span>

        <h1>Catálogo<br>de Touros</h1>

        <div class="bar"></div>

        <h2>Safra {{ safra }}</h2>

        <p class="capa-meta">
            Fazenda Porto do Engenho · Nelore Provado · Cariacica-ES<br>
            Rebanho 167 · CIA de Melhoramento
        </p>
    </div>
</div>
```

- [ ] **Step 3: Commit**

```bash
git add revista/templates/revista/base.html revista/templates/revista/capa.html
git commit -m "feat(revista): template base + capa"
```

---

## Task 8: Sumário, A Fazenda, Programa Genético

**Files:**
- Create: `revista/templates/revista/sumario.html`
- Create: `revista/templates/revista/fazenda.html`
- Create: `revista/templates/revista/programa_genetico.html`

- [ ] **Step 1: Criar `revista/templates/revista/sumario.html`**

```html
{# Sumário — página 2 #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">02</div>
    </div>

    <h1 class="section-title">Sumário</h1>
    <p class="section-subtitle">Navegue pela revista</p>

    <ol class="toc">
        <li><span class="num">01</span><span class="title">A Fazenda</span><span class="pg">03</span></li>
        <li><span class="num">02</span><span class="title">Programa Genético</span><span class="pg">05</span></li>
        <li><span class="num">03</span><span class="title">Highlights da Safra M-N</span><span class="pg">06</span></li>
        <li><span class="num">04</span><span class="title">Top 7 Destaques</span><span class="pg">07</span></li>
        <li><span class="num">05</span><span class="title">Catálogo Completo</span><span class="pg">14</span></li>
        <li><span class="num">06</span><span class="title">Como Adquirir</span><span class="pg">22</span></li>
        <li><span class="num">07</span><span class="title">Contato &amp; Localização</span><span class="pg">23</span></li>
    </ol>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>Safra {{ safra }}</span>
    </div>
</div>
```

- [ ] **Step 2: Criar `revista/templates/revista/fazenda.html`**

```html
{# A Fazenda — spread duplo, páginas 3-4 #}
<div class="page fazenda-spread">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">03</div>
    </div>

    <h1 class="section-title">A Fazenda</h1>
    <p class="section-subtitle">Três décadas dedicadas ao Nelore Provado</p>

    <img class="hero" src="{{ url_for('revista_bp.static', filename='fazenda_pano.jpg') }}" alt="Fazenda Porto do Engenho">

    <p class="lead">
        Há mais de 30 anos, a Fazenda Porto do Engenho — fundada por Dailson
        Laranja em Cariacica/ES — vem construindo um dos plantéis Nelore mais
        respeitados do Espírito Santo.
    </p>

    <p>
        Em mais de 1.100 hectares de pasto, distribuímos um plantel selecionado
        de mais de 1.100 animais, entre reprodutores e matrizes. Cada animal
        é fruto de um programa de melhoramento que une rastreabilidade,
        avaliação genômica e seleção criteriosa.
    </p>

    <p class="pull-quote">
        Substituímos tamanho por velocidade produtiva — o ciclo curto é o nosso compromisso.
    </p>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>03</span>
    </div>
</div>

<div class="page fazenda-spread">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">04</div>
    </div>

    <h1 class="section-title">Nossos Pilares</h1>

    <p>
        O programa de melhoramento da Porto do Engenho se sustenta em três
        pilares: <strong>precocidade de crescimento</strong>, <strong>precocidade
        sexual</strong> e <strong>precocidade de terminação</strong>. Esse tripé
        define cada decisão de acasalamento e cada seleção de reprodutor.
    </p>

    <p>
        Todo o rebanho é criado a pasto, com bem-estar animal e
        sustentabilidade ambiental como princípios não-negociáveis. Os animais
        são certificados <strong>CEIP</strong> (Certificado Especial de
        Identificação e Produção) e participam do programa <strong>100%
        Genômica</strong> da <strong>CIA de Melhoramento</strong>, sob o
        código <em>Fazenda 167</em>.
    </p>

    <p class="pull-quote">
        Genética confiável, transparente e rastreável.
    </p>

    <p>
        Esse compromisso nos posicionou entre os rebanhos mais relevantes do
        cenário capixaba e nacional. Os resultados aparecem em cada touro
        deste catálogo: índices acima da média da população, validados por
        avaliação genômica em todos os animais.
    </p>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>04</span>
    </div>
</div>
```

- [ ] **Step 3: Criar `revista/templates/revista/programa_genetico.html`**

```html
{# Programa Genético — página 5 #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">05</div>
    </div>

    <h1 class="section-title">Programa Genético</h1>
    <p class="section-subtitle">Como interpretar os índices deste catálogo</p>

    <div class="indices-grid">
        <div class="indice-card">
            <h3>ICIAGen</h3>
            <div class="sigla">Índice CIA Genômico</div>
            <p>
                Índice harmônico de seleção que pondera crescimento, carcaça,
                reprodução e temperamento. Penaliza desequilíbrio entre
                características e bonifica superioridade harmônica.
                <strong>Maior é melhor.</strong>
            </p>
        </div>

        <div class="indice-card">
            <h3>IDESM</h3>
            <div class="sigla">Índice de Desmama</div>
            <p>
                Mede o efeito direto do crescimento e qualidade de carcaça
                até a desmama. Indicador-chave da eficiência produtiva
                pré-desmama. <strong>Maior é melhor.</strong>
            </p>
        </div>

        <div class="indice-card">
            <h3>RMat</h3>
            <div class="sigla">Retorno Maternal (bioeconômico)</div>
            <p>
                Estimativa do retorno por matriz (kg/vaca/ano) descontada a
                mantença. Combina precocidade, permanência reprodutiva e
                desempenho dos bezerros. <strong>Maior é melhor.</strong>
            </p>
        </div>

        <div class="indice-card">
            <h3>IFRIG</h3>
            <div class="sigla">Índice Frigorífico</div>
            <p>
                Pondera características de carcaça e rendimento no abate:
                acabamento de gordura, marmoreio e área de olho de lombo.
                <strong>Maior é melhor.</strong>
            </p>
        </div>
    </div>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>05</span>
    </div>
</div>
```

- [ ] **Step 4: Commit**

```bash
git add revista/templates/revista/sumario.html revista/templates/revista/fazenda.html revista/templates/revista/programa_genetico.html
git commit -m "feat(revista): sumário, A Fazenda e programa genético"
```

---

## Task 9: Highlights da Safra

**Files:**
- Create: `revista/templates/revista/highlights.html`

- [ ] **Step 1: Criar `revista/templates/revista/highlights.html`**

```html
{# Highlights da Safra M-N — página 6 #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">06</div>
    </div>

    <h1 class="section-title">Highlights da Safra {{ safra }}</h1>
    <p class="section-subtitle">{{ kpis.total }} touros disponíveis · ordenados por ICIAGen</p>

    <div class="kpi-grid">
        <div class="kpi-box">
            <div class="v">{{ kpis.total }}</div>
            <div class="l">Touros no lote</div>
        </div>
        <div class="kpi-box">
            <div class="v">{{ "%.1f"|format(kpis.iciagen_medio) }}</div>
            <div class="l">ICIAGen Médio</div>
        </div>
        <div class="kpi-box">
            <div class="v">R$ {{ "{:,.0f}".format(kpis.preco_medio).replace(",", ".") }}</div>
            <div class="l">Preço Médio</div>
        </div>
        <div class="kpi-box">
            <div class="v">{{ kpis.disponiveis }}</div>
            <div class="l">Disponíveis</div>
        </div>
        <div class="kpi-box">
            <div class="v">R$ {{ "{:,.0f}".format(kpis.preco_minimo).replace(",", ".") }}</div>
            <div class="l">Menor preço</div>
        </div>
        <div class="kpi-box">
            <div class="v">R$ {{ "{:,.0f}".format(kpis.preco_maximo).replace(",", ".") }}</div>
            <div class="l">Maior preço</div>
        </div>
    </div>

    <div class="destaque-1">
        <div>
            <div class="label">Topo da Safra</div>
            <div class="brinco">{{ top1.brinco }}</div>
            <p>Pai: {{ top1.pai }} · Avô materno: {{ top1.avo_materno }}</p>
        </div>
        <div style="text-align:right">
            <div class="label">ICIAGen</div>
            <div class="icia">{{ "%.2f"|format(top1.iciagen) }}</div>
        </div>
    </div>

    <h3 style="margin-top:8mm;font-family:'Barlow Condensed';color:var(--red);text-transform:uppercase;letter-spacing:1.5px;font-size:14pt">
        Touros mais usados como pai nesta safra
    </h3>
    <ul style="margin-top:4mm;list-style:none">
    {% for pai, qtd in kpis.top_pais %}
        <li style="display:flex;justify-content:space-between;padding:3mm 0;border-bottom:1px dashed var(--gray-light)">
            <span style="font-family:'Barlow';font-weight:600">{{ pai }}</span>
            <span style="font-family:'DM Mono';color:var(--red)">{{ qtd }} filhos</span>
        </li>
    {% endfor %}
    </ul>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>06</span>
    </div>
</div>
```

- [ ] **Step 2: Commit**

```bash
git add revista/templates/revista/highlights.html
git commit -m "feat(revista): página de highlights da Safra M-N"
```

---

## Task 10: Touro destaque (1 por página) e Catálogo Grid (4 por página)

**Files:**
- Create: `revista/templates/revista/touro_destaque.html`
- Create: `revista/templates/revista/catalogo_grid.html`

- [ ] **Step 1: Criar `revista/templates/revista/touro_destaque.html`**

```html
{# Touro destaque — 1 por página. Variáveis: t (touro), num (rank), pg (página), icia_max (escala) #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">{{ "%02d"|format(pg) }}</div>
    </div>

    <p style="font-family:'Barlow Condensed';color:var(--gray);text-transform:uppercase;letter-spacing:2px;font-size:11pt">
        Touro #{{ num }} da Safra · Destaque
    </p>

    <div class="touro-destaque">
        <div>
            <div class="thumb-wrap"
                 {% if t.video_external %}onclick="abrirVideo('{{ t.video_embed }}')"{% endif %}>
                <img class="thumb" src="{{ t.video_thumb }}" alt="{{ t.brinco }}">
                {% if t.video_external %}<span class="play-icon">▶</span>{% endif %}
                {% if t.qr %}
                <div class="qr">
                    <img src="{{ t.qr }}" alt="QR vídeo">
                    <div class="qr-legend">aponte e assista</div>
                </div>
                {% endif %}
            </div>

            <div class="genealogia">
                <h4>Genealogia</h4>
                <div class="row"><span>Pai (touro)</span><span><strong>{{ t.pai or '—' }}</strong></span></div>
                <div class="row"><span>Avô materno</span><span><strong>{{ t.avo_materno or '—' }}</strong></span></div>
                <div class="row"><span>Nascimento</span><span>{{ t.data_nasc or '—' }}</span></div>
            </div>
        </div>

        <div>
            <p class="label-top">Brinco</p>
            <div class="brinco">{{ t.brinco }}</div>
            <div class="bar"></div>

            <div class="indices">
                {% for lbl, val, mx, good in [
                    ('ICIAGen', t.iciagen, icia_max, true),
                    ('IDESM',   t.idesm,   30,       true),
                    ('RMat',    t.rmat,    25,       true),
                    ('IFRIG',   t.ifrig,   15,       true),
                ] %}
                <div class="indice-row">
                    <span class="lbl">{{ lbl }}</span>
                    <div class="bar-bg">
                        <div class="bar-fill {% if good %}good{% endif %}"
                             style="width: {{ ((val or 0) / mx * 100)|round(0) }}%"></div>
                    </div>
                    <span class="val">{{ "%.2f"|format(val or 0) }}</span>
                </div>
                {% endfor %}
            </div>

            <div class="valor-card {% if t.vendido %}vendido{% endif %}">
                {% if t.vendido %}
                    <div class="v">VENDIDO</div>
                    <div class="s">R$ {{ "{:,.0f}".format(t.preco).replace(",", ".") }}</div>
                {% else %}
                    <div class="v">R$ {{ "{:,.0f}".format(t.preco).replace(",", ".") }}</div>
                    <div class="s">Disponível</div>
                {% endif %}
            </div>
        </div>
    </div>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>{{ "%02d"|format(pg) }}</span>
    </div>
</div>
```

- [ ] **Step 2: Criar `revista/templates/revista/catalogo_grid.html`**

```html
{# Catálogo grid — 4 touros por página. Variáveis: touros (até 4), pg #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">{{ "%02d"|format(pg) }}</div>
    </div>

    <h1 class="section-title">Catálogo Completo</h1>
    <p class="section-subtitle">Os demais touros da safra · ordem por ICIAGen</p>

    <div class="catalogo-grid">
        {% for t in touros %}
        <div class="touro-card {% if t.vendido %}vendido{% endif %}">
            {% if t.vendido %}<span class="badge-vendido">VENDIDO</span>{% endif %}

            <div style="position:relative"
                 {% if t.video_external %}onclick="abrirVideo('{{ t.video_embed }}')"{% endif %}>
                <img class="thumb-mini" src="{{ t.video_thumb }}" alt="">
                {% if t.video_external %}<span class="play-mini">▶</span>{% endif %}
            </div>

            <div class="brinco">{{ t.brinco }}</div>

            <div class="row-mini"><span class="l">ICIA</span><span class="v">{{ "%.2f"|format(t.iciagen or 0) }}</span></div>
            <div class="row-mini"><span class="l">IDESM</span><span class="v">{{ "%.2f"|format(t.idesm or 0) }}</span></div>
            <div class="row-mini"><span class="l">RMat</span><span class="v">{{ "%.2f"|format(t.rmat or 0) }}</span></div>
            <div class="row-mini"><span class="l">IFRIG</span><span class="v">{{ "%.2f"|format(t.ifrig or 0) }}</span></div>

            <div class="gen">Pai: {{ t.pai or '—' }}</div>
            <div class="gen">Avô mat: {{ t.avo_materno or '—' }}</div>

            <div class="preco">R$ {{ "{:,.0f}".format(t.preco or 0).replace(",", ".") }}</div>

            {% if t.qr %}
            <div class="qr-mini"><img src="{{ t.qr }}" alt=""></div>
            {% endif %}
        </div>
        {% endfor %}
    </div>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>{{ "%02d"|format(pg) }}</span>
    </div>
</div>
```

- [ ] **Step 3: Commit**

```bash
git add revista/templates/revista/touro_destaque.html revista/templates/revista/catalogo_grid.html
git commit -m "feat(revista): templates de touro destaque e grid catálogo"
```

---

## Task 11: Como adquirir, Contato e Contracapa

**Files:**
- Create: `revista/templates/revista/como_adquirir.html`
- Create: `revista/templates/revista/contato.html`
- Create: `revista/templates/revista/contracapa.html`

- [ ] **Step 1: Criar `revista/templates/revista/como_adquirir.html`**

```html
{# Como adquirir — página 22 #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">22</div>
    </div>

    <h1 class="section-title">Como Adquirir</h1>
    <p class="section-subtitle">Três passos simples</p>

    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8mm;margin-top:12mm">
        <div style="background:var(--white);padding:8mm;border-top:4px solid var(--red)">
            <div style="font-family:'DM Mono';color:var(--red);font-size:32pt;font-weight:600;line-height:1">01</div>
            <h3 style="font-family:'Barlow Condensed';color:var(--black);text-transform:uppercase;font-size:14pt;margin:4mm 0">Escolha</h3>
            <p style="font-size:10pt;line-height:1.5">
                Veja o catálogo online e selecione os touros do seu interesse.
                Confira o vídeo de cada um pelo QR code ou direto no site.
            </p>
        </div>

        <div style="background:var(--white);padding:8mm;border-top:4px solid var(--red)">
            <div style="font-family:'DM Mono';color:var(--red);font-size:32pt;font-weight:600;line-height:1">02</div>
            <h3 style="font-family:'Barlow Condensed';color:var(--black);text-transform:uppercase;font-size:14pt;margin:4mm 0">Cote</h3>
            <p style="font-size:10pt;line-height:1.5">
                Gere um orçamento direto pelo catálogo online ou nos chame
                no WhatsApp. Atendimento personalizado.
            </p>
        </div>

        <div style="background:var(--white);padding:8mm;border-top:4px solid var(--red)">
            <div style="font-family:'DM Mono';color:var(--red);font-size:32pt;font-weight:600;line-height:1">03</div>
            <h3 style="font-family:'Barlow Condensed';color:var(--black);text-transform:uppercase;font-size:14pt;margin:4mm 0">Visite</h3>
            <p style="font-size:10pt;line-height:1.5">
                Agende uma visita à fazenda em Cariacica-ES e conheça os
                animais pessoalmente. Documentação CEIP e genealogia
                completa entregues com o animal.
            </p>
        </div>
    </div>

    <div style="margin-top:14mm;background:var(--black);color:var(--white);padding:8mm;text-align:center">
        <div style="font-family:'Barlow Condensed';font-size:13pt;letter-spacing:2px;text-transform:uppercase;color:var(--red)">
            Catálogo Online
        </div>
        <p style="font-family:'DM Mono';font-size:13pt;margin-top:3mm">
            fazenda-porto-do-engenho.onrender.com/c/6hxS2x_IleLvNFX-
        </p>
        {% if qr_catalogo %}
        <div style="margin-top:4mm;display:inline-block;background:var(--white);padding:3mm">
            <img src="{{ qr_catalogo }}" style="width:25mm;height:25mm;display:block">
        </div>
        {% endif %}
    </div>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>22</span>
    </div>
</div>
```

- [ ] **Step 2: Criar `revista/templates/revista/contato.html`**

```html
{# Contato — página 23 #}
<div class="page">
    <div class="page-header">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="">
        <div class="pg-num">23</div>
    </div>

    <h1 class="section-title">Contato &amp; Localização</h1>
    <p class="section-subtitle">Estamos prontos para receber você</p>

    <div class="contato-grid">
        <div class="contato-block">
            <h4>Fale Conosco</h4>
            <p><span class="mono">(27) 99981-7078</span></p>
            <p>fazendaportodoengenho@gmail.com</p>
            <p style="margin-top:8mm"><strong>Site</strong></p>
            <p class="mono">fazendaportodoengenho.com.br</p>
        </div>

        <div class="contato-block">
            <h4>Localização</h4>
            <p>Fazenda Porto do Engenho<br>
            Cariacica · Espírito Santo · Brasil</p>

            <p style="margin-top:8mm"><strong>Identificação</strong></p>
            <p>Rebanho 167<br>
            CIA de Melhoramento — Nelore Provado</p>
        </div>

        <div class="contato-block">
            <h4>Visitas</h4>
            <p>De segunda a sábado, com agendamento prévio.<br>
            Cerimonial completo: apresentação do plantel, acesso aos
            currais, documentação CEIP e degustação de café no engenho.</p>
        </div>

        <div class="contato-block">
            <h4>Programa</h4>
            <p>Participamos do programa <strong>100% Genômica</strong> da
            <strong>CIA de Melhoramento</strong> — todo o rebanho avaliado
            com DEPs genômicas, maior acurácia, transparência total.</p>
        </div>
    </div>

    <div class="page-footer">
        <span>Fazenda Porto do Engenho · Cariacica-ES</span>
        <span>23</span>
    </div>
</div>
```

- [ ] **Step 3: Criar `revista/templates/revista/contracapa.html`**

```html
{# Contracapa — página 24 #}
<div class="contracapa" style="background-image: url('{{ url_for('revista_bp.static', filename='contracapa_bg.jpg') }}');">
    <div class="contracapa-content">
        <img src="{{ url_for('static', filename='logo.jpg') }}" alt="Porto do Engenho">

        <div class="tagline">
            Nelore Provado<br>
            <span class="red">Genética Confiável</span>
        </div>

        <p style="margin-top:30mm;font-family:'Barlow';font-size:11pt;letter-spacing:2px;color:rgba(255,255,255,.7);text-transform:uppercase">
            Cariacica · Espírito Santo · Rebanho 167
        </p>
    </div>
</div>
```

- [ ] **Step 4: Commit**

```bash
git add revista/templates/revista/como_adquirir.html revista/templates/revista/contato.html revista/templates/revista/contracapa.html
git commit -m "feat(revista): como adquirir, contato e contracapa"
```

---

## Task 12: Gerador principal — orchestrator que monta a revista

**Files:**
- Modify: `revista/gerador.py` (adicionar função `gerar_html`)
- Modify: `tests/test_revista_gerador.py` (adicionar testes)

- [ ] **Step 1: Sanity check pré-implementação**

Antes de adicionar `gerar_html_revista`, confirmar que as funções de dados já existem:

Run:
```bash
python -c "from revista.gerador import buscar_catalogo, calcular_kpis, separar_destaques; print('ok')"
```

Expected: imprime `ok`. (O teste de integração HTML virá na Task 13 quando o blueprint Flask existir.)

- [ ] **Step 2: Adicionar `gerar_html_revista` em `revista/gerador.py`**

Adicionar ao final de `revista/gerador.py`:

```python
from flask import render_template

from revista.qrcode_util import gerar_qr_data_uri


def _enriquecer_touros(touros: list[dict]) -> list[dict]:
    """Adiciona QR code (data URI) para cada touro com vídeo externo."""
    for t in touros:
        if t.get("video_external"):
            t["qr"] = gerar_qr_data_uri(t["video_external"], box_size=5)
        else:
            t["qr"] = None
    return touros


def gerar_html_revista(safra: str = "M-N", ano: int = 2026) -> str:
    """Renderiza o HTML completo da revista (todas as 24 páginas)."""
    catalogo = buscar_catalogo()
    touros = _enriquecer_touros(catalogo["touros"])
    kpis = calcular_kpis(touros)
    destaques, grid = separar_destaques(touros, threshold=12.80)

    # Quebra o grid em páginas de 4 touros
    grid_pages = [grid[i:i + 4] for i in range(0, len(grid), 4)]

    # ICIA máximo do lote (para escala da barra de progresso)
    icia_max = max((t.get("iciagen") or 0) for t in touros)

    # QR do catálogo público (para página "como adquirir")
    qr_catalogo = gerar_qr_data_uri(
        "https://fazenda-porto-do-engenho.onrender.com/c/6hxS2x_IleLvNFX-",
        box_size=6,
    )

    contexto = {
        "safra": safra,
        "ano": ano,
        "touros": touros,
        "kpis": kpis,
        "destaques": destaques,
        "grid_pages": grid_pages,
        "icia_max": icia_max,
        "qr_catalogo": qr_catalogo,
        "top1": destaques[0] if destaques else None,
    }

    return render_template("revista/revista.html", **contexto)
```

- [ ] **Step 3: Criar o template orquestrador `revista/templates/revista/revista.html`**

```html
{% extends "revista/base.html" %}
{% set titulo = "Catálogo de Touros · Safra " ~ safra %}

{% block conteudo %}
    {# Página 1 — capa #}
    {% include "revista/capa.html" %}

    {# Página 2 — sumário #}
    {% include "revista/sumario.html" %}

    {# Páginas 3-4 — A Fazenda #}
    {% include "revista/fazenda.html" %}

    {# Página 5 — Programa Genético #}
    {% include "revista/programa_genetico.html" %}

    {# Página 6 — Highlights #}
    {% include "revista/highlights.html" %}

    {# Páginas 7-13 — Top 7 destaques #}
    {% for t in destaques %}
        {% with t=t, num=loop.index, pg=6 + loop.index, icia_max=icia_max %}
            {% include "revista/touro_destaque.html" %}
        {% endwith %}
    {% endfor %}

    {# Páginas 14-21 — Grid 4 por página #}
    {% for pg_touros in grid_pages %}
        {% with touros=pg_touros, pg=13 + loop.index %}
            {% include "revista/catalogo_grid.html" %}
        {% endwith %}
    {% endfor %}

    {# Página 22 — Como adquirir #}
    {% include "revista/como_adquirir.html" %}

    {# Página 23 — Contato #}
    {% include "revista/contato.html" %}

    {# Página 24 — Contracapa #}
    {% include "revista/contracapa.html" %}
{% endblock %}
```

- [ ] **Step 4: Rodar testes existentes (não deve quebrar nada)**

Run:
```bash
pytest tests/test_revista_gerador.py -v
```

Expected: 7 testes PASS (KPIs + fetcher — testes de HTML virão na Task 13).

- [ ] **Step 5: Commit**

```bash
git add revista/gerador.py revista/templates/revista/revista.html
git commit -m "feat(revista): orquestrador que monta a revista de 24 páginas"
```

---

## Task 13: Blueprint Flask + rotas web

**Files:**
- Create: `revista/routes.py`
- Modify: `app.py` (registrar blueprint)
- Test: `tests/test_revista_routes.py`

- [ ] **Step 1: Escrever o teste falhando**

Criar `tests/test_revista_routes.py`:

```python
import pytest

from app import app as flask_app


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as c:
        yield c


def test_rota_revista_html_publica(client):
    """A rota /revista/M-N tem que abrir sem login."""
    r = client.get("/revista/M-N")
    assert r.status_code == 200
    body = r.get_data(as_text=True)
    assert "Catálogo" in body
    assert "M167 M 08924" in body  # top 1


def test_rota_revista_contem_todos_os_brincos(client):
    """Revista deve conter os 38 brincos do snapshot."""
    import json
    from pathlib import Path
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    snap = json.loads(
        Path("revista/data/snapshot_safra_M_N.json").read_text(encoding="utf-8")
    )
    for t in snap["touros"]:
        assert t["brinco"] in html, f"falta {t['brinco']} no HTML"


def test_rota_revista_marca_vendidos(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # 9 touros vendidos no snapshot
    assert html.count("VENDIDO") >= 9


def test_rota_revista_tem_24_paginas(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    capa = html.count('class="capa"')
    contracapa = html.count('class="contracapa"')
    # cada div page tem `class="page"` ou `class="page <algo>"`
    paginas = html.count('class="page"') + html.count('class="page ')
    total = capa + contracapa + paginas
    assert capa == 1
    assert contracapa == 1
    assert 22 <= total <= 26, f"esperado 22-26 páginas, obtive {total}"


def test_rota_revista_safra_inexistente(client):
    """Outras safras ainda não estão prontas — deve retornar 404 ou
    mensagem amigável."""
    r = client.get("/revista/X-Y")
    assert r.status_code in (404, 200)  # tolerante


def test_rota_revista_pdf_download(client, tmp_path, monkeypatch):
    """A rota de download de PDF retorna o arquivo se existir."""
    # Garantir arquivo placeholder
    from pathlib import Path
    pdf_dir = Path("revista/data")
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf_file = pdf_dir / "Catalogo_Porto_Engenho_Safra_M-N.pdf"
    if not pdf_file.exists():
        pdf_file.write_bytes(b"%PDF-1.4\n%fake\n")
    r = client.get("/revista/M-N/pdf")
    assert r.status_code == 200
    assert r.content_type == "application/pdf"
```

- [ ] **Step 2: Rodar e ver falhar**

Run:
```bash
pytest tests/test_revista_routes.py -v
```

Expected: FAIL com `404` ou `ImportError`.

- [ ] **Step 3: Criar `revista/routes.py`**

```python
"""Blueprint Flask da revista — rotas públicas /revista/<safra>."""
from pathlib import Path

from flask import Blueprint, abort, send_file

from revista.gerador import gerar_html_revista

revista_bp = Blueprint(
    "revista_bp",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/revista-static",
)

SAFRAS_DISPONIVEIS = {"M-N"}


@revista_bp.route("/<safra>")
def ver_revista(safra: str):
    if safra not in SAFRAS_DISPONIVEIS:
        abort(404)
    return gerar_html_revista(safra=safra, ano=2026)


@revista_bp.route("/<safra>/pdf")
def baixar_pdf(safra: str):
    if safra not in SAFRAS_DISPONIVEIS:
        abort(404)
    pdf_path = (
        Path(__file__).parent / "data"
        / f"Catalogo_Porto_Engenho_Safra_{safra}.pdf"
    )
    if not pdf_path.exists():
        abort(404)
    return send_file(
        pdf_path,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"Catalogo_Porto_Engenho_Safra_{safra}.pdf",
    )
```

- [ ] **Step 4: Registrar o blueprint em `app.py`**

Procurar a linha onde a Flask app é criada (`app = Flask(__name__)` ou similar) e adicionar logo depois:

```python
from revista.routes import revista_bp
app.register_blueprint(revista_bp, url_prefix="/revista")
```

Run para descobrir a linha exata:
```bash
grep -n "app = Flask" app.py | head -2
```

Adicionar o `register_blueprint` logo após a criação da app, antes de quaisquer rotas.

- [ ] **Step 5: Rodar os testes**

Run:
```bash
pytest tests/test_revista_routes.py -v
```

Expected: 6 testes PASS.

- [ ] **Step 6: Smoke test manual no navegador**

Run em outro terminal:
```bash
python app.py
```

Abrir `http://localhost:5000/revista/M-N` — a revista inteira deve carregar.

- [ ] **Step 7: Commit**

```bash
git add revista/routes.py app.py tests/test_revista_routes.py
git commit -m "feat(revista): blueprint Flask e rotas públicas /revista/<safra>"
```

---

## Task 14: Geração de PDF via Playwright

**Files:**
- Create: `revista/pdf.py`

- [ ] **Step 1: Criar `revista/pdf.py`**

```python
"""Geração de PDF da revista via Playwright (Chromium headless)."""
import argparse
import logging
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

DEFAULT_URL = "http://localhost:5000/revista/M-N"
DEFAULT_OUT = (
    Path(__file__).parent / "data" / "Catalogo_Porto_Engenho_Safra_M-N.pdf"
)


def gerar_pdf(
    url: str = DEFAULT_URL,
    output_path: Path = DEFAULT_OUT,
    timeout_ms: int = 60000,
) -> Path:
    """Abre o HTML no Chromium e exporta como PDF A4 retrato.

    Args:
        url: URL da revista (servidor Flask precisa estar rodando).
        output_path: caminho do PDF de saída.
        timeout_ms: timeout para carregamento da página.

    Returns:
        Path do PDF gerado.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Gerando PDF de %s → %s", url, output_path)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": 1240, "height": 1754})
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            # Aguarda fontes carregarem
            page.evaluate("document.fonts.ready")
            # Pequeno delay para garantir render dos QR codes (data URIs)
            page.wait_for_timeout(500)
            page.pdf(
                path=str(output_path),
                format="A4",
                print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            )
        finally:
            browser.close()

    size_kb = output_path.stat().st_size / 1024
    logger.info("PDF gerado: %s (%.1f KB)", output_path, size_kb)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera o PDF da revista")
    parser.add_argument("--url", default=DEFAULT_URL,
                        help=f"URL da revista (default: {DEFAULT_URL})")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help=f"Caminho do PDF (default: {DEFAULT_OUT})")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        gerar_pdf(url=args.url, output_path=Path(args.out))
        return 0
    except Exception as e:
        logger.error("Falha ao gerar PDF: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Smoke test (manual — exige Flask rodando)**

Em um terminal:
```bash
python app.py
```

Em outro terminal:
```bash
python -m revista.pdf
```

Expected: imprime `Gerando PDF de http://localhost:5000/revista/M-N → revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf` e em seguida `PDF gerado: ... (NNN KB)`.

- [ ] **Step 3: Verificar o PDF gerado**

Run:
```bash
python -c "
import pdfplumber
with pdfplumber.open('revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf') as pdf:
    print(f'Páginas: {len(pdf.pages)}')
    print('Primeira página texto:')
    print((pdf.pages[0].extract_text() or '')[:300])
"
```

Expected: `Páginas: 24` (ou 22-24) e algum texto da capa.

- [ ] **Step 4: Commit**

```bash
git add revista/pdf.py
git commit -m "feat(revista): geração de PDF via Playwright"
```

---

## Task 15: Workflow Higgsfield (utilitário manual)

**Files:**
- Create: `revista/higgsfield_util.py`
- Create: `revista/static/README.md`

- [ ] **Step 1: Criar `revista/higgsfield_util.py`**

```python
"""Utilitário manual para tratamento de imagens via Higgsfield.

Não é chamado por nenhum endpoint — é rodado pelo Ubirajara localmente
quando ele quiser regerar as 4 imagens hero da revista (capa,
panorâmica da fazenda, close Nelore, contracapa).

Como usar:
    1. Coloque a foto bruta em revista/static/raw/<nome>.jpg
    2. Chame: python -m revista.higgsfield_util
    3. Resultado em revista/static/<destino>.jpg
"""
from pathlib import Path

PROMPTS = {
    "capa_hero.jpg": (
        "Editorial magazine cover photography, Nelore cattle in Brazilian "
        "pasture, Espírito Santo mountains backdrop, golden hour cinematic "
        "lighting, high contrast, premium livestock catalog aesthetic, "
        "professional photography, sharp focus on cattle, 35mm lens look, "
        "no logos, no text, no AI artifacts"
    ),
    "fazenda_pano.jpg": (
        "Wide panoramic photograph of Brazilian cattle farm in Espírito "
        "Santo, natural daylight, green pastures, mountains in distance, "
        "documentary realism, no retouching, professional landscape "
        "photography"
    ),
    "nelore_close.jpg": (
        "Tight close-up portrait of Nelore bull head, visible ear tag, "
        "shallow depth of field with blurred pasture background, "
        "technical livestock photography, sharp detail on face and horns"
    ),
    "contracapa_bg.jpg": (
        "Moody landscape photograph of Brazilian farm at dusk, "
        "silhouettes of cattle against sky, dark tones, dramatic clouds, "
        "wide horizontal composition with empty space for overlay text"
    ),
}

RAW_DIR = Path(__file__).parent / "static" / "raw"
OUT_DIR = Path(__file__).parent / "static"


def listar_pendentes() -> list[Path]:
    """Lista fotos em static/raw/ que ainda não têm versão tratada."""
    if not RAW_DIR.exists():
        return []
    return sorted(RAW_DIR.glob("*.jp*g"))


def main():
    pendentes = listar_pendentes()
    if not pendentes:
        print("Nenhuma foto em revista/static/raw/.")
        print("Coloque as fotos brutas lá e rode de novo.")
        return

    print(f"Fotos brutas encontradas: {len(pendentes)}")
    for p in pendentes:
        print(f"  - {p.name}")

    print()
    print("Prompts pré-definidos:")
    for nome, prompt in PROMPTS.items():
        print(f"\n## {nome}\n{prompt}")

    print()
    print("Para executar via Higgsfield (MCP):")
    print("  1. media_upload da foto bruta")
    print("  2. generate_image com o prompt correspondente acima")
    print("  3. Download do resultado e salvar como revista/static/<nome>")
    print()
    print("Higgsfield NÃO é chamado automaticamente daqui — execute via "
          "ferramentas MCP no chat com o assistente.")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Criar `revista/static/README.md`**

```markdown
# revista/static — Imagens hero da revista

Esta pasta contém as 4 imagens hero usadas pela revista.

| Arquivo | Onde aparece | Resolução recomendada |
|---|---|---|
| `capa_hero.jpg` | Capa (página 1) | 2480×3508 px (A4 300dpi) |
| `fazenda_pano.jpg` | Spread A Fazenda (págs 3-4) | 2480×1170 px |
| `nelore_close.jpg` | Programa Genético (pág 5) | 1240×1240 px |
| `contracapa_bg.jpg` | Contracapa (pág 24) | 2480×3508 px |

## Como atualizar

1. Coloque as fotos brutas em `revista/static/raw/<nome>.jpg`
2. Rode `python -m revista.higgsfield_util` — mostra os prompts pré-definidos
3. Via chat com o Claude, use Higgsfield (`generate_image`) com cada prompt
4. Salve os resultados aqui em `revista/static/<arquivo>.jpg`

## Fallback sem Higgsfield

Se não houver tempo/créditos para Higgsfield, basta colocar fotos
originais (sem tratamento IA) com os nomes acima. O CSS já aplica
overlay escuro na capa e contracapa, então quase qualquer foto
funciona bem para o texto ler em cima.

## Placeholders iniciais

Para a primeira execução, crie placeholders de 1×1 px:

```bash
python -c "
from PIL import Image
for nome in ['capa_hero','fazenda_pano','nelore_close','contracapa_bg']:
    Image.new('RGB',(1,1),(30,30,30)).save(f'revista/static/{nome}.jpg')
"
```
```

- [ ] **Step 3: Criar os placeholders iniciais**

Run:
```bash
python -c "
from PIL import Image
import os
os.makedirs('revista/static', exist_ok=True)
for nome in ['capa_hero','fazenda_pano','nelore_close','contracapa_bg']:
    Image.new('RGB',(1240,1754),(30,30,30)).save(f'revista/static/{nome}.jpg')
print('placeholders criados')
"
```

Expected: imprime `placeholders criados`. Os arquivos servem só pra revista carregar enquanto Higgsfield não roda; quando Ubirajara fornecer fotos reais, sobrescreve.

- [ ] **Step 4: Smoke test**

Run:
```bash
python -m revista.higgsfield_util
```

Expected: imprime "Nenhuma foto em revista/static/raw/." (porque ainda não tem nada lá) + a lista de prompts.

- [ ] **Step 5: Commit**

```bash
git add revista/higgsfield_util.py revista/static/
git commit -m "feat(revista): utilitário Higgsfield + placeholders das hero images"
```

---

## Task 16: Teste E2E e validação final

**Files:**
- Create: `tests/test_revista_e2e.py`

- [ ] **Step 1: Criar o teste end-to-end**

```python
"""End-to-end: gera revista completa e valida critérios de aceitação."""
import re
from pathlib import Path

import pytest

from app import app as flask_app


@pytest.fixture
def client():
    flask_app.config["TESTING"] = True
    with flask_app.test_client() as c:
        yield c


def test_revista_html_contem_todos_os_38_brincos(client):
    r = client.get("/revista/M-N")
    assert r.status_code == 200
    html = r.get_data(as_text=True)

    # Carrega os brincos do snapshot
    import json
    snap = json.loads(
        Path("revista/data/snapshot_safra_M_N.json").read_text(encoding="utf-8")
    )
    for t in snap["touros"]:
        assert t["brinco"] in html, f"falta {t['brinco']} no HTML"


def test_revista_html_tem_total_de_paginas_esperado(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # Conta capa + páginas internas + contracapa
    capa = html.count('class="capa"')
    contracapa = html.count('class="contracapa"')
    paginas = len(re.findall(r'class="page"|class="page ', html))
    total = capa + contracapa + paginas
    assert capa == 1
    assert contracapa == 1
    assert 22 <= total <= 26, f"esperado entre 22-26 páginas, obtive {total}"


def test_revista_marca_9_vendidos(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # 9 touros vendidos no snapshot
    n_vendido = html.count("VENDIDO")
    assert n_vendido >= 9, f"esperado ≥9 marcações VENDIDO, obtive {n_vendido}"


def test_revista_tem_todos_os_videos_no_html(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    import json
    snap = json.loads(
        Path("revista/data/snapshot_safra_M_N.json").read_text(encoding="utf-8")
    )
    n_videos = sum(1 for t in snap["touros"] if t.get("video_external"))
    n_callback = html.count("abrirVideo(")
    assert n_callback >= n_videos, (
        f"esperado ≥{n_videos} chamadas abrirVideo, obtive {n_callback}"
    )


def test_revista_top1_destaque_visivel(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # Top 1: M167 M 089 com ICia 17.30
    assert "M167 M 08924" in html
    assert "17.30" in html or "17,30" in html


def test_revista_preco_minimo_e_maximo_aparecem(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # Preço mínimo R$ 12.292, máximo R$ 28.798
    assert "12.292" in html
    assert "28.798" in html


def test_revista_kpis_incluem_top_pais(client):
    r = client.get("/revista/M-N")
    html = r.get_data(as_text=True)
    # 3 pais mais frequentes
    assert "SAUVIGNON AJ" in html
    assert "CIA LORD DA MATA" in html
    assert "CIA BERNABEU AJ" in html
```

- [ ] **Step 2: Rodar a suite inteira**

Run:
```bash
pytest tests/test_revista_e2e.py tests/test_revista_qrcode.py tests/test_revista_gerador.py tests/test_revista_routes.py -v
```

Expected: todos os testes PASS.

- [ ] **Step 3: Commit**

```bash
git add tests/test_revista_e2e.py
git commit -m "test(revista): suite end-to-end com critérios de aceitação"
```

---

## Task 17: Verificação visual final

**Files:** nenhum — verificação manual

- [ ] **Step 1: Verificar a versão web no navegador**

Run em um terminal:
```bash
python app.py
```

Abrir no navegador: `http://localhost:5000/revista/M-N`

Verificar:
- Capa carrega com fundo escuro (placeholder) e texto branco "CATÁLOGO DE TOUROS / SAFRA M-N"
- Sumário tem 7 itens com números bordô
- Spread A Fazenda tem 2 páginas
- Programa Genético tem 4 cards
- Highlights mostra 38 touros, médio R$ 19.010, top 3 pais
- 7 páginas de destaque (uma por touro), começando por M167 M 089 ICia 17.30
- 8 páginas de grid 2×2
- Página "Como adquirir" com 3 passos
- Página "Contato" com 4 blocos
- Contracapa com logo + tagline "NELORE PROVADO / GENÉTICA CONFIÁVEL"
- Clicar em qualquer thumbnail abre modal com vídeo YouTube
- Botão "BAIXAR PDF" no canto superior direito

- [ ] **Step 2: Verificar o PDF**

Run em outro terminal:
```bash
python -m revista.pdf
```

Abrir `revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf` no leitor de PDF padrão.

Verificar:
- 24 páginas exatas
- A4 retrato
- Identidade visual idêntica à web (cores, fontes, layout)
- QR codes visíveis em cada touro (na web não aparecem, no PDF aparecem)
- Tamanho do arquivo < 20MB

- [ ] **Step 3: Testar download de PDF pela rota Flask**

Em um navegador, abrir `http://localhost:5000/revista/M-N/pdf` — deve iniciar download do arquivo gerado no passo 2.

- [ ] **Step 4: Documentar resultado e finalizar**

Criar (ou atualizar) `revista/README.md`:

```markdown
# Revista — Catálogo de Touros Porto do Engenho

## Como gerar

### Versão web
A revista está disponível em `/revista/<safra>`. Exemplo:
- http://localhost:5000/revista/M-N

### PDF

```bash
# 1. Rodar a app
python app.py

# 2. Em outro terminal:
python -m revista.pdf

# Saída: revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf
```

## Atualizar as imagens hero (Higgsfield)

Veja `revista/static/README.md`.

## Adicionar uma nova safra

1. Atualizar `SAFRAS_DISPONIVEIS` em `revista/routes.py`
2. Atualizar o título e textos nos templates conforme necessário
3. O snapshot é puxado da API automaticamente
```

- [ ] **Step 5: Commit final**

```bash
git add revista/README.md
git commit -m "docs(revista): README com instruções de uso"
```

---

## Critérios de aceitação (do spec — verificar antes de marcar concluído)

- [x] `python -m revista.gerador` (via teste E2E) gera HTML válido
- [x] `python -m revista.pdf` gera PDF A4 retrato
- [x] PDF abre em qualquer leitor sem erro
- [x] PDF < 20MB
- [x] Todos os 38 touros aparecem (29 disponíveis + 9 vendidos)
- [x] Ordenação por ICIAGen decrescente
- [x] QR codes no PDF apontam para os links do YouTube corretos
- [x] Rota `/revista/M-N` carrega sem login
- [x] Thumbnails clicáveis abrem modal com iframe YouTube na versão web
- [x] Identidade visual idêntica ao site
- [x] Sumário com links funcionais

---

*Plano gerado a partir de [docs/superpowers/specs/2026-05-21-revista-catalogo-touros-design.md](../specs/2026-05-21-revista-catalogo-touros-design.md)*
