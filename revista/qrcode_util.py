"""Geração de QR codes inline (data URI) para o PDF da revista."""
import base64
import io

import qrcode


def gerar_qr_data_uri(url: str, box_size: int = 6) -> str:
    """Gera um QR code para a URL e retorna como data URI base64.

    Args:
        url: URL a codificar. Não pode ser vazia.
        box_size: tamanho de cada "módulo" do QR em pixels. 6 dá um
                  QR de ~150px para 20mm impresso a 200dpi.

    Returns:
        String no formato `data:image/png;base64,<payload>` pronta para
        ir num atributo `src` de `<img>`.

    Raises:
        ValueError: se `url` for falsy.
    """
    if not url:
        raise ValueError("URL não pode ser vazia")

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    payload = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{payload}"
