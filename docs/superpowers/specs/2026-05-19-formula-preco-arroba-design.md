# Preço de touro por fórmula da arroba — Design

- **Data:** 2026-05-19
- **Status:** Aprovado para implementação
- **Projeto:** Fazenda Porto do Engenho (Flask + SQLite)
- **Depende de:** feature do catálogo público (`2026-05-18-catalogo-publico-touros-design.md`)

## Contexto e problema

O catálogo público de touros foi entregue com um preço **manual por touro** —
coluna `preco` em `estoque_touros`, digitada na tela de edição.

O escritório precifica touros por uma fórmula baseada no mérito genético e no
preço de mercado da arroba:

```
preço = ((3,6 × ICIAGen) + 20) × valor_da_arroba
```

O valor da arroba oscila com o mercado. Em vez de redigitar o preço de cada
touro a cada variação, o usuário quer editar **um único valor** (o da arroba)
e ver toda a tabela e o catálogo recalcularem automaticamente.

## Decisões tomadas (brainstorming)

| Tema | Decisão |
|---|---|
| Fórmula vs preço manual | A fórmula **substitui** o preço manual. O preço é sempre calculado; a coluna `preco` deixa de ser usada. |
| O que é editável | **Apenas o valor da arroba.** Os coeficientes `3,6` e `20` são constantes fixas no código. |
| Preço de venda | O modal "Registrar Venda" e o campo `valor_venda` **não mudam**. Preço de venda (com eventual desconto) é registrado na venda, separado do preço de catálogo. |
| Cálculo | Backend calcula para catálogo e PDF; a tela interna do grupo recalcula ao vivo em JS. Preço nunca é persistido — sempre derivado do ICIAGen atual e da arroba atual. |

## Escopo

**Dentro do escopo:**
- Coluna `valor_arroba` em `catalogo_config`.
- Módulo `precificacao.py` com a fórmula e os coeficientes.
- Catálogo público e PDF de orçamento passam a calcular o preço pela fórmula.
- Campo editável "Valor da Arroba" na tela do grupo, com recálculo ao vivo da tabela.
- Remoção do campo de preço manual da edição de touro.
- Atualização dos testes que dependiam do preço manual.

**Fora do escopo:**
- Edição dos coeficientes `3,6` e `20` pela interface (constantes no código).
- Mudanças no fluxo de venda (`valor_venda`, modal "Registrar Venda").
- Remoção física da coluna `preco` de `estoque_touros` (fica inerte; sem migração destrutiva).
- Override manual de preço por touro (descartado — a fórmula é a única fonte).

## Modelo de dados

### Alteração em `catalogo_config`
Nova coluna:
```
valor_arroba  REAL   -- preço da arroba em R$; NULL = não definido
```
Adicionada ao `CREATE TABLE catalogo_config` em `schema.sql`. Migração no
`init_db()` para o banco de produção legado (verifica `PRAGMA table_info`,
executa `ALTER TABLE catalogo_config ADD COLUMN valor_arroba REAL` se ausente).
Sem valor padrão: começa `NULL`.

### `estoque_touros.preco`
A coluna permanece no schema mas deixa de ser lida ou escrita. Não há migração
para removê-la (SQLite tornaria isso destrutivo sem ganho prático).

## Componentes

### Novo módulo `precificacao.py`
Dono único da fórmula. Sem dependências do Flask, para poder ser importado tanto
por `app.py` quanto por `pecia_pdf.py` sem import circular.

```python
COEF_ICIAGEN = 3.6
BASE = 20.0

def preco_catalogo(iciagen, valor_arroba):
    """((3,6 × iciagen) + 20) × valor_arroba, arredondado a 2 casas.
    Retorna None se iciagen ou valor_arroba forem ausentes/inválidos."""
```
`preco_catalogo` retorna `None` quando `iciagen` ou `valor_arroba` é `None`, ou
quando a conversão para `float` falha.

### `app.py`
- Importa `preco_catalogo` de `precificacao`.
- `GET /c/<token>/dados` — calcula o `preco` de cada touro com
  `preco_catalogo(row['iciagen'], cfg['valor_arroba'])`. A resposta JSON mantém
  o campo `preco` (agora calculado, mesmo nome — o frontend do catálogo não muda).
- `GET /api/catalogo/config` — passa a devolver `valor_arroba`.
- `POST /api/catalogo/config` — passa a aceitar `valor_arroba` (convertido com
  `safe_float`; string vazia → `NULL`).
- `api_estoque_editar` — remove `'preco'` da lista de campos editáveis e da
  tupla de conversão para float.

### `pecia_pdf.py`
- `gerar_pdf_orcamento_touros` — em vez de ler `et.preco`, lê `valor_arroba` de
  `catalogo_config` e calcula o preço de cada touro com `preco_catalogo`. A
  validação existente "touro sem preço" passa a significar "fórmula sem
  resultado" (touro sem ICIAGen, ou arroba não definida). Assinatura da função
  inalterada — ela já recebe `db`.

