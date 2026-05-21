# Revista — Catálogo de Touros Safra M-N (Design)

**Data:** 2026-05-21
**Autor:** Ubirajara (FPE) com Claude Code
**Status:** Aprovado para implementação

---

## 1. Objetivo

Gerar uma revista digital de catálogo de touros da Safra M-N da Fazenda Porto do Engenho, em duas saídas a partir de uma fonte única:

- **PDF A4 retrato** — para envio por WhatsApp/email e download a partir do site
- **Página web** hospedada no próprio Flask em `/revista/M-N`

O conteúdo cobre os 38 touros já listados no catálogo público (inclusive os 9 vendidos), com identidade visual institucional FPE (vermelho `#D01B20`, fontes Barlow/DM Mono, faixas vermelhas), thumbnails de vídeo do YouTube como "foto" de cada touro, QR codes para os vídeos no PDF, e tratamento Higgsfield apenas nas 3-4 imagens hero (capa, A Fazenda, programa genético, contracapa).

## 2. Fora de escopo

- Geração de fotos novas dos touros via IA (cada touro continua representado pelo thumbnail real do vídeo do YouTube)
- Edição de vídeos
- Tradução para outros idiomas
- Versão impressa em gráfica (PDF é otimizado para tela, não 300dpi para impressão)
- Carrinho/orçamento dentro da revista (a revista linka para o catálogo público interativo no site, que já tem essa função)
- Geração automatizada em produção (Render) — PDF é gerado localmente e o arquivo final é versionado

## 3. Fonte de dados

A revista lê do endpoint público já existente:

```
GET https://fazenda-porto-do-engenho.onrender.com/c/6hxS2x_IleLvNFX-/dados
```

Resposta confirmada: 38 touros do grupo "SAFRA M - N", cada um com `brinco`, `data_nasc`, `pai`, `avo_materno`, `iciagen`, `idesm`, `rmat`, `ifrig`, `preco`, `vendido`, `video_thumb`, `video_external`.

Estatísticas confirmadas pelo PDF anexado pelo usuário:
- 38 touros
- 9 vendidos (badge "Vendidos AB" no PDF original)
- Preço médio R$ 19.010
- Soma total R$ 722.372
- ICIAGen máximo 17,30 (M167 M 089), mínimo 4,20 (M167 M 017)

No momento da geração o gerador salva um snapshot em `revista/data/snapshot_safra_M_N.json` para garantir reprodutibilidade (o catálogo público pode mudar com o tempo).

## 4. Estrutura da revista (24 páginas)

| # | Página | Conteúdo |
|---|---|---|
| 1 | Capa | Hero (Higgsfield) + logo + "Catálogo de Touros · Safra M-N · Temporada 2026" |
| 2 | Sumário | TOC com links âncora (clicável em PDF e web) |
| 3-4 | A Fazenda | Spread duplo: história (30 anos, Dailson Laranja, 1.100 ha, Cariacica-ES), missão, diferenciais, foto panorâmica |
| 5 | Programa Genético | Rebanho 167 · CIA de Melhoramento · Nelore Provado · 100% Genômica. Cards explicativos de ICIAGen, IDESM, RMat, IFRIG |
| 6 | Highlights da Safra M-N | KPIs grandes: 38 touros · ICIAGen médio do lote (~9,2) · faixa de preço (R$ 12.292 — R$ 28.798, médio R$ 19.010) · top 3 pais por frequência (Sauvignon AJ 5×, CIA Lord da Mata 5×, CIA Bernabeu AJ 4×) · destaque do nº 1 (M167 M 089 — ICia 17,30) |
| 7-13 | Top 7 destaques (1 touro por página) | ICIAGen ≥ 12,80. São 7 touros: M167 M 089 (17,30), M167 N 040 (15,40), M167 N 004 (15,40), M167 M 003 (14,40), M167 N 013 (14,40), M167 M 009 (14,30), M167 M 026 (12,80). Layout hero com thumbnail grande, ficha completa, QR no PDF. |
| 14-21 | Catálogo completo (grid 2×2) | Os 31 touros restantes ÷ 4 = 8 páginas (última com 3 touros). Cards compactos com thumbnail, brinco, índices, pai/avô, preço, badge "VENDIDO" sobreposto se aplicável |
| 22 | Como adquirir | Passo-a-passo + QR/link para `/c/6hxS2x_IleLvNFX-` (catálogo interativo do site) |
| 23 | Contato & Localização | Tel (27) 99981-7078 · email · endereço Cariacica-ES · CIA de Melhoramento |
| 24 | Contracapa | Logo grande sobre foto da fazenda + tagline "Nelore Provado · Genética Confiável" |

