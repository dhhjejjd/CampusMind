from pathlib import Path
from PIL import Image

# Transcode delivery copies only. Geometry and attribution of the guide stay intact.
root = Path(__file__).resolve().parents[1]
ui = root / "ui/src"
assets = root / "src/main/webapp/assets"
topics = ui / "topics217"
topics.mkdir(exist_ok=True)


def write_copy(image, target, limit, quality):
    image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
    image.save(target, format="WEBP", method=5, quality=quality)
    print(target.name, image.size, target.stat().st_size)


if __name__ == "__main__":
    for i, name in enumerate(("activities", "scenes")):
        with Image.open(ui / (name + ".webp")) as sheet:
            assert sheet.size == (1536, 1024)
            for k in range(6):
                col, row = k % 2, k // 2
                tile = sheet.crop((col * 768 + 6, round(row * 1024 / 3) + 3,
                                   col * 768 + 762, round((row + 1) * 1024 / 3) - 3))
                write_copy(tile, topics / f"{6*i+k}.webp", 756, 84)
    with Image.open(assets / "campus-overview-source.jpg") as image:
        write_copy(image, assets / "campus-overview-map.webp", 2250, 77)
    for name, limit in (("guide", 640), ("bay", 1440)):
        with Image.open(ui / (name + ".webp")) as image:
            write_copy(image, ui / (name + "-217.webp"), limit, 82)
