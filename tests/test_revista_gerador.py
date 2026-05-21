from pathlib import Path
from unittest.mock import patch, MagicMock

from revista.gerador import buscar_catalogo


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
