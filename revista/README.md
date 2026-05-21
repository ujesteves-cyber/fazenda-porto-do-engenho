# Revista — Catálogo de Touros Porto do Engenho

Revista digital de 24 páginas (PDF + web) gerada a partir do catálogo público da Safra M-N. Identidade visual institucional (Barlow + DM Mono, bordô `#D01B20`).

## Como acessar (web)

A versão web é pública (sem login) e fica em:

```
http://localhost:5000/revista/M-N        (dev local)
https://fazendaportodoengenho.com.br/revista/M-N   (produção, quando deploy)
```

A revista rola em scroll vertical, thumbnails dos touros abrem o vídeo do YouTube em modal.

## Como gerar o PDF

### Passo a passo

```bash
# 1. Em um terminal, rodar a app Flask:
python app.py

# 2. Em outro terminal, gerar o PDF:
python -m revista.pdf

# Saída: revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf
```

O PDF é gerado via Chromium headless (Playwright) a partir da própria página web da revista, garantindo identidade visual idêntica entre os dois formatos.

### Tamanho típico

- 24 páginas A4 retrato
- ~3-5 MB
- Cada touro tem QR code apontando para o vídeo no YouTube (só aparece no PDF; na versão web os QRs ficam ocultos)

## Fonte de dados

A revista lê do endpoint público:
```
GET https://fazenda-porto-do-engenho.onrender.com/c/6hxS2x_IleLvNFX-/dados
```

Em falha (rede, 4xx, 5xx), cai pro snapshot local em `revista/data/snapshot_safra_M_N.json` (38 touros, R$ 722.372 totais, ICIA de 4,20 a 17,30).

## Atualizar as imagens hero (Higgsfield)

Veja [`revista/static/README.md`](static/README.md). Placeholders cinza foram criados para a primeira execução — sobrescreva com imagens reais quando disponíveis.

## Adicionar uma nova safra

1. Atualizar `SAFRAS_DISPONIVEIS` em `revista/routes.py`
2. Atualizar textos institucionais nos templates se necessário
3. O snapshot é puxado da API automaticamente — não precisa atualizar manualmente

## Estrutura

```
revista/
├── gerador.py            # busca catálogo + KPIs + render HTML
├── qrcode_util.py        # QR codes como data URI
├── routes.py             # blueprint Flask /revista/<safra>
├── pdf.py                # HTML → PDF via Playwright
├── higgsfield_util.py    # workflow manual de tratamento das hero
├── templates/revista/    # 11 templates Jinja2 (capa, sumário, fazenda,
│                         # programa_genetico, highlights, touro_destaque,
│                         # catalogo_grid, como_adquirir, contato,
│                         # contracapa, base + revista.html master)
├── static/               # CSS + 4 imagens hero (placeholders)
└── data/                 # snapshot JSON + PDF gerado
```

## Testes

```bash
pytest tests/test_revista_*.py -v
```

Cobertura atual: 24 testes (QR code, fetcher, KPIs, rotas Flask, E2E).
