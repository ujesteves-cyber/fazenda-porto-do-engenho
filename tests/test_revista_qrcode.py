from revista.qrcode_util import gerar_qr_data_uri


def test_gerar_qr_retorna_data_uri_png():
    uri = gerar_qr_data_uri("https://youtu.be/dQw4w9WgXcQ")
    assert uri.startswith("data:image/png;base64,")
    # Base64 de PNG sempre começa com 'iVBOR'
    payload = uri.split(",", 1)[1]
    assert payload.startswith("iVBOR")


def test_gerar_qr_tamanho_customizado():
    uri_pequeno = gerar_qr_data_uri("https://example.com", box_size=4)
    uri_grande = gerar_qr_data_uri("https://example.com", box_size=10)
    # QR maior → string base64 maior
    assert len(uri_grande) > len(uri_pequeno)


def test_gerar_qr_string_vazia_levanta():
    import pytest
    with pytest.raises(ValueError):
        gerar_qr_data_uri("")
