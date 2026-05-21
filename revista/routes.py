"""Blueprint Flask da revista — rotas públicas /revista/<safra>."""
from pathlib import Path

from flask import Blueprint, abort, send_file

from revista.gerador import gerar_html_revista

revista_bp = Blueprint(
    "revista_bp",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/revista-static",
)

SAFRAS_DISPONIVEIS = {"M-N"}


@revista_bp.route("/<safra>")
def ver_revista(safra: str):
    if safra not in SAFRAS_DISPONIVEIS:
        abort(404)
    return gerar_html_revista(safra=safra, ano=2026)


@revista_bp.route("/<safra>/pdf")
def baixar_pdf(safra: str):
    if safra not in SAFRAS_DISPONIVEIS:
        abort(404)
    pdf_path = (
        Path(__file__).parent / "data"
        / f"Catalogo_Porto_Engenho_Safra_{safra}.pdf"
    )
    if not pdf_path.exists():
        abort(404)
    return send_file(
        pdf_path,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"Catalogo_Porto_Engenho_Safra_{safra}.pdf",
    )
