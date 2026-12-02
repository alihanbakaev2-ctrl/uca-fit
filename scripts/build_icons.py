"""Draw the UCA Fit app icons without third-party image libraries."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "icons"

BLUE = (11, 61, 145, 255)
ORANGE = (255, 122, 26, 255)
WHITE = (248, 250, 252, 255)


def blend(
    base: tuple[int, int, int, int], color: tuple[int, int, int, int], cover: float
) -> tuple[int, int, int, int]:
    if cover <= 0:
        return base
    if cover >= 1:
        return color
    return tuple(round(base[i] * (1 - cover) + color[i] * cover) for i in range(4))  # type: ignore[return-value]


def circle_cover(px: float, py: float, cx: float, cy: float, radius: float) -> float:
    hits = 0
    for dx in (0.25, 0.75):
        for dy in (0.25, 0.75):
            if (px + dx - cx) ** 2 + (py + dy - cy) ** 2 <= radius**2:
                hits += 1
    return hits / 4


def rect_cover(
    px: float, py: float, left: float, top: float, right: float, bottom: float
) -> float:
    hits = 0
    for dx in (0.25, 0.75):
        for dy in (0.25, 0.75):
            x = px + dx
            y = py + dy
            if left <= x <= right and top <= y <= bottom:
                hits += 1
    return hits / 4


def draw(size: int, *, inset: float) -> list[tuple[int, int, int, int]]:
    pixels = [BLUE] * (size * size)
    scale = size * (1 - inset * 2)
    origin = size * inset

    def map_x(unit: float) -> float:
        return origin + unit * scale

    def paint_circle(
        unit_x: float, unit_y: float, unit_r: float, color: tuple[int, int, int, int]
    ) -> None:
        cx = map_x(unit_x)
        cy = map_x(unit_y)
        radius = unit_r * scale
        min_x = max(int(cx - radius - 1), 0)
        max_x = min(int(cx + radius + 2), size)
        min_y = max(int(cy - radius - 1), 0)
        max_y = min(int(cy + radius + 2), size)
        for y in range(min_y, max_y):
            for x in range(min_x, max_x):
                cover = circle_cover(x, y, cx, cy, radius)
                if cover:
                    index = y * size + x
                    pixels[index] = blend(pixels[index], color, cover)

    def paint_rect(
        x0: float, y0: float, x1: float, y1: float, color: tuple[int, int, int, int]
    ) -> None:
        left, right = map_x(x0), map_x(x1)
        top, bottom = map_x(y0), map_x(y1)
        for y in range(max(int(top) - 1, 0), min(int(bottom) + 2, size)):
            for x in range(max(int(left) - 1, 0), min(int(right) + 2, size)):
                cover = rect_cover(x, y, left, top, right, bottom)
                if cover:
                    index = y * size + x
                    pixels[index] = blend(pixels[index], color, cover)

    paint_rect(0.30, 0.455, 0.70, 0.545, WHITE)
    paint_circle(0.30, 0.50, 0.145, ORANGE)
    paint_circle(0.70, 0.50, 0.145, ORANGE)
    paint_circle(0.22, 0.50, 0.105, WHITE)
    paint_circle(0.78, 0.50, 0.105, WHITE)
    return pixels


def write_png(path: Path, size: int, pixels: list[tuple[int, int, int, int]]) -> None:
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            raw.extend(pixels[y * size + x])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    icons = {
        "favicon-32.png": (32, 0.08),
        "icon-192.png": (192, 0.08),
        "icon-512.png": (512, 0.08),
        "icon-maskable-512.png": (512, 0.18),
    }
    for name, (size, inset) in icons.items():
        write_png(OUT / name, size, draw(size, inset=inset))
        print(f"wrote {name}")


if __name__ == "__main__":
    main()
