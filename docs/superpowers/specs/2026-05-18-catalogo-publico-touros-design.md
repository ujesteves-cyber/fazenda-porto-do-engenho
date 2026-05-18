# Catálogo público interativo de touros — Design

- **Data:** 2026-05-18
- **Status:** Aprovado para implementação
- **Projeto:** Fazenda Porto do Engenho (Flask + SQLite)

## Contexto e problema

A página "Estoque de Touros" hoje tem um catálogo (`/estoque/<grupo_id>/catalogo`,
template `catalogo_touro.html`) que é uma tabela estática de impressão, exige login
no sistema e é por grupo/safra.

O objetivo é dar ao **cliente comprador** uma experiência interativa: navegar pelos
touros disponíveis, abrir a ficha de cada animal, selecionar os que quer comprar e
baixar um PDF de orçamento com o valor total — tudo sem precisar de conta no sistema.

## Decisões tomadas (brainstorming)

| Tema | Decisão |
|---|---|
| Acesso | Link com **token secreto** (URL impossível de adivinhar), sem login. Revogável. |
| Preço | **Por touro individual** — campo novo `preco` em `estoque_touros`. |
| Seleção + PDF | **Self-service** — cliente seleciona, vê total, baixa o PDF. Nada é gravado. |
| Escopo do link | **Um link único** com todos os touros disponíveis, filtro por safra dentro da página. |
| Abordagem técnica | Página Flask server-rendered + carrinho em JS + PDF gerado no servidor (ReportLab), reaproveitando `pecia_pdf.py`. |

## Escopo

**Dentro do escopo (v1):**
- Coluna de preço por touro e edição interna dela.
- Tabela de configuração do catálogo com token público.
- Página pública do catálogo (`/c/<token>`) interativa, mobile-first.
- Ficha do animal em modal.
- Carrinho de seleção com total ao vivo.
- Geração de PDF de orçamento (proposta comercial) com total.
- Painel interno para copiar/regenerar o link público.

**Fora do escopo (v1):**
- Registro de interesse / leads (cliente decidiu adiar).
- Reserva automática de touros.
- Edição do título do catálogo pela UI (campo existe no banco, usa o default).
- O catálogo de impressão atual (`/estoque/<grupo_id>/catalogo`) permanece inalterado
  como ferramenta interna.

## Modelo de dados

### Alteração em `estoque_touros`
Nova coluna:
```
preco  REAL   -- preço de tabela; NULL até ser definido
```
Migração no `init_db()` seguindo o padrão existente (verifica `PRAGMA table_info`,
executa `ALTER TABLE estoque_touros ADD COLUMN preco REAL` se ausente).

### Nova tabela `catalogo_config`
Linha única (garantida por `CHECK (id = 1)`):
```sql
CREATE TABLE IF NOT EXISTS catalogo_config (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    token       TEXT NOT NULL,
    titulo      TEXT DEFAULT 'Catálogo de Touros',
    ativo       INTEGER DEFAULT 1,
    updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
);
```
Adicionada ao `schema.sql`. No `init_db()`, após o `executescript`, se não houver
linha, inserir uma com token gerado por `secrets.token_urlsafe(12)`.

## Componentes

### Rotas públicas (sem login, validam o token)
- `GET /c/<token>` — renderiza `catalogo_publico.html`. Token inválido ou catálogo
  inativo → página amigável "Catálogo não disponível" (HTTP 404).
- `GET /c/<token>/dados` — JSON com os touros disponíveis (`vendido = 0`) de todos os
  grupos, incluindo `preco` e nome do grupo/safra, mais o título do catálogo.
- `POST /c/<token>/orcamento.pdf` — corpo `{bull_ids: [int], cliente_nome: str}`.
  Valida token e cada touro; gera e **streama** o PDF.

### Rotas internas (com login)
- `GET /api/catalogo/config` — retorna `{token, url, titulo, ativo, updated_at}`.
- `POST /api/catalogo/config` — atualiza `titulo` e/ou `ativo`.
- `POST /api/catalogo/regenerar` — gera novo token (mata o link antigo). **Master apenas.**
- `PUT /api/estoque/<touro_id>` — endpoint existente, estendido para aceitar `preco`
  no conjunto de campos editáveis.

### Helper
- `_catalogo_valido(token)` — retorna a linha de `catalogo_config` se o token bater e
  `ativo = 1`, senão `None`. Usado pelas três rotas públicas.

### Templates
- **Novo** `catalogo_publico.html` — standalone (não estende `base.html`, pois o
  cliente não tem a sidebar do sistema). Mobile-first: cards no celular, tabela no
  desktop. Estrutura:
  - **Topo:** logo + "Catálogo de Touros" + nome da fazenda.
  - **Filtro por safra:** chips ou dropdown, aplicado client-side sobre os dados já
    carregados.
  - **Card/linha de cada touro:** brinco, nascimento, pai, ICIAGen (em destaque),
    IDESM, RMAT, IFRIG, peso, preço, botões "Ver ficha" e "Selecionar".
  - **Modal de ficha:** genealogia completa (pai, avô paterno, avô materno), todos os
    índices, peso, data de pesagem, preço. Não exibe o campo interno `obs`.
  - **Carrinho:** barra fixa (rodapé no celular) com contagem de touros, total ao vivo
    e botão "Gerar orçamento". Campo opcional para o cliente informar o nome.
