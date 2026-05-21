"""Geração de PDF da revista via Playwright (Chromium headless)."""
import argparse
import logging
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

logger = logging.getLogger(__name__)

DEFAULT_URL = "http://localhost:5000/revista/M-N"
DEFAULT_OUT = (
    Path(__file__).parent / "data" / "Catalogo_Porto_Engenho_Safra_M-N.pdf"
)


def gerar_pdf(
    url: str = DEFAULT_URL,
    output_path: Path = DEFAULT_OUT,
    timeout_ms: int = 60000,
) -> Path:
    """Abre o HTML no Chromium e exporta como PDF A4 retrato.

    Args:
        url: URL da revista (servidor Flask precisa estar rodando).
        output_path: caminho do PDF de saída.
        timeout_ms: timeout para carregamento da página.

    Returns:
        Path do PDF gerado.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Gerando PDF de %s → %s", url, output_path)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": 1240, "height": 1754})
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=timeout_ms)
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(500)
            page.pdf(
                path=str(output_path),
                format="A4",
                print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            )
        finally:
            browser.close()

    size_kb = output_path.stat().st_size / 1024
    logger.info("PDF gerado: %s (%.1f KB)", output_path, size_kb)
    return output_path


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
