from pathlib import Path
from unittest.mock import patch, MagicMock

from revista.gerador import (
    buscar_catalogo,
    calcular_kpis,
    separar_destaques,
)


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


def test_calcular_kpis_com_dados_reais_da_safra_M_N():
    """Sanity check: rodar com o snapshot real e validar números do spec."""
    import json
    d = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    k = calcular_kpis(d["touros"])
    assert k["total"] == 38
    # Preço médio confirmado pelo PDF original: R$ 19.010
    assert round(k["preco_medio"]) == 19010
    # Top 1 ICIA é M167 M 089 com 17.30
    destaques, _ = separar_destaques(d["touros"])
    assert destaques[0]["brinco"] == "M167 M 08924"
    assert destaques[0]["iciagen"] == 17.3
