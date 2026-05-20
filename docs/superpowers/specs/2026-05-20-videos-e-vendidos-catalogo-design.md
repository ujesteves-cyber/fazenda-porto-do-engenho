# Vídeos nos cards + touros vendidos visíveis no catálogo público

**Data:** 2026-05-20
**Autor:** Ubirajara (com Claude)
**Status:** Spec aprovado, aguardando implementação

## Contexto

O catálogo público (`/c/<token>`) hoje:
- Lista só touros disponíveis (`vendido = 0`), escondendo o histórico de vendas
- Não tem vídeo dos animais — só dados, índices e foto institucional do header

Duas frentes:
1. **Vídeos:** anexar um link de vídeo (YouTube, Vimeo, mp4 direto, etc.) a cada touro e exibir no catálogo público
2. **Vendidos visíveis:** manter touros já vendidos no catálogo, em cinza com selo "VENDIDO", não selecionáveis pro orçamento

Objetivo: maximizar prova social ("essa fazenda tem histórico de vendas") sem permitir que comprador tente colocar vendido no orçamento.

## Decisões

| Tema | Decisão |
|---|---|
| Player de vídeo | Qualquer URL com tratamento inteligente (YouTube/Vimeo embed, mp4 inline, demais em nova aba) |
| Onde editar URL do vídeo | Botão dedicado "Vídeo" em cada linha da tabela do `/estoque/<grupo>`, abre mini-modal |
| Vendidos no catálogo | Sempre visíveis, ordenados normal pela ICIAGen |
| Card de vendido | Preço normal + botão "Ver ficha", sem "Selecionar", em cinza + selo VENDIDO |
| Detecção de URL | Server-side (módulo `videos.py`), seguindo padrão do `precificacao.py` |
| Vídeo em vendidos | Sim — botão e exibição continuam funcionando |
| Importação de planilha | Sem mudança (não suporta coluna de vídeo) |
| PDF de orçamento | Sem mudança (rejeição server-side de vendidos já existe) |

## Arquitetura

### Schema

Migração em `init_db()` (`app.py`, junto com as outras migrações por volta da linha 155):

```sql
ALTER TABLE estoque_touros ADD COLUMN video_url TEXT;
```

Sem tabela nova, sem JSON, sem múltiplos vídeos.

### Módulo `videos.py` (novo)

```python
def normalize_video_url(url: str | None) -> dict:
    """
    Retorna sempre um dict com 4 chaves:
      kind: 'youtube' | 'vimeo' | 'video' | 'external' | 'none'
      embed_url: str | None  (URL pronta pra iframe / video tag)
      thumb_url: str | None  (miniatura — só YouTube)
      external_url: str | None  (URL original quando kind != 'none')
    """
```

Regras de detecção (regex):

| Padrão de URL | `kind` | `embed_url` | `thumb_url` |
|---|---|---|---|
| `youtube.com/watch?v=ID`, `youtu.be/ID`, `youtube.com/shorts/ID` | `youtube` | `https://www.youtube-nocookie.com/embed/<ID>` | `https://img.youtube.com/vi/<ID>/hqdefault.jpg` |
| `vimeo.com/ID` | `vimeo` | `https://player.vimeo.com/video/<ID>` | `null` |
| Termina em `.mp4`, `.webm`, `.ogg`, `.mov` (com/sem query) | `video` | URL original | `null` |
| Outra `http(s)://...` válida | `external` | `null` | `null` |
| `javascript:`, `data:`, vazio, esquema ausente, > 500 chars | `none` | `null` | `null` |

Validação:
- Só aceita esquema `http://` ou `https://`
- Comprimento máximo 500 chars
- Rejeição é silenciosa pelo módulo (retorna `kind: 'none'`); a camada de API que devolve 400 pro cliente.

### Endpoint novo

