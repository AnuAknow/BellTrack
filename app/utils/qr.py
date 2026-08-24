from __future__ import annotations

from io import BytesIO

import qrcode


def cart_payload(cart_code: str) -> str:
    return f"belltrack://cart/{cart_code.strip().upper()}"


def make_cart_qr_png(cart_code: str) -> bytes:
    image = qrcode.make(cart_payload(cart_code))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
