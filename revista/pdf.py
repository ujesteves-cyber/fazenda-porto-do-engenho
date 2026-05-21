"""Geração de PDF da revista via Playwright (Chromium headless)."""
import argparse
import logging
import sys
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

DEFAULT_URL = "http://localhost:5000/revista/M-N"
DEFAULT_OUT = (
    Path(__file__).parent / "data" / "Catalogo_Porto_Engenho_Safra_M-N.pdf"
)


def _render_pdf(url: str, output_path: Optional[Path], timeout_ms: int) -> bytes:
    """Renderiza o HTML em Chromium headless e retorna os bytes do PDF.

    Se `output_path` for fornecido, também salva o arquivo no disco.

    Internal helper — chamado por gerar_pdf() e gerar_pdf_bytes().
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": 1240, "height": 1754})
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(500)
            kwargs = {
                "format": "A4",
                "print_background": True,
                "margin": {"top": "0", "right": "0", "bottom": "0", "left": "0"},
            }
            if output_path is not None:
                kwargs["path"] = str(output_path)
            pdf_bytes = page.pdf(**kwargs)
        finally:
            browser.close()
    return pdf_bytes


def gerar_pdf(
    url: str = DEFAULT_URL,
    output_path: Path = DEFAULT_OUT,
    timeout_ms: int = 60000,
) -> Path:
    """Gera o PDF e salva em disco. Wrapper conveniente do CLI.

    Args:
        url: URL da revista (servidor Flask precisa estar rodando).
        output_path: caminho do PDF de saída.
        timeout_ms: timeout para carregamento da página.

    Returns:
        Path do PDF gerado.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Gerando PDF de %s -> %s", url, output_path)
    _render_pdf(url, output_path, timeout_ms)
    size_kb = output_path.stat().st_size / 1024
    logger.info("PDF gerado: %s (%.1f KB)", output_path, size_kb)
    return output_path


def gerar_pdf_bytes(
    url: str = DEFAULT_URL, timeout_ms: int = 60000
) -> bytes:
    """Gera o PDF em memória e retorna os bytes — sem salvar em disco.

    Usado pela rota Flask /revista/<safra>/pdf para entrega on-demand.
    """
    logger.info("Gerando PDF em memória de %s", url)
    data = _render_pdf(url, output_path=None, timeout_ms=timeout_ms)
    logger.info("PDF gerado em memória (%.1f KB)", len(data) / 1024)
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera o PDF da revista")
    parser.add_argument("--url", default=DEFAULT_URL,
                        help=f"URL da revista (default: {DEFAULT_URL})")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help=f"Caminho do PDF (default: {DEFAULT_OUT})")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        gerar_pdf(url=args.url, output_path=Path(args.out))
        return 0
    except Exception as e:
        logger.error("Falha ao gerar PDF: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