```
POST /api/estoque/<int:touro_id>/video
  Headers: Cookie de sessão (api_login_required)
  Body: {"url": "https://..."}   ou   {"url": null}
  Sucesso: 200 {"ok": true, "kind": "youtube", "embed_url": "...", "thumb_url": "...", "external_url": "..."}
  Erro:    400 {"erro": "URL inválida"}
  Sem sessão: 401 {"erro": "Não autenticado"}
```

Lógica:
1. `data = request.get_json()`; pega `url`
2. Se `url` for `None`/vazia → salva `NULL` no banco, retorna `kind: 'none'`
3. Senão chama `normalize_video_url(url)`. Se retornou `kind: 'none'` → 400
4. Salva `video_url` e retorna o dict completo

### Rota `/c/<token>/dados` — mudanças

Em `app.py:1609`:

1. SELECT ganha `et.vendido, et.video_url` e remove `WHERE et.vendido = 0`
2. Loop de montagem do `t` aplica `normalize_video_url`:
   ```python
   v = normalize_video_url(r['video_url'])
   t['video_kind'] = v['kind']
   t['video_embed'] = v['embed_url']
   t['video_thumb'] = v['thumb_url']
   t['video_external'] = v['external_url']
   t['vendido'] = int(r['vendido'])
   ```

### PDF de orçamento — sem mudança

`pecia_pdf.py:gerar_pdf_orcamento_touros` já rejeita vendidos em `pecia_pdf.py:717-718`. Cliente envia ID de vendido por engano → 400 com mensagem citando o brinco. Continua sendo a barreira definitiva.

## UI — Admin (`estoque_grupo.html`)

### Coluna nova na tabela

Entre **Preço** e **Status**:

| brinco | nasc | … | preço | **vídeo** | status | valor | ações |

Botão:
- **Sem vídeo:** `<button class="btn btn-outline btn-sm">+ Vídeo</button>` (cinza)
- **Com vídeo:** `<button class="btn btn-red btn-sm" title="<URL>">✓ Vídeo</button>` (vermelho VMPM)

### Mini-modal `videoModal`

```
┌─────────────────────────────────────┐
│ Vídeo do touro <BRINCO>             │
├─────────────────────────────────────┤
│  Link do vídeo                      │
│  ┌─────────────────────────────────┐│
│  │ https://youtu.be/...            ││
│  └─────────────────────────────────┘│
│  [ chip: ✓ YouTube ]                │  ← preview do tipo detectado (client-side)
│                                     │
│       [ Remover ]  [Cancelar][Salvar]│  ← Remover só se já tem vídeo
└─────────────────────────────────────┘
```

Detecção do chip de preview é **client-side** (espelha a regex do servidor). O servidor **revalida** sempre no `POST /api/estoque/<id>/video`. Se cliente e servidor divergirem, o servidor manda.

### Touros vendidos no admin

Sem mudança visual além do que já existe (`opacity:0.5`). O botão "Vídeo" também aparece pra vendidos.

## UI — Catálogo público (`catalogo_publico.html`)

### Card de touro disponível com vídeo

- `video_kind === 'youtube'`: miniatura no topo do card (acima do `card-top`), 16:9, `<img src="<thumb_url>">` com overlay `▶` no centro. Click → abre modal já mostrando a seção de vídeo.
- `video_kind === 'vimeo' | 'video' | 'external'`: pequeno badge `▶ Vídeo` no topo direito do card. Click → abre modal.
- `video_kind === 'none'`: card como está hoje.

### Card de touro vendido

CSS:
```css
.card.vendido { opacity:0.6; filter:grayscale(1); border-color:#bbb; }
.card.vendido .card-preco { color:#999; }
.badge-vendido { background:#666; color:#fff; padding:3px 8px;
                 border-radius:3px; font-size:10px; font-weight:700;
                 letter-spacing:0.5px; }
```

- Selo `<span class="badge-vendido">VENDIDO</span>` substitui o `card-safra` no topo direito
- Preço continua visível mas em cinza
- "Selecionar" **não aparece**; só "Ver ficha"
- Vídeo (se houver) continua exibido — em grayscale por causa do filtro

### Modal de ficha — seção de vídeo

