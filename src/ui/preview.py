"""PIL image to Qt pixmap helpers."""

from __future__ import annotations

from io import BytesIO

from PIL import Image
from PyQt5.QtGui import QPixmap


def pil_to_pixmap(image: Image.Image, max_width: int, max_height: int) -> QPixmap:
    preview = image.copy()
    preview.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    preview.convert("RGB").save(buffer, format="PNG")
    pixmap = QPixmap()
    pixmap.loadFromData(buffer.getvalue(), "PNG")
    return pixmap
