# Estação de Monta e TE — Design

**Data:** 18/12/2026
**Status:** Em implementação (decisões de escopo confirmadas com o usuário)
**Escopo:** v1 — lançamento da estação de monta (IATF, ressincronizações, repasse) e da transferência de embriões (aspirações, transferências, receptoras), com dashboard de índices e custos (protocolo, IATF, dose de sêmen).

---

## 1. Contexto

A estação 2026/2027 é controlada hoje na planilha `Estacao_2026-2027.xlsx` (13 abas: Dashboard, IATF, Rodadas, Agenda, Receptoras, TE Aspirações, TE Transferências, Sêmen, Lançamentos, Custos, Parâmetros, Protocolo, Listas). Ela tem 438 matrizes do acasalamento v10, 16 doadoras, 12 receptoras, 31 touros e as notas da Confinar (hormônios) e da ST Repro (sêmen).

O sistema já tem `/embrioes` (estoque de embriões vitrificados), mas nada sobre a estação. Este design traz a planilha para dentro do app.

## 2. Decisões confirmadas

| Tema | Decisão |
|---|---|
| Fonte dos dados | **O app vira a fonte.** A planilha entra uma vez como carga inicial; depois tudo é lançado no app. Reimportar substitui os dados da estação (só master). |
| TE × Estoque de Embriões | **Integrado.** TE de embrião congelado escolhe o lote do estoque e gera a baixa `te_interna` automaticamente; excluir a TE devolve o embrião. |
| Visibilidade de custos | **Todos os usuários logados** veem e lançam índices e custos. |

As regras de cálculo são as da planilha (aba Leia-me e fórmulas), para os números do app baterem com os dela.

## 3. Arquitetura

Módulo novo `estacao/`, registrado como blueprint em `/estacao`, no molde do `revista/`. O `app.py` (171 KB) só ganha o registro do blueprint e dois ganchos (`get_db`, `is_master`) em `app.extensions`, para o blueprint não importar `app` (evita import circular e mantém o monkeypatch de `get_db` dos testes).

| Arquivo | Responsabilidade |
|---|---|
| `estacao/calculo.py` | Funções puras: resultado da matriz, alertas, KPIs, sêmen, custos, agenda, TE. Recebe dicts, devolve dicts. Sem Flask nem SQL. |
| `estacao/dados.py` | Lê a estação do banco para dicts (`carregar`) e grava (matrizes, IAs, TEs com baixa no estoque). |
| `estacao/importador.py` | Lê o `.xlsx` da planilha → dicts + lista de avisos; grava substituindo a estação. |
| `estacao/routes.py` | Páginas e API JSON. |
| `templates/estacao_*.html` | Sete telas com sub-navegação comum (`estacao_base.html`). |
| `static/js/estacao.js`, `static/css/estacao.css` | Utilitários e estilos do módulo. |

Volume pequeno (centenas de linhas por estação): cada requisição carrega a estação inteira e calcula em Python. Nada é armazenado calculado.

## 4. Modelo de dados

Datas em ISO (`AAAA-MM-DD`). Tudo pertence a uma estação.

- `estacoes` — `nome` (ex. "2026/2027"), `dt_inicio`, `dt_fim`, `ativa`. A estação corrente é a ativa mais recente.
- `estacao_parametros` — chave/valor: metas, dias do protocolo, gestação, custos unitários, descrição dos manejos. Padrões no código.
- `estacao_lotes` — lote de IATF com `d0_r1` (D0 planejado da 1ª rodada).
- `estacao_matrizes` — uma linha por fêmea: brinco, animal, nascimento, categoria, lote, doadora, sêmen principal/reserva, touro previsto, situação, parto, ECC, touro de repasse, DG final, concepção estimada do repasse, perda gestacional.
- `estacao_ias` — uma linha por IA feita: matriz, rodada (1–3), data, touro, inseminador, DG (P/V), data do DG.
- `estacao_semen` — touro, origem, estoque inicial, preço por dose, fonte do preço.
- `estacao_protocolo` — produto, conteúdo e preço da embalagem, doses (vaca, novilha, receptora), usos por embalagem.
- `estacao_lancamentos` — notas e despesas: data, categoria, etapa, descrição, fornecedor, nota, quantidade, valor unitário, total, pagamento.
- `estacao_receptoras` — brinco, animal, categoria, lote, situação, D0 do protocolo.
- `estacao_aspiracoes` — sessão OPU: data (vazia = planejada), doadora, até 3 touros, laboratório, oócitos, embriões, congelados.
- `estacao_tes` — uma linha por embrião transferido: data, receptora, tipo (Fresco/Congelado), sessão OPU **ou** lote do estoque (+ id do movimento gerado), doadora, touro, grau, CL, DG, sexagem, perda.

## 5. Regras de cálculo (iguais às da planilha)

