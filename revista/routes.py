"""Blueprint Flask da revista — rotas públicas /revista/<safra>."""
import io
import logging
import time
from pathlib import Path

from flask import Blueprint, abort, request, send_file, url_for

from revista.gerador import gerar_html_revista

logger = logging.getLogger(__name__)

revista_bp = Blueprint(
    "revista_bp",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/revista-static",
)

SAFRAS_DISPONIVEIS = {"M-N"}

# Cache em memória: { safra: (timestamp, pdf_bytes) }
# TTL de 5 minutos — equilíbrio entre frescor e custo de geração.
_PDF_CACHE: dict[str, tuple[float, bytes]] = {}
_PDF_CACHE_TTL = 300  # 5 minutos


def _cache_get(safra: str) -> bytes | None:
    entry = _PDF_CACHE.get(safra)
    if entry is None:
        return None
    timestamp, data = entry
    if time.time() - timestamp > _PDF_CACHE_TTL:
        _PDF_CACHE.pop(safra, None)
        return None
    return data


def _cache_set(safra: str, data: bytes) -> None:
    _PDF_CACHE[safra] = (time.time(), data)


def _cache_clear(safra: str | None = None) -> None:
    if safra:
        _PDF_CACHE.pop(safra, None)
    else:
        _PDF_CACHE.clear()


@revista_bp.route("/<safra>")
def ver_revista(safra: str):
    if safra not in SAFRAS_DISPONIVEIS:
        abort(404)
    return gerar_html_revista(safra=safra, ano=2026)


@revista_bp.route("/<safra>/pdf")
def baixar_pdf(safra: str):
    """Gera (ou serve cacheado) o PDF da revista on-demand.

    Query params:
        force=1: ignora cache e regenera.

    Fluxo:
        1. Tenta cache em memória (5 min TTL)
        2. Se miss, monta URL interna da própria revista web e roda Playwright
        3. Cacheia e devolve como attachment
    """
    if safra not in SAFRAS_DISPONIVEIS:
        abort(404)

    force = request.args.get("force") == "1"
    download_name = f"Catalogo_Porto_Engenho_Safra_{safra}.pdf"

    if not force:
        cached = _cache_get(safra)
        if cached:
            logger.info("PDF servido do cache (%s)", safra)
            return send_file(
                io.BytesIO(cached),
                mimetype="application/pdf",
                as_attachment=True,
                download_name=download_name,
            )

    # URL interna pra Playwright apontar
    revista_url = request.host_url.rstrip("/") + url_for(
        "revista_bp.ver_revista", safra=safra
    )

    # Import lazy — evita carregar Playwright no startup
    try:
        from revista.pdf import gerar_pdf_bytes
    except ImportError as e:
        logger.error("Playwright não disponível: %s", e)
        return (
            "Geração de PDF indisponível neste ambiente "
            "(Playwright/Chromium não instalado).",
            503,
        )

    try:
        pdf_bytes = gerar_pdf_bytes(url=revista_url, timeout_ms=90000)
    except Exception as e:
        logger.error("Falha na geração do PDF: %s", e)
        # Fallback: tenta servir PDF estático antigo se existir
        pdf_path = (
            Path(__file__).parent / "data" / download_name
        )
        if pdf_path.exists():
            logger.warning("Servindo PDF estático como fallback")
            return send_file(
                pdf_path,
                mimetype="application/pdf",
                as_attachment=True,
                download_name=download_name,
            )
        return f"Erro ao gerar PDF: {e}", 500

    _cache_set(safra, pdf_bytes)
    logger.info("PDF gerado on-demand (%d bytes) e cacheado", len(pdf_bytes))

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=download_name,
    )
