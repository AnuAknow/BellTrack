from app.utils.qr import cart_payload, make_cart_qr_png, make_cart_qr_svg


def test_cart_payload_is_normalized() -> None:
    assert cart_payload(" cart-001 ") == "belltrack://cart/CART-001"


def test_qr_output_is_png() -> None:
    assert make_cart_qr_png("CART-001").startswith(b"\x89PNG\r\n\x1a\n")


def test_qr_output_is_scalable_svg() -> None:
    svg = make_cart_qr_svg("CART-001")

    assert b"<svg" in svg
    assert b"belltrack://cart/CART-001" not in svg