**Ordenação dos touros:** ICIAGen decrescente (do maior para o menor).

**Vendidos:** entram na revista normalmente, com filtro grayscale + opacidade 55% + badge "VENDIDO" sobreposta. Mantém transparência e mostra histórico.

## 5. Identidade visual

### 5.1 Paleta

| Cor | Hex | Uso |
|---|---|---|
| Bordô principal | `#D01B20` | Logo, faixas, títulos, números de destaque, badges |
| Preto-grafite | `#1A1A1A` | Texto principal, hero banners, contracapa |
| Creme institucional | `#F4F1EA` | Fundo padrão das páginas internas |
| Branco | `#FFFFFF` | Cards, fichas dos touros |
| Cinza médio | `#888888` | Texto secundário, vendidos |
| Verde semáforo | `#1A7A3F` | Indicadores positivos (ICIA acima da média do lote) |

### 5.2 Tipografia (Google Fonts)

- **Barlow Condensed** (600/700) — títulos, "CATÁLOGO DE TOUROS", "SAFRA M-N", nomes de seção, brinco do touro
- **Barlow** (400/500/600) — corpo de texto, parágrafos, legendas
- **DM Mono** (500) — números genéticos (ICIA, IDESM, RMat, IFRIG) e preços

### 5.3 Sistema de grid (A4 = 210×297mm)

- Margem segura: 16mm dos quatro lados
- Coluna útil: ~178mm
- Grid base de 12 colunas
- Espaçamento vertical em múltiplos de 8px

### 5.4 Hierarquia visual

- Faixa bordô de 3px no topo de cada página interna + logo pequena à esquerda + número da página à direita
- Faixa bordô de 2px no rodapé com "Fazenda Porto do Engenho · Cariacica/ES"
- Títulos de seção em Barlow Condensed uppercase bordô, 28-32pt, sublinhado com faixa fina
- Citações institucionais em itálico Barlow 500 com barra lateral bordô de 3px

### 5.5 Componentes reutilizáveis

1. `HeaderRevista` — faixa + logo + nº pág
2. `FooterRevista` — rodapé fixo
3. `TituloDeSecao` — título grande editorial
4. `KpiBox` — card numérico (highlights)
5. `CardTouroHero` — card grande (página inteira)
6. `CardTouroGrid` — card compacto (grid 4 por página)
7. `BadgeIndice` — selo de índice colorido (verde se acima da média do lote)
8. `BadgeVendido` — selo cinza "VENDIDO" sobreposto

## 6. Layout das páginas de touro

### 6.1 Touro destaque (página inteira)

- Thumbnail YouTube `hqdefault.jpg` em bloco 16:9, ~50% da largura, `object-fit: cover`
- Brinco em DM Mono 36pt bordô
- 4 índices em coluna à direita com barras `▮▮▮▮▮▮▮` proporcionais ao valor relativo no lote
- Genealogia: pai + avô materno + nascimento
- Bloco "VALOR" destacado em bordô se disponível, cinza se vendido
- QR code 20×20mm com legenda "Aponte e assista" (só no PDF)
- Versão web: thumbnail clicável que abre modal com iframe YouTube

