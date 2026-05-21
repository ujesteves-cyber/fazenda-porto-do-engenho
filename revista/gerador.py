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


from collections import Counter


def calcular_kpis(touros: list[dict]) -> dict:
    """Estatísticas do lote para a página de Highlights.

    Returns dict com: total, vendidos, disponiveis, preco_minimo,
    preco_maximo, preco_medio, iciagen_medio, top_pais (list de
    tuplas [nome_pai, count] ordenado desc).
    """
    if not touros:
        return {"total": 0, "vendidos": 0, "disponiveis": 0,
                "preco_minimo": 0, "preco_maximo": 0, "preco_medio": 0,
                "iciagen_medio": 0, "top_pais": []}

    precos = [t["preco"] for t in touros if t.get("preco") is not None]
    icias = [t["iciagen"] for t in touros if t.get("iciagen") is not None]
    pais = Counter(t["pai"] for t in touros if t.get("pai"))
    vendidos = sum(1 for t in touros if t.get("vendido"))

    return {
        "total": len(touros),
        "vendidos": vendidos,
        "disponiveis": len(touros) - vendidos,
        "preco_minimo": min(precos) if precos else 0,
        "preco_maximo": max(precos) if precos else 0,
        "preco_medio": sum(precos) / len(precos) if precos else 0,
        "iciagen_medio": sum(icias) / len(icias) if icias else 0,
        "top_pais": pais.most_common(3),
    }


def separar_destaques(
    touros: list[dict], threshold: float = 12.80
) -> tuple[list[dict], list[dict]]:
    """Separa os touros em destaques (ICIA >= threshold) e grid (resto).

    Ambas as listas saem ordenadas por ICIA decrescente.

    Returns: (destaques, grid)
    """
    ordenados = sorted(touros, key=lambda t: t.get("iciagen") or 0,
                       reverse=True)
    destaques = [t for t in ordenados if (t.get("iciagen") or 0) >= threshold]
    grid = [t for t in ordenados if (t.get("iciagen") or 0) < threshold]
    return destaques, grid