- **Modificado** `estoque.html` — painel "Link do catálogo": URL completa, botão
  Copiar, botão Gerar novo link (com confirmação).
- **Modificado** `estoque_grupo.html` — campo `preço` no formulário de edição do touro.

### Geração de PDF
- Nova função em `pecia_pdf.py`:
  `gerar_pdf_orcamento_touros(db, logo_path, bull_ids, cliente_nome=None)`.
- Diferente das demais funções do módulo (que gravam em disco e retornam URL): esta
  escreve num `BytesIO` e o retorna, para a rota **streamar** o arquivo. Cliente
  anônimo não deixa PDF órfão no servidor.
- Layout: cabeçalho institucional (logo, nome da fazenda, data) → título "Proposta
  Comercial" → nome do cliente, se informado → tabela (Brinco, Nascimento, Pai,
  ICIAGen, IDESM, RMAT, Peso, Preço) → linha **TOTAL** destacada em bordô → rodapé com
  aviso "Proposta sujeita a confirmação de disponibilidade. Valores válidos na data de
  emissão." e numeração de página.

## Fluxo de dados

### Navegação do cliente
1. Cliente abre `/c/<token>`. Servidor valida o token e renderiza a página-casca.
2. JS chama `GET /c/<token>/dados` e popula a lista de touros.
3. Cliente filtra por safra (client-side, sobre os dados já carregados).
4. Clica num touro → modal de ficha (dados já em memória, sem nova requisição).
5. Marca touros → estado de carrinho em JS; total recalculado e exibido (formato
   `R$ 1.234,56`).
6. Touro sem `preco` aparece como "Sob consulta" e não pode entrar no carrinho.

### Geração do orçamento
1. Cliente clica "Gerar orçamento". JS envia `POST /c/<token>/orcamento.pdf` com os
   IDs selecionados e o nome do cliente (campo opcional).
2. Servidor valida o token e revalida cada touro: existe, `vendido = 0`, `preco` não
   nulo.
3. Se algum touro falhar a validação → resposta `400` em JSON com mensagem; o frontend
   exibe o aviso e recarrega os dados.
4. Se tudo válido → gera o PDF em memória e responde com o arquivo
   (`Content-Type: application/pdf`, `as_attachment`). O navegador baixa.

### Gestão interna
1. Na tela do grupo (`/estoque/<grupo>`), o formulário de edição do touro inclui o
   campo preço; salvar dispara `PUT /api/estoque/<touro_id>` com `preco`.
2. Na tela `/estoque`, o painel "Link do catálogo" carrega de `GET /api/catalogo/config`,
   mostra a URL e os botões Copiar / Gerar novo link.
3. Gerar novo link → confirmação → `POST /api/catalogo/regenerar` → novo token; a URL
   antiga deixa de funcionar.

## Tratamento de erros

| Situação | Comportamento |
|---|---|
| Token inválido ou inexistente | Página/JSON "Catálogo não disponível" (404). Não vaza se o token existe. |
| Catálogo com `ativo = 0` | Mesma resposta de token inválido. |
| Touro vendido entre carregar a página e gerar o orçamento | Servidor rejeita o pedido (`400`), frontend avisa e recarrega os dados. |
| Touro sem preço | Bloqueado no carrinho pelo frontend; servidor também rejeita se enviado. |
| Seleção vazia | Frontend bloqueia o botão; servidor retorna `400` por garantia. |
| Falha ao gerar o PDF | Resposta `500` em JSON com mensagem; frontend exibe o erro. |
| Regenerar token sem ser master | `403`. |

## Testes

`tests/test_catalogo.py` (pytest, padrão do projeto — fixtures em `conftest.py`):

- Migração: a coluna `preco` existe em `estoque_touros` após `init_db()`.
- `catalogo_config` é criada com um token no primeiro boot.
- `GET /c/<token>` com token válido → 200; token inválido → 404; catálogo inativo → 404.
- `GET /c/<token>/dados` retorna apenas touros com `vendido = 0` e inclui `preco`.
- `POST /c/<token>/orcamento.pdf`: seleção válida → resposta `application/pdf` com bytes;
  touro vendido → `400`; touro sem preço → `400`; seleção vazia → `400`.
- `POST /api/catalogo/regenerar` muda o token; o link antigo passa a dar 404.
- `PUT /api/estoque/<id>` com `preco` persiste o valor.

## Observações de implementação

- O token vai no caminho da URL (`/c/<token>`) — ele *é* o segredo; o `secrets.token_urlsafe`
  produz apenas caracteres seguros para URL (sem barras).
- Preço é armazenado como número (`REAL`); a formatação em Real (`R$ 1.234,56`) é
  responsabilidade da camada de apresentação (JS e PDF).
- O PDF de orçamento é o único do `pecia_pdf.py` que não persiste em disco — coerente
  com o fato de ser disparado por usuário anônimo.