### 6.2 Catálogo grid (4 por página)

- Card branco com border-radius 8px e sombra suave
- Thumbnail 16:9 no topo
- Brinco em DM Mono bold
- 4 linhas de índice (ICia, IDESM, RMat, IFRIG)
- Pai + avô materno truncados com ellipsis se excederem
- Preço destacado
- Mini-QR (~15×15mm) no canto inferior direito (PDF apenas)
- Vendido: filtro grayscale + opacity 55% + badge "VENDIDO" sobreposta

## 7. Arquitetura técnica

### 7.1 Estrutura de arquivos

```
porto-engenho/
├── revista/                          ← NOVO MÓDULO
│   ├── __init__.py
│   ├── gerador.py                    # busca dados + renderiza HTML
│   ├── pdf.py                        # HTML → PDF via Playwright
│   ├── qrcode_util.py                # gera QR base64 inline
│   ├── higgsfield.py                 # workflow capa (offline)
│   ├── templates/
│   │   ├── revista_base.html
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
│   │   ├── capa_hero.jpg
│   │   └── fazenda_*.jpg
│   └── data/
│       └── snapshot_safra_M_N.json
└── app.py                            # +rotas /revista/<safra>
```

### 7.2 Rotas Flask novas (em `app.py`)

```python
@app.route('/revista/<safra>')          # HTML web (público)
@app.route('/revista/<safra>/pdf')      # download do PDF gerado
```

Pública — sem `@login_required` — para o usuário enviar o link a clientes/leiloeiros.

### 7.3 Fluxo de geração

1. `gerador.py` busca dados — primeiro tenta API local, fallback no snapshot JSON
2. Renderiza Jinja2 → HTML longo único
3. **Web**: Flask serve o HTML em `/revista/M-N`, scroll vertical, sem QRs, thumbnails abrem modal com iframe YouTube
4. **PDF**: `pdf.py` abre o HTML local no Chromium (Playwright headless), injeta QR codes via JS, espera fontes carregarem, `window.print()` com `@page A4 portrait`, salva em `revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf`

### 7.4 Stack adicional

- `playwright>=1.42` — render HTML→PDF
- `qrcode[pil]>=7.4` — QR codes para os vídeos
- `requests>=2.31` — busca dados da API

### 7.5 CSS único com `@media print`

```css
@page { size: A4 portrait; margin: 16mm; }
.page-break { page-break-before: always; }
@media print { .no-print { display: none; } }
@media screen { .print-only { display: none; } }
```

### 7.6 Produção (Render)

- Versão web roda no Render direto (Flask + HTML estático)
- PDF é gerado localmente e o arquivo é commitado em `revista/static/Catalogo_M-N.pdf`
- Rota `/revista/M-N/pdf` serve o arquivo estático
- Para regerar: rodar `python -m revista.pdf` localmente e commitar

## 8. Workflow Higgsfield (apenas 3-4 imagens hero)

### 8.1 Imagens necessárias

| # | Onde usa | Estilo |
|---|---|---|
| 1 | Capa | Cinematográfico golden hour, alto contraste, editorial premium |
| 2 | A Fazenda (spread) | Panorâmica natural, sem retoque exagerado |
| 3 | Programa Genético | Close cabeça de Nelore com brinco visível, fundo desfocado |
| 4 | Contracapa | Mood escuro/silhueta com espaço para texto |

### 8.2 Passos por imagem

1. Usuário envia foto bruta — salva em `revista/static/raw/`
2. `media_upload` na Higgsfield
3. `models_explore` → modelo image-to-image (não generation pura — preservar animal real)
4. `generate_image` com prompt editorial específico
5. Aguardar job, download
6. Salvar versão final em `revista/static/`

### 8.3 Critério de qualidade

- Touros têm que continuar sendo OS touros reais, com brinco visível e postura real (não pode virar "boi genérico")
- Paisagem tem que continuar sendo Cariacica/ES
- Higgsfield = tratamento, não substituição

