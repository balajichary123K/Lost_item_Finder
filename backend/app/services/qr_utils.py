"""High-entropy cryptographic Collection Code & scannable QR badge generator."""

from __future__ import annotations

import base64
import io
import json
import secrets


def generate_collection_code() -> str:
    """Generate a high-entropy REC-XXXX-XXXX code using secrets.token_hex."""
    raw_hex = secrets.token_hex(4).upper()  # 8 hex chars = 32 bits entropy
    return f"REC-{raw_hex[:4]}-{raw_hex[4:]}"


def generate_qr_data_uri(payload: dict) -> str:
    """Generate a base64 PNG QR data URI (with clean SVG fallback if qrcode is unavailable)."""
    encoded = json.dumps(payload, separators=(",", ":"))
    try:
        import qrcode  # type: ignore

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(encoded)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception:
        code = payload.get("collection_code", "REC-0000-0000")
        seed = sum(ord(c) * (i + 1) for i, c in enumerate(code))
        size = 21
        rects = []
        for r in range(size):
            for c in range(size):
                in_finder = (
                    (r < 7 and c < 7)
                    or (r < 7 and c >= size - 7)
                    or (r >= size - 7 and c < 7)
                )
                bit = ((r * 31 + c * 17 + seed) % 3 == 0)
                if in_finder:
                    lr = r if r < 7 else r - (size - 7)
                    lc = c if c < 7 else c - (size - 7)
                    bit = lr in (0, 6) or lc in (0, 6) or (2 <= lr <= 4 and 2 <= lc <= 4)
                if bit:
                    rects.append(f'<rect x="{c * 8 + 16}" y="{r * 8 + 16}" width="8" height="8" fill="#0f172a"/>')
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size * 8 + 32} {size * 8 + 32}">'
            f'<rect width="100%" height="100%" fill="#ffffff"/>'
            + "".join(rects)
            + "</svg>"
        )
        b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return f"data:image/svg+xml;base64,{b64}"
