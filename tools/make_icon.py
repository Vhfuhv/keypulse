"""Build build/keypulse.ico (16-256 px) from icon.png using Qt only."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 - image scaling needs an app
    source = QImage(str(ROOT / "icon.png"))
    if source.isNull():
        print("icon.png not found or unreadable", file=sys.stderr)
        return 1
    images: list[bytes] = []
    for size in SIZES:
        scaled = source.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        scaled.save(buffer, "PNG")
        images.append(bytes(data))
    # ICO container holding PNG-compressed entries (supported since Windows Vista).
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    for size, png in zip(SIZES, images):
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    target = ROOT / "build" / "keypulse.ico"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(header + entries + b"".join(images))
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
