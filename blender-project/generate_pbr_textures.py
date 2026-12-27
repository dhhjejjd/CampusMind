#!/usr/bin/env python3
"""Generate small, tileable, license-free PBR-style albedo tiles for the web scene.

The files are deliberately deterministic and contain no site-specific imagery.  They
are a visual detail layer for the browser fallback renderer, while the Blender build
continues to use procedural materials for the authored world.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = 256
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "main" / "webapp" / "assets" / "pbr"


def _noise(seed: int, amount: int = 18) -> Image.Image:
    rng = random.Random(seed)
    image = Image.new("RGB", (SIZE, SIZE), (128, 128, 128))
    px = image.load()
    for y in range(SIZE):
        for x in range(SIZE):
            # Periodic coordinates keep the texture seamless at all four edges.
            n = (
                math.sin((x / SIZE) * math.tau * 5 + seed) * 0.5
                + math.sin((y / SIZE) * math.tau * 7 - seed) * 0.3
                + (rng.random() - 0.5) * 0.2
            )
            value = int(128 + n * amount)
            px[x, y] = (value, value, value)
    return image.filter(ImageFilter.GaussianBlur(0.35))


def tile(name: str, base: tuple[int, int, int], accent: tuple[int, int, int], seed: int, pattern: str) -> None:
    image = Image.new("RGB", (SIZE, SIZE), base)
    draw = ImageDraw.Draw(image)
    n = _noise(seed)
    noise = n.load()
    pixels = image.load()
    for y in range(SIZE):
        for x in range(SIZE):
            factor = (noise[x, y][0] - 128) / 255
            pixels[x, y] = tuple(max(0, min(255, int(c + factor * 34))) for c in base)
    if pattern == "facade":
        for y in range(0, SIZE, 32):
            draw.line((0, y, SIZE, y), fill=accent, width=2)
            for x in range((y // 32 % 2) * 32, SIZE, 64):
                draw.line((x, y, x, min(SIZE, y + 32)), fill=accent, width=2)
    elif pattern == "roof":
        for i in range(-SIZE, SIZE * 2, 24):
            draw.line((i, 0, i - SIZE, SIZE), fill=accent, width=3)
            draw.line((i + 10, 0, i - SIZE + 10, SIZE), fill=tuple(max(0, c - 16) for c in accent), width=1)
    elif pattern == "paving":
        for y in range(0, SIZE, 32):
            draw.line((0, y, SIZE, y), fill=accent, width=2)
        for x in range(0, SIZE, 32):
            draw.line((x, 0, x, SIZE), fill=accent, width=2)
    elif pattern == "landscape":
        for i in range(55):
            x = (seed * 17 + i * 47) % SIZE
            y = (seed * 29 + i * 71) % SIZE
            r = 2 + (i % 4)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=accent)
    elif pattern == "road":
        for y in range(8, SIZE, 32):
            draw.line((0, y, SIZE, y + 8), fill=accent, width=1)
    image.save(OUT / f"{name}.webp", "WEBP", quality=78, method=6)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tile("facade-neutral", (168, 176, 172), (119, 128, 125), 11, "facade")
    tile("roof-neutral", (71, 82, 91), (112, 124, 130), 23, "roof")
    tile("paving-neutral", (164, 158, 145), (116, 112, 104), 37, "paving")
    tile("landscape-neutral", (73, 112, 73), (47, 86, 50), 53, "landscape")
    tile("road-neutral", (74, 78, 82), (106, 110, 113), 71, "road")
    print(f"generated {len(list(OUT.glob('*.webp')))} tiles in {OUT}")


if __name__ == "__main__":
    main()
