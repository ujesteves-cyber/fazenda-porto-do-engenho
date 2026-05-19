from precificacao import preco_catalogo, COEF_ICIAGEN, BASE


def test_preco_catalogo_formula():
    # ((3.6 * 0.5) + 20) * 300 = (1.8 + 20) * 300 = 21.8 * 300 = 6540.0
    assert preco_catalogo(0.5, 300) == 6540.0


def test_preco_catalogo_arredonda_2_casas():
    # ((3.6 * 0.333) + 20) * 100 = (1.1988 + 20) * 100 = 2119.88
    assert preco_catalogo(0.333, 100) == 2119.88


def test_preco_catalogo_sem_iciagen():
    assert preco_catalogo(None, 300) is None


def test_preco_catalogo_sem_arroba():
    assert preco_catalogo(0.5, None) is None


def test_preco_catalogo_valor_invalido():
    assert preco_catalogo('abc', 300) is None


def test_coeficientes():
    assert COEF_ICIAGEN == 3.6
    assert BASE == 20.0
