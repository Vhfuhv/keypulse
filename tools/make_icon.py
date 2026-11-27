"""Build build/keypulse.ico (16-256 px) and a compact build/icon.png from icon.png."""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def _render_square(source: QImage, size: int) -> QImage:
    scaled = source.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if scaled.width() == size and scaled.height() == size:
        return scaled
    canvas = QImage(size, size, QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.drawImage((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
    painter.end()
    return canvas


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication(sys.argv)  # noqa: F841 - image scaling needs an app
    source = QImage(str(ROOT / "icon.png"))
    if source.isNull():
        print("icon.png not found or unreadable", file=sys.stderr)
        return 1
    images: list[bytes] = []
    for size in SIZES:
        square = _render_square(source, size)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not square.save(buffer, "PNG"):
            print(f"failed to encode {size}px icon", file=sys.stderr)
            return 1
        images.append(bytes(data))
    # ICO container holding PNG-compressed entries (supported since Windows Vista).
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    for size, png in zip(SIZES, images):
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    build_dir = ROOT / "build"
    build_dir.mkdir(exist_ok=True)
    target = build_dir / "keypulse.ico"
    target.write_bytes(header + entries + b"".join(images))
    compact_png = build_dir / "icon.png"
    compact_png.write_bytes(images[-1])
    print(f"wrote {target} and {compact_png}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
