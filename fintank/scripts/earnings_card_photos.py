"""Card-sized copies of the sector photos for the earnings notes page.

Reads public/images/<folder>/ (never modified) and writes 640x360 WebP copies to
public/images/earnings-cards/<folder>/, then src/data/earningsCardPhotos.json,
the list the page picks a photo from. To add photos or a folder (realestate,
utilities): drop them in public/images/<folder>/, rerun, commit the output.

Run: <venv python> fintank/scripts/earnings_card_photos.py
"""
import json
from pathlib import Path

from PIL import Image, ImageOps

FINTANK = Path(__file__).resolve().parent.parent
SOURCE = FINTANK / "public" / "images"
OUTPUT = SOURCE / "earnings-cards"
MANIFEST = FINTANK / "src" / "data" / "earningsCardPhotos.json"

FOLDERS = ["technology", "communications", "consumer", "health", "finance", "industrials",
           "materials", "energy", "markets", "realestate", "utilities"]
SIZE = (640, 360)
QUALITY = 70
MIN_QUALITY = 40
MAX_BYTES = 80_000  # busy photos (fine texture) step the quality down to stay under this
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def convert(src: Path, dest: Path) -> None:
    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        card = ImageOps.fit(img, SIZE, Image.LANCZOS, centering=(0.5, 0.5))
    quality = QUALITY
    while True:
        card.save(dest, "WEBP", quality=quality, method=6)
        if dest.stat().st_size <= MAX_BYTES or quality <= MIN_QUALITY:
            return
        quality -= 10


def manifest_json(manifest: dict) -> str:
    """JSON laid out the way the repo's prettier (printWidth 120) writes it."""
    lines = []
    items = sorted(manifest.items())
    for i, (folder, files) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        one_line = f"  {json.dumps(folder)}: {json.dumps(files, separators=(', ', ': '))}{comma}"
        if len(one_line) <= 120:
            lines.append(one_line)
        else:
            body = ",\n".join(f"    {json.dumps(f)}" for f in files)
            lines.append(f"  {json.dumps(folder)}: [\n{body}\n  ]{comma}")
    return "{\n" + "\n".join(lines) + "\n}\n"


def main() -> None:
    manifest = {}
    for folder in FOLDERS:
        src_dir = SOURCE / folder
        if not src_dir.is_dir():
            continue
        sources = sorted(p for p in src_dir.iterdir() if p.suffix.lower() in EXTENSIONS)
        if not sources:
            continue
        out_dir = OUTPUT / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        wanted = {f"{p.stem}.webp" for p in sources}
        for stale in out_dir.glob("*.webp"):
            if stale.name not in wanted:
                stale.unlink()
        for src in sources:
            convert(src, out_dir / f"{src.stem}.webp")
        manifest[folder] = sorted(wanted)
        print(f"{folder}: {len(sources)} photos")
    MANIFEST.write_text(manifest_json(manifest))
    print(f"{sum(len(v) for v in manifest.values())} files in {len(manifest)} folders -> {MANIFEST.name}")


if __name__ == "__main__":
    main()