- **Resultado da matriz** (nesta ordem): situação ≠ Apta → a própria situação; perda marcada, ou DG final V depois de um P na IATF → "Perda gestacional" (ou "Prenhe repasse" se o DG final for P); P na R1/R2/R3 → "Prenhe Rn"; DG final P → "Prenhe repasse"; DG final V → "Vazia final"; depois "Vazia R3", "Aguardando DG R3", "Vazia R2", "Aguardando DG R2", "Vazia R1", "Aguardando DG R1", "Não inseminada".
- **Taxa de prenhez da rodada** = P / (P + V). Sem DG fica fora.
- **Prenhez acumulada** = matrizes prenhes / matrizes aptas.
- **Parto previsto** = concepção + gestação (293 d). TE: concepção = data da TE − 7.
- **Alertas**: DG atrasado (IA + 30 d sem P/V), IA sem touro, DPP baixo (< 30 d no D0).
- **Custo do protocolo por animal** = Σ (preço da embalagem ÷ conteúdo ÷ usos × dose), para vaca, novilha (categoria começa com "NOVILHA") e receptora. Vale para a R1 e para cada ressincronização.
- **Sêmen**: compradas = Σ quantidade das notas de categoria "Sêmen" com a descrição igual ao touro; usadas = IAs com data × doses por IA + aspirações feitas × doses por touro; saldo = estoque inicial + compradas − usadas; previsto a usar = aptas ainda não inseminadas na R1 com o touro previsto + aspirações planejadas; comprar = max(0, previsto − saldo); custo por prenhez = custo do sêmen usado ÷ (prenhes IATF + prenhezes TE) do touro.
- **Custos por categoria** — *previsto* (orçamento pelas premissas: IAs previstas = aptas × [1 + (1−meta) + (1−meta)²]; aspirações previstas = max(sessões cadastradas, doadoras × aspirações por doadora)), *apropriado* (o que já foi feito × preço unitário) e *lançado* (notas). Indicadores: custo por IA, por prenhez IATF e repasse, por prenhez TE, por prenhez total (apropriado e lançado).

## 6. Telas

Sub-navegação: **Dashboard · IATF · TE · Sêmen · Custos · Agenda · Configurar**. Um item novo no menu lateral: "Estação de Monta".

1. **Dashboard** (`/estacao`) — KPIs (aptas, inseminadas, prenhez por rodada × meta, acumulada, aguardando DG, DG atrasados, IAs, serviços por concepção, perdas, aspirações, prenhez TE, custo apropriado × lançado, custo por prenhez); gráficos (prenhez por rodada × meta, situação das aptas, custos por categoria, partos por mês); tabelas por rodada, categoria, lote, inseminador, touro e TE por doadora; próximos manejos.
2. **IATF** (`/estacao/iatf`) — lista das matrizes com filtros (busca, lote, categoria, pendência). Lançamento em massa: seleciona as fêmeas → "Lançar IA" (rodada, data, inseminador, touro do plano/reserva/específico) ou "Lançar DG". DG com um toque (P/V) na linha. Edição completa da matriz em modal (situação, parto, ECC, três rodadas, repasse, DG final, perda).
3. **TE** (`/estacao/te`) — abas Aspirações, Transferências e Receptoras. Na transferência: Fresco (escolhe a sessão) ou Congelado (escolhe o lote do Estoque de Embriões → baixa automática).
4. **Sêmen** (`/estacao/semen`) — estoque, preço por dose, compradas, usadas, saldo, comprar, taxa e custo por prenhez de cada touro.
5. **Custos** (`/estacao/custos`) — previsto × apropriado × lançado, indicadores, notas (CRUD) e a tabela do protocolo com custo por animal.
6. **Agenda** (`/estacao/agenda`) — calendário por lote (D0 da R1) e todos os manejos em ordem de data. Sai das IAs reais (ressincronização em IA + 22 d, DG em IA + 30 d) e do D0 planejado dos lotes ainda não inseminados, mais aspirações, D0 de receptoras, TEs previstas e DGs de TE.
7. **Configurar** (`/estacao/config`) — parâmetros, estações e importação da planilha (prévia com contagens e avisos → confirmar).

## 7. Importação da planilha

`POST /estacao/api/importar` com o `.xlsx`. Sem `confirmar=1` devolve só a prévia (contagens por aba e avisos); com `confirmar=1` grava. Restrita ao master. Se a estação já tem dados, a importação substitui tudo; ela é recusada se houver TE com baixa no estoque de embriões (para não deixar movimento órfão).

Avisos gerados na leitura: data em texto que foi interpretada (ex. `30/102026` → 30/10/2026), data fora da janela da estação (ex. IA em 2023), IA sem touro, touro usado que não está na aba Sêmen. O aviso informa brinco e campo; a correção é feita no app.

## 8. Erros e permissões

- Páginas exigem login; API devolve 401 sem sessão.
- Lançar e editar: qualquer usuário logado. Importar planilha, criar/ativar estação e excluir matriz: master.
- Validações da API: rodada 1–3, DG ∈ {P, V}, data ISO válida, brinco único na estação, lote de embrião com saldo para a TE congelada. Erros voltam como `{"erro": "..."}` com 400/404/409.
- Gravações compostas (lançamento em massa, TE com baixa no estoque, importação) em transação única.

## 9. Testes

- `tests/test_estacao_calculo.py` — regras da seção 5 em casos pequenos (resultado, taxas, custos, sêmen, agenda).
- `tests/test_estacao_importador.py` — planilha mínima gerada no teste; conferência dos dados lidos e dos avisos.
- `tests/test_estacao_routes.py` — fluxos da API: lançamento em massa, DG, edição, notas, TE com baixa e devolução no estoque, permissões, importação.
- Conferência manual: importar a planilha real e comparar os KPIs com a aba Dashboard dela.

## 10. Fora do escopo (v1)

Exportar `.xlsx` no formato da planilha; histórico/auditoria de edições; vínculo automático com o cadastro de `matrizes` da avaliação genética; comparação entre estações.
