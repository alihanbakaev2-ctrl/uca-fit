"""Printable entrance poster for the static check-in QR."""

from __future__ import annotations

import io

import qrcode
from PIL import Image, ImageDraw, ImageFont

PAGE = (1240, 1754)


def poster_image(url: str, title: str) -> Image.Image:
    code = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=14,
        border=2,
    )
    code.add_data(url)
    code.make(fit=True)
    qr_image = code.make_image(fill_color="#0B3D91", back_color="white").convert("RGB")
    page = Image.new("RGB", PAGE, "white")
    draw = ImageDraw.Draw(page)
    title_font = _font(64)
    body_font = _font(36)
    small_font = _font(28)
    draw.text((80, 140), title, fill="#0B3D91", font=title_font)
    draw.text((80, 240), "Scan to check in", fill="#111827", font=body_font)
    left = (PAGE[0] - qr_image.width) // 2
    page.paste(qr_image, (left, 420))
    draw.text(
        (80, 420 + qr_image.height + 48),
        "Open the camera and tap the link.",
        fill="#374151",
        font=body_font,
    )
    draw.text((80, PAGE[1] - 180), url, fill="#0B3D91", font=small_font)
    return page


def poster_png(url: str, title: str) -> bytes:
    buffer = io.BytesIO()
    poster_image(url, title).save(buffer, format="PNG")
    return buffer.getvalue()


def poster_pdf(url: str, title: str) -> bytes:
    image = poster_image(url, title).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return _jpeg_pdf(buffer.getvalue(), image.width, image.height)


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _jpeg_pdf(jpeg: bytes, width: int, height: int) -> bytes:
    content = b"q 595 0 0 842 0 0 cm /Im0 Do Q\n"
    image = (
        (
            f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(jpeg)} >>\nstream\n"
        ).encode()
        + jpeg
        + b"\nendstream"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Contents 4 0 R /Resources << /XObject << /Im0 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
        image,
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF"
        ).encode()
    )
    return bytes(output)
