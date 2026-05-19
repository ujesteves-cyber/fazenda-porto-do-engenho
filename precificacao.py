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