### 8.4 Fallback se Higgsfield ficar fraco

Usar fotos originais com tratamento CSS: grain, vinheta, sobrelinha bordô institucional, gradient overlay para o texto da capa ler bem.

### 8.5 Composição final da capa

- Foto hero ocupa 100% da página
- Overlay preto→transparente (top→bottom) com 60% opacidade na metade inferior
- Texto sobre o overlay: "EDIÇÃO 2026" (selo bordô) · "CATÁLOGO DE TOUROS" (Barlow Cond 84pt branco) · "SAFRA M-N" · "Nelore Provado · Cariacica-ES · Rebanho 167"
- Logo FPE no canto inferior direito

## 9. Riscos e mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|---|---|---|---|
| Thumbnails YouTube têm resolução baixa (480×360) e ficam pixelizadas no PDF | Alta | Médio | Usar `maxresdefault.jpg` quando disponível (1280×720). Se não houver, manter `hqdefault.jpg` mas com `image-rendering: high-quality` e tamanho contido (não esticar) |
| Playwright em ambiente Windows pode falhar a baixar Chromium | Média | Alto | Documentar `playwright install chromium` no README. Sem isso, falla com mensagem clara |
| API pública pode mudar formato | Baixa | Alto | Snapshot JSON local fica como fonte de verdade após primeira geração |
| Higgsfield gerar imagem que descaracteriza o animal | Média | Alto | Critério explícito (ver 8.3) + fallback CSS (8.4) |
| Catálogo público está em servidor Render que dorme — primeira request pode timeout | Média | Baixo | Gerador faz 2 retries com backoff antes de cair pro snapshot |
| Fontes Google demoram a carregar e PDF sai sem fonte | Baixa | Médio | Aguardar `document.fonts.ready` antes do print |

## 10. Critérios de aceitação

- [ ] `python -m revista.gerador` gera HTML válido em `revista/data/revista.html`
- [ ] `python -m revista.pdf` gera PDF A4 retrato em `revista/data/Catalogo_Porto_Engenho_Safra_M-N.pdf`
- [ ] PDF abre em qualquer leitor (Adobe, Foxit, browsers) sem erro
- [ ] PDF < 20MB (otimização de imagens via Pillow se necessário)
- [ ] Todos os 38 touros aparecem (29 disponíveis + 9 vendidos)
- [ ] Ordenação por ICIAGen decrescente
- [ ] QR codes no PDF apontam para os links do YouTube corretos
- [ ] Rota `/revista/M-N` carrega no navegador sem login
- [ ] Thumbnails clicáveis abrem modal com iframe YouTube na versão web
- [ ] Identidade visual idêntica ao site (cores, fontes, padrão visual)
- [ ] Sumário tem links âncora funcionais (PDF e web)

## 11. Não-decididos / dependências externas

- **Fotos brutas da fazenda** — Ubirajara precisa enviar 4-6 fotos para a Higgsfield processar. Sem isso, fallback CSS é usado
- **24 páginas ou consolidar?** — design prevê 24. Se Ubirajara quiser revista mais enxuta, posso fundir "Como adquirir" + "Contato" em 1 página (vira 23) ou retirar "Programa Genético" (vira 22)
- **Preço médio do lote** para os badges verdes — a "média do lote" para colorir índices acima/abaixo é calculada no momento da geração (~ICIA 9,2)
- **Tagline da contracapa** — "Nelore Provado · Genética Confiável" foi proposto; confirmar antes de fechar

## 12. Trabalhos futuros (fora deste spec)

- Geração automatizada quando uma nova safra é criada no sistema
- Versão impressa 300dpi para gráfica (exige fotos profissionais em alta resolução)
- Versão em PDF interativo com vídeos embedados (HTML5 PDF — Acrobat Pro feature, formato grande)
- Estatísticas comparativas com safras anteriores (K-L, J-M etc)
- Tradução para inglês para mercado internacional