### Templates
- **`templates/estoque_grupo.html`** — modificado:
  - Campo "Valor da Arroba (R$)" no topo da página, carregado de
    `GET /api/catalogo/config`.
  - Ao alterar o campo: JS recalcula a coluna Preço de toda a tabela na hora e
    salva via `POST /api/catalogo/config`.
  - A coluna "Preço" da tabela passa a exibir o valor calculado
    (`((3,6 × iciagen) + 20) × arroba`) em vez de `t.preco`.
  - Removidos: o campo "Preço Catálogo" do modal de edição, sua linha em
    `abrirEdicao`, e a chave `preco` no corpo de `salvarEdicao`.
- **`templates/catalogo_publico.html`** — sem alteração. Continua recebendo o
  campo `preco` de `/c/<token>/dados`; só muda a origem (calculado, não armazenado).

## Fluxo de dados

### Definir / alterar o valor da arroba
1. Usuário abre `/estoque/<grupo>`. O JS carrega `valor_arroba` de
   `GET /api/catalogo/config` e preenche o campo.
2. Usuário digita um novo valor. O JS recalcula a coluna Preço de cada linha da
   tabela imediatamente (client-side, sem recarregar) e envia
   `POST /api/catalogo/config` com `{valor_arroba: <novo>}`.
3. Como o catálogo público e o PDF leem `valor_arroba` do `catalogo_config` a
   cada requisição, eles passam a usar o novo valor sem nenhuma outra ação.

### Preço no catálogo público
1. `GET /c/<token>/dados` lê `valor_arroba` da config validada e, para cada
   touro, calcula `preco_catalogo(iciagen, valor_arroba)`.
2. O frontend do catálogo exibe o preço, ou "Preço sob consulta" quando `null`.

### Preço no PDF de orçamento
1. `gerar_pdf_orcamento_touros` lê `valor_arroba` de `catalogo_config` e calcula
   o preço de cada touro selecionado.
2. Touro cujo preço calculado é `None` é recusado, como já ocorre hoje.

## Tratamento de erros

| Situação | Comportamento |
|---|---|
| `valor_arroba` não definido (`NULL`) | Todos os preços calculam `None` → "Preço sob consulta" no catálogo, "—" na tela interna. |
| Touro sem `iciagen` | Preço `None` → "sob consulta" / "—". |
| Valor da arroba inválido enviado (texto, negativo) | `POST /api/catalogo/config` converte com `safe_float`; valor não numérico vira `NULL`. Negativos não são bloqueados explicitamente (decisão: confiar no operador interno; o catálogo é tela interna). |
| PDF de orçamento com touro sem preço calculável | Recusado com erro 400, exatamente como o fluxo atual. |

## Testes

`tests/test_catalogo.py` é atualizado e ampliado.

**Atualização dos testes existentes:** os testes das Tasks 1-10 inseriam touros
com `preco` fixo via `_insert_touro(preco=...)`. Como o preço passa a ser
calculado, os testes que exercitam a geração de preço/PDF precisam definir
`valor_arroba` no `catalogo_config` e contam com o `iciagen` do touro (o helper
`_insert_touro` já fornece `iciagen=0.50` por padrão). Especificamente:
- `test_orcamento_pdf_gera_bytes`, `test_orcamento_route_gera_pdf` — passam a
  definir `valor_arroba` antes de gerar o PDF.
- `test_orcamento_pdf_rejeita_sem_preco`, `test_orcamento_route_sem_preco_400` —
  "sem preço" passa a significar touro com `iciagen` nulo (ou arroba não
  definida); os testes são ajustados para esse cenário.
- Demais testes (`/dados`, token, config) não dependem do valor do preço e
  seguem válidos; o teste de `/dados` pode ganhar uma verificação do preço
  calculado.

**Testes novos:**
- `preco_catalogo`: com `iciagen` e `valor_arroba` válidos retorna o valor
  esperado da fórmula; retorna `None` se faltar `iciagen`; retorna `None` se
  faltar `valor_arroba`.
- `POST /api/catalogo/config` aceita e persiste `valor_arroba`; `GET` o devolve.
- `GET /c/<token>/dados` devolve o `preco` calculado quando a arroba está
  definida, e `null` quando não está.
- Migração: a coluna `valor_arroba` existe em `catalogo_config` após carregar o
  schema.

## Observações de implementação

- A fórmula vive em `precificacao.py` para o lado servidor; o preview ao vivo na
  tela do grupo exige uma cópia da fórmula em JavaScript — duplicação inevitável
  e mínima (uma linha), aceita conscientemente.
- O preço nunca é persistido. É sempre derivado, garantindo que nunca fique
  desatualizado em relação ao `iciagen` do touro ou ao `valor_arroba` corrente.
- O preço de catálogo (fórmula) e o preço de venda (`valor_venda`, com desconto)
  são grandezas distintas e independentes; esta mudança não toca o segundo.