Nova seção `<h3>Vídeo</h3>` injetada **antes** de "Genealogia" se `video_kind !== 'none'`:

- `youtube` / `vimeo`: `<iframe src="<embed_url>" allowfullscreen>` em 16:9 responsivo
- `video`: `<video controls src="<external_url>" style="width:100%">`
- `external`: botão grande `<a href="<external_url>" target="_blank" rel="noopener noreferrer" class="btn">▶ Abrir vídeo em nova aba</a>`

Se o touro for vendido, o `<h2>` do modal vira `VENDIDO — <BRINCO>`.

### JS — pontos de mudança

- `renderGrid()`: ramifica em `t.vendido` pra montar a classe `.card.vendido`, omitir botão "Selecionar", inserir badge
- `renderGrid()`: ramifica em `t.video_kind` pra inserir miniatura ou badge ▶
- `toggleSel()`: defensivamente ignora `id` de touro com `vendido === 1`
- `renderCart()`: já estava correto (só soma `preco` dos selecionados, que nunca terá vendido)
- `verFicha()`: injeta seção de vídeo no topo do modal conforme `video_kind`

## Testes

### `tests/test_videos.py` (novo)

14 testes cobrindo o módulo `videos.py`:

- `test_youtube_watch_url`
- `test_youtube_short_url`
- `test_youtube_shorts_url`
- `test_youtube_with_extra_params` (`?v=ID&t=42s&list=PLAY` → ID limpo)
- `test_vimeo_url`
- `test_direct_video_mp4`
- `test_direct_video_with_query` (`.mp4?token=xyz`)
- `test_external_url_drive`
- `test_external_url_instagram`
- `test_rejects_javascript_scheme`
- `test_rejects_data_scheme`
- `test_rejects_no_scheme`
- `test_empty_and_none` (`''`, `None`, `'   '`)
- `test_url_too_long` (> 500 chars)

### `tests/test_catalogo.py` (estende)

8 testes novos:

- `test_dados_inclui_vendidos`
- `test_dados_inclui_campos_video`
- `test_dados_sem_video`
- `test_orcamento_rejeita_vendido`
- `test_set_video_url_valida`
- `test_set_video_url_invalida`
- `test_remover_video`
- `test_set_video_sem_login`

### Sem teste de UI

Não temos infra Playwright pro `catalogo_publico.html`. Verificação visual fica pra `preview_*` no fim da implementação:
- Abrir o catálogo público, conferir touro com vídeo (card + modal)
- Conferir touro vendido (gray + badge)
- Conferir que botão "Selecionar" não aparece em vendido
- Confirmar que tentar gerar orçamento com vendido via curl/Postman retorna 400

### Total

22 testes novos. 63 → 85 verdes.

## Lista de arquivos a tocar

| Arquivo | Mudança |
|---|---|
| `schema.sql` | Sem mudança (`init_db()` faz `ALTER TABLE`) |
| `app.py` | Import `normalize_video_url`, migração `video_url`, rota nova `POST /api/estoque/<id>/video`, ajuste em `/c/<token>/dados` |
| `videos.py` | **Novo** módulo |
| `pecia_pdf.py` | Sem mudança |
| `precificacao.py` | Sem mudança |
| `templates/estoque_grupo.html` | Coluna "Vídeo", botão, mini-modal, JS |
| `templates/catalogo_publico.html` | CSS pra `.card.vendido` + `.badge-vendido`, JS de `renderGrid` e `verFicha`, miniatura/badge |
| `tests/test_videos.py` | **Novo** arquivo |
| `tests/test_catalogo.py` | 8 testes novos |

## Não-objetivos (YAGNI)

- Múltiplos vídeos por touro
- Upload de vídeo (só link externo)
- Importação de vídeo via planilha
- Mostrar vídeo no PDF de orçamento
- KPIs ou contadores de "quantos vendidos" no catálogo público
- Filtro tipo "esconder vendidos" no catálogo público
- Suporte a thumbnails de Vimeo (precisaria oEmbed API; YAGNI por enquanto)
