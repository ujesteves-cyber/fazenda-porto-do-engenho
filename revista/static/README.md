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

Já criados (1240×1754 px, fundo cinza escuro) para a revista carregar
até o Ubirajara fornecer as fotos reais.
