"""Gerador da revista — busca catálogo, calcula KPIs, renderiza HTML."""
import json
import logging
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

API_CATALOGO_DEFAULT = (
    "https://fazenda-porto-do-engenho.onrender.com/c/6hxS2x_IleLvNFX-/dados"
)
SNAPSHOT_DEFAULT = Path(__file__).parent / "data" / "snapshot_safra_M_N.json"


def buscar_catalogo(
    api_url: str = API_CATALOGO_DEFAULT,
    snapshot_path: Path = SNAPSHOT_DEFAULT,
    timeout: int = 15,
) -> dict:
    """Tenta a API pública. Em falha (rede, 4xx, 5xx), cai pro snapshot local.

    Returns:
        dict com chaves `titulo`, `grupo_nome`, `touros` (lista de dicts).
    """
    try:
        resp = requests.get(api_url, timeout=timeout)
        resp.raise_for_status()
        d = resp.json()
        if "touros" in d and d["touros"]:
            logger.info("Catálogo carregado da API (%d touros)", len(d["touros"]))
            return d
        logger.warning("API retornou vazio, usando snapshot")
    except Exception as e:
        logger.warning("Falha ao acessar API (%s), usando snapshot", e)

    with snapshot_path.open(encoding="utf-8") as f:
        d = json.load(f)
    logger.info("Snapshot carregado (%d touros)", len(d["touros"]))
    return d
